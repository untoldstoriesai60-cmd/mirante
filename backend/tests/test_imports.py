import base64
import io
import json
import sqlite3
from datetime import date

import httpx
import pytest
import respx
from openpyxl import Workbook
from sqlalchemy import select

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.models import Indicator, Observation
from app.services import copilot

PREVIEW = "/api/imports/preview"
PUBLISH = "/api/imports/publish"


def file(data, kind="csv"):
    return {"kind": kind, "content": base64.b64encode(data).decode()}


def publication(source, digest, key):
    return {**source, "digest": digest, "label": "Série local", "key": key, "unit": "MW",
            "date_column": "data", "value_column": "valor", "entity_column": "uf"}


def test_csv_publication_and_citations(client, db):
    src = file(b"data;valor;uf\n01/03/2025;1.240,2;PA\n2025-04-01;123;PA")
    preview = client.post(PREVIEW, json=src).json()
    assert preview["count"] == 2 and preview["columns"] == ["data", "valor", "uf"]
    assert db.get(Indicator, "local.serie_teste") is None
    body = publication(src, preview["digest"], "serie_teste")
    assert client.post(PUBLISH, json={**body, "digest": "0" * 64}).status_code == 409
    assert client.post(PUBLISH, json={**body, "key": "bcb.selic"}).status_code == 422
    first = client.post(PUBLISH, json=body)
    assert first.status_code == 201
    rid = first.json()["id"]
    assert client.get(f"/api/ingest/runs/{rid}/records").json()["counts"]["observation"] == 2
    assert client.post(PUBLISH, json={**body, "unit": "km"}).status_code == 409
    body["content"] = file(b"data;valor;uf\n01/04/2025;145;PA")["content"]
    body["digest"] = client.post(PREVIEW, json=body).json()["digest"]
    second = client.post(PUBLISH, json=body).json()
    assert second["rows"] == 1
    series = client.get("/api/analytics/series", params={"indicator": "local.serie_teste", "entity_id": "uf:PA"})
    choices = client.get("/api/analytics/entities", params={"indicators": "local.serie_teste"})
    assert choices.json() == [{"id": "uf:PA", "name": "Pará"}]
    assert series.json()["points"] == [["2025-03-01", 1240.2], ["2025-04-01", 145]]
    batch = client.get(f"/api/ingest/runs/{second['id']}/records").json()
    assert batch["items"][0]["previous_value"] == 123
    with respx.mock:
        route = respx.post("http://ollama.test/api/chat").mock(return_value=httpx.Response(
            200, text=json.dumps({"message": {"content": "O valor é 145 MW [1]."}, "done": True})))
        data = client.post("/api/ai/chat", json={"question": "Compare", "indicator": "local.serie_teste", "entity": "uf:PA"})
    assert "145 MW [1]" in data.text
    refs = json.loads(data.text.splitlines()[1][6:])
    assert [r["run_id"] for r in refs] == [second["id"], rid]
    prompt = json.loads(route.calls[0].request.content)["messages"][-1]["content"]
    assert "[1] Importação local" in prompt and "uf:PA" in prompt
    assert not copilot.build_context(db, "Compare", indicator="local.serie_teste", entity="uf:RJ")[1]
    for question in ("Qual o valor de serie_teste no Pará?", "Valor para serie_teste em PA"):
        _, evidence = copilot.build_context(db, question)
        assert any(r.get("entity") == "uf:PA" and r.get("run_id") == second["id"] for r in evidence)


@pytest.mark.parametrize("bad", ["31/02/2025;1;SP", "2025-01-01;NaN;RJ", "2025-01-01;5;ZZ", "2025-01-02;2;PA"])
def test_invalid_rows_do_not_publish(client, db, bad):
    src = file(f"data;valor;uf\n2025-01-02;1;PA\n{bad}".encode())
    body = publication(src, client.post(PREVIEW, json=src).json()["digest"], "invalid")
    assert client.post(PUBLISH, json=body).status_code == 422
    assert db.get(Indicator, "local.invalid") is None


def test_xlsx_dates_and_reject_formulas(client):
    book = Workbook()
    book.active.append(["data", "valor", "uf"])
    book.active.append([date(2025, 2, 2), 12.5, "RJ"])
    buffer = io.BytesIO()
    book.save(buffer)
    source = file(buffer.getvalue(), "xlsx")
    preview = client.post(PREVIEW, json=source).json()
    assert preview["sample"][0] == ["2025-02-02", "12.5", "RJ"]
    assert client.post(PUBLISH, json=publication(source, preview["digest"], "planilha")).status_code == 201
    book.active["B2"] = "=2+2"
    buffer = io.BytesIO()
    book.save(buffer)
    assert client.post(PREVIEW, json=file(buffer.getvalue(), "xlsx")).status_code == 422
    assert client.post(PREVIEW, json=file(b"bad file", "xlsx")).status_code == 422


@respx.mock
def test_registered_json_only(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "import_apis", {"Dados": "https://external.test/dados"})
    assert "external.test" not in client.get("/api/imports/sources").text
    respx.get("https://external.test/dados").mock(return_value=httpx.Response(200, json={
        "items": [{"data": "2025-03-04", "valor": 12, "uf": "BR"}]}))
    assert client.post(PREVIEW, json={"kind": "api", "source": "https://example.org"}).status_code == 422
    source = {"kind": "api", "source": "Dados"}
    preview = client.post(PREVIEW, json=source).json()
    assert client.post(PUBLISH, json=publication(source, preview["digest"], "api")).status_code == 201


def test_read_only_database_and_permissions(client, db, tmp_path, monkeypatch):
    path = tmp_path / "dataset.db"
    with sqlite3.connect(path) as source:
        source.execute("CREATE TABLE valores (data text, valor real, uf text)")
        source.execute("INSERT INTO valores VALUES ('2025-02-05', 120, 'PE')")
    monkeypatch.setattr(get_settings(), "import_databases", {"Dados": {"url": f"sqlite:///{path}", "table": "valores"}})
    assert str(path) not in client.get("/api/imports/sources").text
    source = {"kind": "database", "source": "Dados"}
    preview = client.post(PREVIEW, json=source).json()
    assert preview["sample"][0] == ["2025-02-05", "120.0", "PE"]
    body = publication(source, preview["digest"], "sqlite")
    assert client.post(PUBLISH, json=body).status_code == 201
    obs = db.scalar(select(Observation).where(Observation.indicator == "local.sqlite"))
    assert obs.entity_id == "uf:PE"
    try:
        app.dependency_overrides[current_user] = lambda: User("ana", ["viewer"])
        assert client.get("/api/imports/sources").status_code == 403
        assert client.post(PREVIEW, json=source).status_code == 403
        assert client.post(PUBLISH, json=body).status_code == 403
    finally:
        app.dependency_overrides.clear()
