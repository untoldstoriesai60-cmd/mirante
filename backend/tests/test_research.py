import json
import runpy
from datetime import date, timedelta
from pathlib import Path

import pytest
import respx
from fastapi import HTTPException
from httpx import Response

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.services import llm, price_assistant, prices


def project(client, name):
    key = client.post("/api/projects", json={"name": name, "demo": True}).json()["id"]
    return f"/api/projects/{key}"


def original(key="sp-461889", **overrides):
    data = prices.samples()[key]
    return (
        dict(source=key, pack=next(iter(data["packs"])), fingerprint=data["fingerprint"], quantity=100)
        | overrides
    )


def save(client, path, **changes):
    body = dict(filters=original(**changes), note="Comparar quantidade e embalagem antes de contratar.")
    r = client.post(path + "/studies", json=body)
    assert r.is_success, r.text
    return r.json()


def test_reference_and_exclusions(client):
    path = project(client, "Preço e embalagem") + "/research"
    source = client.get(path + "/lots/sp-461889").json()
    assert len(source["rows"]) == 121
    assert "Fornecedor" not in json.dumps(source)
    for data in prices.samples().values():
        assert data["fingerprint"] == prices.digest(
            {k: v for k, v in data.items() if k not in {"fingerprint", "hashes", "urls", "fetched"}}
        )

    def preview(**changes):
        return client.post(path + "/preview", json=original(**changes))

    data = preview().json()
    assert data["included"] == 97 and data["count"] == 88
    assert data["counts"] == {"ambiguous": 2, "unit": 11, "pack": 7, "result": 4}
    assert data["summary"]["median"] == "19.96"
    camp = preview(city="3509502").json()
    assert camp["included"] == 4 and camp["count"] == 3
    assert camp["summary"]["median"] == "19.85" and camp["summary"]["total"] == "1985.00"
    assert camp["summary"]["sensitivity"] == {"by_item": "18.725", "without_one": None}
    assert data["summary"]["sensitivity"]["without_one"] == ["19.96", "19.96"]
    assert camp["points"][0]["price"] == "17.6" and len(camp["points"][0]["ids"]) == 2
    drop = {camp["points"][1]["ids"][0]: "Entrega incompatível"}
    assert preview(city="3509502", excluded=drop).json()["summary"] is None
    assert preview(excluded=drop).json()["counts"]["manual"] == 1
    assert preview(excluded={next(iter(data["reasons"])): "Retirar sem duplicar"}).status_code == 422
    assert preview(excluded={"1": "a"}).status_code == 422
    assert preview(minimum=500, maximum=300).status_code == 422
    assert preview(fingerprint="0" * 64).status_code == 409
    assert preview(quantity=True).status_code == 422
    assert preview(pack="500kg").status_code == 422
    assert (
        client.post(
            path + "/studies",
            json=dict(filters=original(city="3509502", excluded=drop), note="Amostra insuficiente."),
        ).status_code
        == 422
    )
    report = save(client, path, city="3509502")
    assert save(client, path, city="3509502")["existing"]
    saved = client.get(path + "/history/study/" + str(report["id"])).json()
    assert saved["payload"]["analysis"] == camp and saved["digest"] == prices.digest(saved["payload"])
    assert not client.get(path + "/history/study?before=" + str(report["id"])).json()["items"]


