"""Explorador de objetos: filtros, gráficos, vínculos, marcações e explorações salvas."""

import pytest

from app.auth import User, current_user
from app.main import app
from app.models import Entity, EntityType
from app.platform_models import MarkingGrant, PersonalDataAccess
from app.services import security
from app.services.store import upsert_entity, upsert_relation

LIA = User(username="lia", roles=["analyst"])
TIPO = "xp_contrato"


@pytest.fixture
def dados(db):
    if db.get(EntityType, TIPO) is None:
        db.add(EntityType(key=TIPO, label="Contrato (teste)", properties_schema={
            "valor": {"type": "number", "label": "Valor"},
            "situacao": {"type": "string", "label": "Situação"},
            "assinatura": {"type": "date", "label": "Assinatura"},
            "cpf_gestor": {"type": "string", "label": "CPF do gestor", "marking": "DADOS_PESSOAIS"},
        }))
        db.add(EntityType(key="xp_orgao", label="Órgão (teste)", properties_schema={
            "esfera": {"type": "string", "label": "Esfera"}}))
        db.commit()
        for i, esfera in enumerate(["municipal", "estadual"]):
            upsert_entity(db, f"xp_orgao:{i}", "xp_orgao", f"Órgão {i}", properties={"esfera": esfera},
                          source="teste")
        for i in range(20):
            upsert_entity(db, f"{TIPO}:{i}", TIPO, f"Contrato {i:02d} de obras" if i % 2 else f"Contrato {i:02d}",
                          properties={"valor": 1000 * (i + 1), "situacao": ["vigente", "encerrado"][i % 4 == 0],
                                      "assinatura": f"2026-{(i % 6) + 1:02d}-10", "cpf_gestor": "***123456**"},
                          lat=-22.9 + i * 0.01, lon=-47.06, source="teste")
            upsert_relation(db, f"{TIPO}:{i}", f"xp_orgao:{i % 2}", "contratado_por", source="teste")
        upsert_entity(db, f"{TIPO}:sigiloso", TIPO, "Contrato reservado", properties={"valor": 99},
                      markings=["SECRETO"], source="teste")
        upsert_entity(db, f"{TIPO}:pessoal", TIPO, "Contrato de Maria", properties={"valor": 5, "situacao": "vigente"},
                      markings=["DADOS_PESSOAIS"], source="teste")
        db.commit()
    yield


