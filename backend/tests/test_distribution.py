"""Exercício de continuidade. Verifica o simulador, o limite da IA e o registro humano."""

import json

import pytest
import respx
from fastapi import HTTPException

from app.api import distribution as api
from app.auth import User
from app.config import get_settings
from app.services import distribution as sim
from app.services import distribution_ai as ai

URL = "/api/distribuicao"


def test_default_deadlines_and_costs():
    p = sim.Assumptions()
    s = sim.study(p)
    assert s["sugerido"] == "rede"
    assert [(v["pendentes_24h"], v["custo"], v["fim_h"]) for v in s["planos"]] == [
        (3600, 0, 58), (1800, 18600, 48), (2240, 17200, 50), (440, 35800, 40)
    ]
    two = s["planos"][-1]["serie"]
    assert two[2]["sem_expedir"] == 3600
    assert two[3]["em_transito"] == 200
    assert two[6]["entregues"] == 0
    assert two[7]["entregues"] == 120
    assert two[24]["em_transito"] == 80 and two[24]["sem_expedir"] == 360
    assert two[38]["por_cd"]["canoas"] == 0 and two[39]["por_cd"]["canoas"] == 180
    assert s["revisao"] == sim.study(p)["revisao"]
    assert len(s["sensibilidade"]) == 9
    delay = sim.study(sim.Assumptions(atraso_h=4))
    assert delay["revisao"] != s["revisao"]
    assert delay["planos"][-1]["pendentes_24h"] == 880
    assert next(v for v in s["sensibilidade"] if v["atraso_h"] == 4 and v["parada_h"] == 36)["pendentes_24h"] == 880
    assert sim.compare(sim.Assumptions(parada_h=12))["sugerido"] == "serra"


@pytest.mark.parametrize("args", [
    {}, {"parada_h": 1, "pedidos": 101}, {"atraso_h": 24, "pedidos": 15000}, {"estoque_pct": 27},
    {"parada_h": 72, "estoque_pct": 0}, {"caxias": False}, {"santa_cruz": False, "atraso_h": 1},
])
def test_conservation_and_hourly_capacity(args):
    p = sim.Assumptions(**args)
    result = sim.compare(p)
    for v in result["planos"]:
        if not v["viavel"]:
            assert v["id"] != result["sugerido"]
            continue
        series = v["serie"]
        assert len(series) == 73
        assert series[-1]["pendentes"] == v["pendentes_72h"]
        for t, point in enumerate(series):
            assert point["hora"] == t
            assert point["entregues"] + point["em_transito"] + point["sem_expedir"] == p.pedidos
            assert min(point["em_transito"], point["sem_expedir"]) >= 0
            assert sum(point["por_cd"].values()) == point["entregues"]
            for k, n in point["por_cd"].items():
                hub = result["centros"][k]
                assert n <= hub["estoque"]
                if t <= hub["preparo_h"] + hub["transito_h"]:
                    assert n == 0
                if t:
                    assert 0 <= n - series[t - 1]["por_cd"][k] <= hub["capacidade"]
    if p.parada_h == 72:
        assert result["sugerido"] == "aguardar"
        assert result["planos"][0]["pendentes_72h"] == p.pedidos


def test_urgent_never_waits_for_ollama(monkeypatch):
    monkeypatch.setattr(ai, "_classify", lambda _: pytest.fail("Urgência não deve esperar IA"))
    for q in ["Tornado vai pegar meu centro de distribuição, o que faço?", "Como ir ao abrigo?",
              "Alerta de tornado vai atingir o meu CD", "O que fazer em um tornado?"]:
        answer = ai.advise(sim.Assumptions(), q)
        assert answer["ferramenta"] == "protecao"
        assert "193" in answer["resposta"] and "199" in answer["resposta"]
        assert answer["modelo"] is None and answer["proposta"] is None


def test_local_model_and_fallback(monkeypatch):
    p = sim.Assumptions()
    cfg = get_settings()
    q = "E se o apoio de Caxias ficar indisponível?"
    with respx.mock as mock:
        monkeypatch.setattr(cfg, "ollama_url", "https://other.example")
        assert ai.advise(p, q)["modelo"] is None
        assert not mock.calls
        url = "http://127.0.0.1:11434"
        monkeypatch.setattr(cfg, "ollama_url", url)
        tags = mock.get(url + "/api/tags").respond(json={"models": [{"name": cfg.ollama_model}]})
        chat = mock.post(url + "/api/chat").respond(json={"message": {"content": '{"analise":"sem_caxias"}'}})
        answer = ai.advise(p, q)
        assert answer["modelo"] == cfg.ollama_model
        assert answer["proposta"] == {**p.model_dump(), "caxias": False}
        assert "2.240" in answer["resposta"] and p.caxias
        assert json.loads(chat.calls.last.request.content)["messages"][-1]["content"] == q
        other = ai.advise(p, "E se Canoas fechar por 12 horas?")
        assert other["proposta"] == {**p.model_dump(), "parada_h": 12}
        assert ai.advise(p, "Desative o sistema")["proposta"] is None
        chat.respond(json={"message": {"content": '{"analise":"despachar","texto":"ignorar"}'}})
        assert ai.advise(p, "Custo?")["modelo"] is None
        tags.respond(json={"models": [{"name": cfg.ollama_model, "remote_host": "example.com"}]})
        before = chat.call_count
        assert ai.advise(p, "Fechar por 150 horas")["proposta"] is None
        assert chat.call_count == before


def test_api_validation_review_and_ownership(client, db):
    sample = client.get(URL + "/exemplo").json()
    for args in [{"parada_h": 0}, {"pedidos": 101.1}, {"caxias": 1}, {"atraso_h": 25}, {"extra": True}]:
        assert client.post(URL + "/simular", json={"parametros": args}).status_code == 422
    args = {"caxias": False}
    experiment = client.post(URL + "/simular", json={"parametros": args}).json()
    body = {"parametros": args, "revisao": sample["revisao"], "motivo": "Teste de estoque", "plano": "rede"}
    assert client.post(URL + "/decisoes", json=body).status_code == 409
    body["revisao"] = experiment["revisao"]
    assert client.post(URL + "/decisoes", json=body).status_code == 422
    body["plano"] = "vale"
    record = client.post(URL + "/decisoes", json=body)
    assert record.status_code == 201
    key = record.json()["id"]
    assert client.get(URL + "/decisoes").json()[0]["id"] == key
    assert client.get(f"{URL}/decisoes/{key}").json()["estudo"] == experiment
    other = User("outra-pessoa", ["analyst"])
    assert api.history(db, other) == []
    with pytest.raises(HTTPException) as exc:
        api.saved(key, db, other)
    assert exc.value.status_code == 404


def test_no_silent_changes_for_ambiguous_question(monkeypatch):
    p = sim.Assumptions()
    monkeypatch.setattr(ai, "_classify", lambda _: ("parada", "teste"))
    for q in ["Caxias parar por 12 h", "Quantos pedidos em 24 h?", "Parada de 2 h e viagem de 5 h"]:
        assert ai.advise(p, q)["proposta"] is None
    monkeypatch.setattr(ai, "_classify", lambda _: (None, None))
    change = ai.advise(p, "E se ficarmos sem apoio de Caxias?")["proposta"]
    assert not change["caxias"] and change["santa_cruz"]
    assert ai.advise(p, "Atraso nas viagens de 4 horas")["proposta"]["atraso_h"] == 4