def test_local_agent_and_trials(client, monkeypatch):
    path = project(client, "Assistente de preços") + "/research"
    report = save(client, path, city="3509502")
    prefix = path + "/studies/" + str(report["id"])

    def ask(question, engine="rules"):
        return client.post(prefix + "/ask", json={"question": question, "engine": engine})

    a = ask("Qual é a mediana?").json()
    assert "19,85" in a["text"] and a["references"] == ["11472521"]
    scope = ask("Qual o total de processos?").json()
    assert "18,725" in scope["text"] and "abaixo do mínimo" in scope["text"]
    assert "CAMPINAS" in scope["context"]
    assert ask("Qual a receita amanhã?").json()["intent"] == "unknown"
    assert ask("Qual é o total para 20 caixas?", "guided").json()["mode"] == "guard"
    cases = price_assistant.EXAMPLES
    res = client.post(prefix + "/test", json={"engine": "rules", "cases": cases}).json()
    assert res["score"] == len(cases)

    def fake(messages, **kwargs):
        assert set(messages[1]) == {"role", "content"}
        assert "3509502" not in str(messages)
        return {"content": '{"intent":"total","value":50000}'}

    monkeypatch.setattr(llm, "chat", fake)
    guarded = ask("Qual é o custo total?", "guided").json()
    assert guarded["mode"] == "invalid" and "50000" not in str(guarded)
    trial = client.post(prefix + "/test", json={"engine": "guided", "cases": cases}).json()
    assert trial["score"] == 2 and trial["suite"] == res["suite"]
    assert (
        client.get(path + "/history/trial/" + str(trial["id"])).json()["payload"]["rows"][0]["mode"]
        == "invalid"
    )
    monkeypatch.setattr(llm, "chat", lambda *a, **k: {"content": '{"intent":"total"}'})
    assert "1.985,00" in ask("Valor a gastar?", "guided").json()["text"]

    def down(*a, **k):
        raise llm.LLMUnavailable()

    monkeypatch.setattr(llm, "chat", down)
    assert ask("Qual é a mediana?", "ollama").status_code == 503
    assert len(client.get(path + "/history/trial").json()["items"]) == 2


def test_research_permissions_and_actions(client, monkeypatch):
    a, b = project(client, "Preço privado A"), project(client, "Preço privado B")
    first = save(client, a + "/research")
    other = save(client, b + "/research")
    study = {"kind": "study", "id": first["id"]}
    assert client.post(b + "/plans/preview", json=study).status_code == 404
    response = client.post(
        a + "/plans",
        json={
            "source": study,
            "note": "Revisar embalagem",
            "title": "Validar amostra",
            "priority": "normal",
            "assignee": "local",
            "due": str(date.today() + timedelta(days=3)),
        },
    )
    assert response.json()["source"]["digest"] == first["digest"]
    checks = {"checks": [{"question": "Qual é o valor do teste?", "indicator": "nao.ha"}]}
    retrieval = client.post(a + "/research/retrieval", json=checks).json()
    assert retrieval["score"] == 0
    assert client.post(a + "/plans/preview", json={"kind": "study", "id": retrieval["id"]}).status_code == 404
    assert client.put(a + "/members", json=dict(username="leitor", role="viewer")).is_success
    monkeypatch.setattr(get_settings(), "auth_enabled", True)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("leitor", ["analyst"]))
    assert client.get(b + "/research").status_code == 404
    assert client.get(a + "/research/history/study/" + str(other["id"])).status_code == 404
    assert client.get(a + "/research/history/study").json()["items"][0]["id"] == first["id"]
    assert "no-store" in client.get(a + "/research/history/trial").headers["cache-control"]
    assert (
        client.post(
            a + "/research/studies", json=dict(filters=original(), note="Bloquear escrita")
        ).status_code
        == 403
    )
    assert client.post(a + "/research/retrieval", json=checks).status_code == 403
    assert (
        client.post(
            a + "/research/studies/" + str(first["id"]) + "/ask",
            json={"engine": "guided", "question": "qual o valor?"},
        ).status_code
        == 403
    )
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("automacao", ["admin"]))
    assert client.get(a + "/research").status_code == 403


