import base64
from datetime import UTC, datetime

import httpx
import respx

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.models import Event, IngestionRun
from app.services import provenance


def series(client, key, value=42):
    raw = f"data,valor,uf\n2025-11-01,{value},PA".encode()
    source = {"kind": "csv", "content": base64.b64encode(raw).decode()}
    preview = client.post("/api/imports/preview", json=source).json()
    payload = {**source, "key": key, "digest": preview["digest"], "label": "Geração experimental",
               "date_column": "data", "value_column": "valor", "entity_column": "uf", "unit": "MW"}
    r = client.post("/api/imports/publish", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def test_lineage_scopes_views_and_versions(client, monkeypatch):
    first = series(client, "geracao_teste")
    last = series(client, "geracao_teste", 51)
    query = {"indicator": first["indicator"], "entity": "uf:PA"}
    endpoint = "/api/analytics/lineage"
    project = client.post("/api/projects", json={"name": "Equipe do Norte", "demo": True}).json()["id"]
    other = client.post("/api/projects", json={"name": "Projeto reservado", "demo": True}).json()["id"]
    assert client.put(f"/api/projects/{project}/members", json={"username": "maria", "role": "viewer"}).is_success
    chart = {**query, "type": "chart"}
    rule = {**query, "type": "threshold", "op": ">=", "value": 5}
    for pid, name, items, shared in [
        (project, "Privado", [chart], False),
        (project, "Painel PA", [{"type": "cases"}, chart], True),
        (project, "Painel RJ", [{**chart, "entity": "uf:RJ"}], True),
        (project, "Decisão", [rule], True),
        (other, "Sigiloso", [chart], True),
    ]:
        kind = "pipeline" if items == [rule] else "dashboard"
        r = client.post(f"/api/projects/{pid}/views", json={"name": name, "kind": kind, "items": items, "shared": shared})
        assert r.status_code == 201
    info = client.get(endpoint, params=query).json()
    assert info["point"] == {"date": "2025-11-01", "value": 51}
    assert [r["run_id"] for r in info["revisions"]] == [last["id"], first["id"]]
    assert info["revisions"][0]["previous_value"] == 42
    assert len(info["uses"]) == 4
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("maria", ["viewer"]))
    scoped = client.get(endpoint, params=query).json()
    assert {u["name"]: u["blocks"] for u in scoped["uses"]} == {"Painel PA": [2], "Decisão": [1]}
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("fora", ["viewer"]))
    assert not client.get(endpoint, params=query).json()["uses"]


def test_timeline_filters_stable_paging_and_origins(client, db):
    batch = IngestionRun(connector="teste", status="success")
    db.add(batch)
    db.flush()
    db.info.update(ingestion_run=batch, source_url="https://example.org")
    for i in range(32):
        key = f"teste:data:{i:02}"
        db.add(Event(id=key, kind="fire", title=key, entity_id="uf:PA" if i < 31 else "uf:SP", source="teste",
                     occurred_at=datetime(2005, 3, 4, 23, 59, 59, tzinfo=UTC)))
        provenance.record(db, "event", key, key, "2005-03-04", {})
    db.commit()
    path = "/api/atlas/timeline"
    filters = {"start": "2005-03-04", "end": "2005-03-04", "uf": "PA", "kind": "fire"}
    data = client.get(path, params=filters).json()
    assert data["counts"] == {"fire": 31} and len(data["items"]) == 30
    assert data["items"][0]["run_id"] == batch.id
    second = client.get(path, params={**filters, "page": 2}).json()
    assert [event["id"] for event in second["items"]] == ["teste:data:30"]
    features = client.get("/api/atlas/events.geojson", params=filters).json()["features"]
    assert [f["id"] for f in features] == [e["id"] for e in data["items"] + second["items"]]
    assert all(f["geometry"] is None and f["properties"]["run_id"] == batch.id for f in features)
    assert client.get(path, params={**filters, "kind": "news"}).json()["total"] == 0
    for invalid in [{"start": "2005-03-05"}, {"uf": "ZZ"}, {"page": 0}]:
        assert client.get(path, params={**filters, **invalid}).status_code == 422


def test_evaluate_retrieval_without_supplying_the_answer(client, monkeypatch):
    run = series(client, "capacidade")
    monkeypatch.setattr("app.services.llm.chat_stream", lambda *a, **kw: (_ for _ in ()).throw(AssertionError()))
    path = "/api/ai/evaluate"
    expected = {"indicator": run["indicator"], "entity": "uf:PA", "question": "Qual a capacidade no Pará?"}
    result = client.post(path, json={"checks": [expected, {**expected, "question": "xyz123semregistro"},
                                               {**expected, "entity": "uf:SC"}]}).json()
    assert [r["status"] for r in result["results"]] == ["matched", "missed", "no_data"]
    match = result["results"][0]
    assert match["rank"] == 1 and match["evidence"][0]["run_id"] == run["id"]
    project = client.post("/api/projects", json={"name": "Histórico do indicador", "demo": True}).json()["id"]
    history = f"/api/projects/{project}/research"
    saved = client.post(history + "/retrieval", json={"checks": [expected]}).json()
    replay = client.get(history + f"/history/retrieval/{saved['id']}").json()["payload"]
    assert saved["score"] == 1 and replay["results"][0] == match
    for invalid in [[], [expected] * 6, [{**expected, "question": " "}]]:
        assert client.post(path, json={"checks": invalid}).status_code == 422


@respx.mock
def test_monitoring_requires_the_configured_model_tag(client, monkeypatch):
    route = respx.get("http://ollama.test/api/tags")
    route.mock(return_value=httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}, {"name": "local:latest"}]}))
    monkeypatch.setattr(get_settings(), "ollama_model", "qwen2.5:7b")
    assert not client.get("/api/status").json()["llm"]["chat_model_ready"]
    monkeypatch.setattr(get_settings(), "ollama_model", "local")
    assert client.get("/api/status").json()["llm"]["chat_model_ready"]


def test_monitoring_and_workspace_access(client, monkeypatch):
    info = client.get("/api/platform/overview").json()
    assert info["worker"] == "disabled" and info["queued"] >= 0
    assert "url" not in str(info)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("sem-papel", []))
    for endpoint in ("/platform/overview", "/atlas/timeline", "/analytics/lineage?indicator=bcb.selic"):
        assert client.get("/api" + endpoint).status_code == 403
    assert client.post("/api/ai/evaluate", json={"checks": []}).status_code == 403