def consulta(client, **body):
    body.setdefault("tipo", TIPO)
    r = client.post("/api/explorador/consulta", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_types_and_default_charts(client, dados):
    tipos = {t["key"]: t for t in client.get("/api/explorador/tipos").json()}
    assert tipos[TIPO]["objetos"] == 22
    assert {"tipo_relacao": "contratado_por", "direcao": "saida", "tipo": "xp_orgao"} in tipos[TIPO]["vinculos"]
    out = consulta(client)
    assert out["total"] == 22 and len(out["itens"]) == 22
    charts = {c["campo"]: c for c in out["graficos"]}
    assert charts["properties.valor"]["tipo"] == "histograma"
    assert charts["properties.valor"]["estatisticas"]["max"] == 20000
    assert charts["properties.situacao"]["tipo"] == "lista"
    assert charts["properties.assinatura"]["tipo"] == "datas"
    assert charts["geo"]["tipo"] == "mapa" and charts["geo"]["total"] == 20
    assert out["vinculos"][0]["tipo"] == "xp_orgao"


def test_filters_compose(client, dados):
    vig = consulta(client, filtros=[{"op": "em", "campo": "properties.situacao", "valores": ["vigente"]}])
    # O contrato com dado pessoal fica de fora: sem finalidade aberta, filtros não o avaliam.
    assert vig["total"] == 15 and vig["protegidos_fora_do_filtro"] == 1
    faixa = consulta(client, filtros=[{"op": "entre", "campo": "properties.valor", "min": 5000, "max": 8000}])
    assert faixa["total"] == 4
    texto = consulta(client, filtros=[{"op": "texto", "valor": "obras"}])
    assert texto["total"] == 10
    nao = consulta(client, filtros=[{"op": "texto", "valor": "obras", "negar": True}])
    assert nao["total"] == 11
    ou = consulta(client, filtros=[{"op": "ou", "filtros": [
        {"op": "entre", "campo": "properties.valor", "max": 2000},
        {"op": "entre", "campo": "properties.valor", "min": 19000}]}])
    assert {i["id"] for i in ou["itens"]} >= {f"{TIPO}:0", f"{TIPO}:1", f"{TIPO}:18", f"{TIPO}:19"}
    datas = consulta(client, filtros=[{"op": "entre", "campo": "properties.assinatura", "min": "2026-01-01",
                                      "max": "2026-01-31"}])
    assert datas["total"] == 4
    vazio = consulta(client, filtros=[{"op": "vazio", "campo": "properties.assinatura"}])
    assert vazio["total"] == 1  # o sigiloso; o pessoal está fora por falta de finalidade
    caixa = consulta(client, filtros=[{"op": "caixa", "campo": "geo", "min_lat": -22.905, "max_lat": -22.875,
                                      "min_lon": -48, "max_lon": -47}])
    assert caixa["total"] == 3
    ordem = consulta(client, ordenar="-properties.valor", limite=2)
    assert [i["id"] for i in ordem["itens"]] == [f"{TIPO}:19", f"{TIPO}:18"]
    assert client.post("/api/explorador/consulta", json={"tipo": TIPO, "filtros": [{"op": "xyz"}]}).status_code == 422


def test_link_filters_and_pivot(client, dados):
    municipal = consulta(client, filtros=[{"op": "vinculo", "tipo_relacao": "contratado_por", "direcao": "saida",
                                          "alvo": {"tipo": "xp_orgao", "filtros": [
                                              {"op": "em", "campo": "properties.esfera", "valores": ["municipal"]}]}}])
    assert municipal["total"] == 10
    assert all(int(i["id"].split(":")[1]) % 2 == 0 for i in municipal["itens"])
    sem = consulta(client, filtros=[{"op": "vinculo", "negar": True}])
    assert sem["total"] == 1  # o sigiloso; o pessoal fica fora sem finalidade aberta
    especifico = consulta(client, filtros=[{"op": "vinculo", "alvo": {"ids": ["xp_orgao:1"]}}])
    assert especifico["total"] == 10
    # Pivô: órgãos ligados a contratos acima de 15 mil.
    pivo = consulta(client, tipo="xp_orgao", filtros=[{"op": "vinculo", "direcao": "entrada", "alvo": {
        "tipo": TIPO, "filtros": [{"op": "entre", "campo": "properties.valor", "min": 16000}]}}])
    assert pivo["total"] == 2


def test_restricted_user_sees_only_what_markings_allow(client, db, dados):
    if db.get(MarkingGrant, ("lia", "DADOS_PESSOAIS")) is None:
        db.add(MarkingGrant(username="lia", marking="DADOS_PESSOAIS", granted_by="admin", justification="teste"))
        db.commit()
    app.dependency_overrides[current_user] = lambda: LIA
    try:
        out = consulta(client)
        ids = {i["id"] for i in out["itens"]}
        assert f"{TIPO}:sigiloso" not in ids and out["total"] == 21
        assert out["protegidos"] == 1
        pessoal = next(i for i in out["itens"] if i["id"] == f"{TIPO}:pessoal")
        assert pessoal["redacted"] and pessoal["name"] == security.REDACTED
        assert next(i for i in out["itens"] if i["id"] == f"{TIPO}:3")["properties"]["cpf_gestor"] == "[protegido]"
        props = {p["campo"]: p["acesso"] for p in out["propriedades"]}
        assert props["properties.cpf_gestor"] == "protegida"
        assert "properties.cpf_gestor" not in {c["campo"] for c in out["graficos"]}
        situacao = next(c for c in out["graficos"] if c["campo"] == "properties.situacao")
        assert situacao["protegidos"] == 1 and sum(v["n"] for v in situacao["valores"]) == 20
        # Filtrar ou agregar por propriedade protegida é recusado.
        r = client.post("/api/explorador/consulta", json={"tipo": TIPO, "filtros": [
            {"op": "em", "campo": "properties.cpf_gestor", "valores": ["***123456**"]}]})
        assert r.status_code == 403
        # Com filtro, o objeto pessoal sai do resultado: o filtro revelaria o conteúdo.
        vig = consulta(client, filtros=[{"op": "em", "campo": "properties.situacao", "valores": ["vigente"]}])
        assert vig["total"] == 15
        # Com finalidade aberta, entra e o acesso fica registrado.
        security.open_checkpoint(db, LIA, "DADOS_PESSOAIS", "investigacao", "lgpd_4_iii",
                                 "Auditoria de contratos da secretaria, processo 12/2026", 1)
        antes = db.query(PersonalDataAccess).filter_by(username="lia", action="explorar").count()
        vig = consulta(client, filtros=[{"op": "em", "campo": "properties.situacao", "valores": ["vigente"]}])
        assert vig["total"] == 16
        assert db.query(PersonalDataAccess).filter_by(username="lia", action="explorar").count() == antes + 1
    finally:
        app.dependency_overrides.clear()


def test_saved_explorations_and_lists(client, dados):
    r = client.post("/api/explorador/salvos", json={
        "tipo_salvo": "exploracao", "nome": "Contratos vigentes", "tipo": TIPO,
        "spec": {"filtros": [{"op": "em", "campo": "properties.situacao", "valores": ["vigente"]}]}})
    assert r.status_code == 201
    bad = client.post("/api/explorador/salvos", json={"nome": "Ruim", "tipo": TIPO, "spec": {"filtros": [{"op": "?"}]}})
    assert bad.status_code == 422
    lista = client.post("/api/explorador/salvos", json={
        "tipo_salvo": "lista", "nome": "Para revisar", "tipo": TIPO,
        "ids": [f"{TIPO}:1", f"{TIPO}:2", f"{TIPO}:sigiloso", "nao:existe"]}).json()
    assert lista["objetos"] == 3  # o inexistente sai; o sigiloso entra porque o usuário local o vê
    na_lista = consulta(client, filtros=[{"op": "lista", "id": lista["id"]}])
    assert na_lista["total"] == 3
    app.dependency_overrides[current_user] = lambda: LIA
    try:
        assert client.get(f"/api/explorador/salvos/{lista['id']}").status_code == 404  # não compartilhada
    finally:
        app.dependency_overrides.clear()
    client.put(f"/api/explorador/salvos/{lista['id']}", json={
        "tipo_salvo": "lista", "nome": "Para revisar", "tipo": TIPO, "compartilhado": True,
        "ids": [f"{TIPO}:1", f"{TIPO}:2", f"{TIPO}:sigiloso"]})
    app.dependency_overrides[current_user] = lambda: LIA
    try:
        vista = client.get(f"/api/explorador/salvos/{lista['id']}").json()
        assert vista["ids"] == [f"{TIPO}:1", f"{TIPO}:2"] and vista["ocultos"] == 1
        assert client.delete(f"/api/explorador/salvos/{lista['id']}").status_code == 403
    finally:
        app.dependency_overrides.clear()
    nomes = {s["nome"] for s in client.get("/api/explorador/salvos").json()}
    assert {"Contratos vigentes", "Para revisar"} <= nomes
    assert client.delete(f"/api/explorador/salvos/{lista['id']}").status_code == 204


def test_export_csv(client, dados):
    r = client.post("/api/explorador/exportar", json={"tipo": TIPO, "filtros": [
        {"op": "entre", "campo": "properties.valor", "min": 19000}]})
    assert r.status_code == 200
    linhas = r.text.lstrip("﻿").strip().splitlines()
    assert linhas[0].startswith("id;nome;lat;lon;fonte") and len(linhas) == 3


def test_entities_without_entity_type_rows_are_ignored(db):
    assert db.query(Entity).filter(Entity.type_key == "nao_existe").count() == 0


def test_histogram_groups_long_tail(client, db):
    if db.get(EntityType, "xp_valor") is None:
        db.add(EntityType(key="xp_valor", label="Valor (teste)", properties_schema={
            "valor": {"type": "number", "label": "Valor"}}))
        db.commit()
        for i in range(60):
            upsert_entity(db, f"xp_valor:{i}", "xp_valor", f"V{i}", properties={"valor": 100 + i}, source="teste")
        upsert_entity(db, "xp_valor:grande", "xp_valor", "Grande", properties={"valor": 1_000_000}, source="teste")
        db.commit()
    out = consulta(client, tipo="xp_valor", graficos=[{"campo": "properties.valor"}])
    faixas = out["graficos"][0]["faixas"]
    assert faixas[-1]["aberta"] and faixas[-1]["n"] == 1 and faixas[-1]["fim"] == 1_000_000
    assert sum(f["n"] for f in faixas) == 61 and len(faixas) > 5
    alto = consulta(client, tipo="xp_valor", filtros=[{"op": "entre", "campo": "properties.valor",
                                                      "min": faixas[-1]["inicio"], "max": faixas[-1]["fim"]}])
    assert alto["total"] == 1