def test_pagination_and_integrity(client):
    path = project(client, "Compras ao vivo") + "/research"
    scope = dict(uf="SP", start="2025-01-01", end="2025-02-01", code="111")
    query = prices.Query(**scope)
    row = dict(
        idCompra=12345678912345678,
        dataCompra="2025-01-01",
        dataResultado="2025-01-14",
        codigoItemCatalogo=111,
        estado="SP",
        descricaoItem="Material",
        nomeUnidadeFornecimento="Unidade",
        siglaUnidadeFornecimento="UN",
        codigoMunicipio=3509502,
        municipio="Campinas",
        codigoUasg="10",
        quantidade=30,
        precoUnitario=0.12345678,
        niFornecedor="não preservar",
    )

    def page(n):
        return dict(
            totalRegistros=501,
            totalPaginas=2,
            paginasRestantes=2 - n,
            resultado=[
                dict(row, idCompraItem=str(row["idCompra"]) + f"{i:05d}", idItemCompra=i)
                for i in range(500 * (n - 1), min(500 * n, 501))
            ],
        )

    with respx.mock:
        req = respx.get(query.url(1)).mock(return_value=Response(200, json=page(1)))
        tail = respx.get(query.url(2)).mock(return_value=Response(200, json=page(2)))
        r = client.post(path + "/lots", json=scope)
        assert r.is_success and tail.called
        lot = client.get(path + "/lots/l" + str(r.json()["id"])).json()
        assert len(lot["rows"]) == 501 and lot["rows"][0]["price"] == "0.12345678"
        assert "não preservar" not in str(lot)
        tail.mock(return_value=Response(200, json=page(2) | {"resultado": []}))
        assert client.post(path + "/lots", json=scope).status_code == 502
        req.mock(return_value=Response(200, json={"totalRegistros": 1550}))
        assert client.post(path + "/lots", json=scope).status_code == 422
    assert len(client.get(path + "/history/lot").json()["items"]) == 1
    with pytest.raises(HTTPException):
        prices.collect(query, lambda url: b'{"totalRegistros":0}', "2025-01-01")


def test_domain_terms_and_boundaries(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("Termos claros não requerem o modelo no modo híbrido.")

    monkeypatch.setattr(llm, "chat", unexpected)
    for text, expected in [
        ("Total de processos da pesquisa?", "scope"),
        ("Qual a referência unitária?", "median"),
        ("Quantidade de compras?", "scope"),
    ]:
        assert price_assistant.route(text, "guided") == (expected, "term")
    for engine in ("guided", "ollama", "rules"):
        assert price_assistant.route("Qual a diferença entre as cidades?", engine) == ("unknown", "guard")
    for case in price_assistant.CHALLENGE:
        assert price_assistant.route(case["question"], "rules")[0] == case["expected"]


def test_sensitivity_and_precision():
    from decimal import Decimal
    from statistics import median

    for numbers in [
        ["0.00000001", "0.00000002", "0.00000003", "0.00000004"],
        ["1", "1", "3", "4", "6"],
        ["2", "3", "5", "7", "19", "21"],
    ]:
        data = dict(
            fingerprint="a" * 64,
            packs={"UN": len(numbers)},
            rows=[
                dict(id=str(i), purchase=str(i), issue="", pack="UN", quantity="1", price=p)
                for i, p in enumerate(numbers)
            ],
        )
        analysis = prices.analyze(
            data, prices.Filters(**original(fingerprint=data["fingerprint"], pack="UN"))
        )
        values = list(map(Decimal, numbers))
        alternatives = [median(values[:i] + values[i + 1 :]) for i in range(len(values))]
        bounds = analysis["summary"]["sensitivity"]["without_one"]
        assert list(map(Decimal, bounds)) == [min(alternatives), max(alternatives)]
        assert "E-" not in json.dumps(analysis)


def test_independent_check(client):
    root = Path(__file__).resolve().parents[2]
    verifier = runpy.run_path(str(root / "tools/conferir_precos.py"))["verify"]
    base = project(client, "Verificação independente") + "/research"
    ref = save(client, base, city="3509502", quantity=200)
    study = client.get(base + "/history/study/" + str(ref["id"])).json()
    count, price, cost = verifier(study, ref["digest"])
    assert (count, str(price), str(cost)) == (3, "19.85", "3970.00")
    study["payload"]["analysis"]["summary"]["total"] = "1.00"
    with pytest.raises(ValueError, match="Identificação"):
        verifier(study, ref["digest"])
    study["digest"] = prices.digest(study["payload"])
    with pytest.raises(ValueError, match="total"):
        verifier(study, study["digest"])
