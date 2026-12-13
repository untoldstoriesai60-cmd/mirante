"""Marcações e checkpoints, identidade e resolução, investigação, ações, lake, vínculos e fontes."""

import base64
import json
import sqlite3
from datetime import date

import pytest
from fastapi import HTTPException

from app.auth import User
from app.config import get_settings
from app.models import Entity, Relation
from app.platform_models import MarkingGrant, PersonalDataAccess
from app.services import identity, lake, security, sources
from app.services.store import upsert_entity, upsert_relation

ANA = User(username="ana", roles=["analyst"])


def _pessoa(db, eid="pessoa:teste1", name="Maria da Silva"):
    if db.get(Entity, eid) is None:
        upsert_entity(db, eid, "pessoa", name, properties={"cpf_mascarado": "***456789**"},
                      markings=["DADOS_PESSOAIS"], source="teste")
        db.commit()
    return db.get(Entity, eid)


# --------------------------------------------------------------------------- identidade
def test_document_validation_and_masking():
    assert identity.valid_cnpj("11.222.333/0001-81")
    assert not identity.valid_cnpj("11.222.333/0001-80")
    assert not identity.valid_cnpj("00000000000000")
    assert identity.valid_cpf("529.982.247-25")
    assert not identity.valid_cpf("111.111.111-11")
    assert identity.mask_cpf("529.982.247-25") == "***982247**"
    assert identity.normalize_name("Construtora Ávila LTDA - ME") == "CONSTRUTORA AVILA"
    with pytest.raises(ValueError):
        identity.normalize("cnpj", "11.222.333/0001-80")


def test_identifier_conflict_proposes_merge_and_decision_is_reversible(client, db):
    upsert_entity(db, "empresa:a", "empresa", "Construtora Horizonte LTDA", source="teste")
    upsert_entity(db, "empresa:b", "empresa", "CONSTRUTORA HORIZONTE", source="teste")
    db.commit()
    identity.attach(db, "empresa:a", "cnpj", "11.222.333/0001-81", "teste")
    db.commit()
    r = client.post("/api/entidades/empresa:b/identificadores", json={"scheme": "cnpj", "value": "11222333000181"})
    assert r.status_code == 201 and r.json()["conflict"] is True
    cands = client.get("/api/resolucao/candidatos").json()
    cand = next(c for c in cands if {c["left"]["id"], c["right"]["id"]} == {"empresa:a", "empresa:b"})
    assert cand["score"] == 1.0
    no_note = client.post(f"/api/resolucao/{cand['id']}/decidir", json={"accept": True, "note": "", "version": cand["version"]})
    assert no_note.status_code == 422
    ok = client.post(f"/api/resolucao/{cand['id']}/decidir",
                     json={"accept": True, "note": "Mesmo CNPJ na Receita", "version": cand["version"],
                           "canonical": "empresa:a"})
    assert ok.status_code == 200, ok.text
    assert identity.canonical_of(db, "empresa:b") == "empresa:a"
    assert client.get("/api/identidade/buscar", params={"esquema": "cnpj", "valor": "11222333000181"}).json()[
        "canonical"] == "empresa:a"
    stale = client.post(f"/api/resolucao/{cand['id']}/desfazer", json={"note": "erro", "version": cand["version"]})
    assert stale.status_code == 409
    undone = client.post(f"/api/resolucao/{cand['id']}/desfazer",
                         json={"note": "Erro de cadastro", "version": ok.json()["version"]})
    assert undone.status_code == 200 and undone.json()["status"] == "undone"
    db.expire_all()
    assert identity.canonical_of(db, "empresa:b") == "empresa:b"


def test_scan_finds_similar_names(client, db):
    upsert_entity(db, "empresa:scan1", "empresa", "Alfa Engenharia e Comercio Ltda", properties={"uf": "PA"},
                  source="teste")
    upsert_entity(db, "empresa:scan2", "empresa", "ALFA ENGENHARIA E COMÉRCIO", properties={"uf": "PA"},
                  source="teste")
    db.commit()
    out = client.post("/api/resolucao/varrer", json={"type": "empresa", "threshold": 0.9}).json()
    assert out["novos_candidatos"] >= 1


# --------------------------------------------------------------------------- marcações e checkpoints
def test_personal_data_requires_checkpoint_and_is_logged(client, db):
    p = _pessoa(db)
    listed = client.get("/api/entities", params={"type": "pessoa"}).json()["items"]
    item = next(i for i in listed if i["id"] == p.id)
    assert item["name"] == security.REDACTED and item["redacted"]
    r = client.get(f"/api/entities/{p.id}")
    assert r.status_code == 428 and r.json()["detail"]["checkpoint"] == "DADOS_PESSOAIS"
    bad = client.post("/api/governanca/checkpoints", json={
        "marking": "DADOS_PESSOAIS", "purpose": "controle_externo", "legal_basis": "lgpd_4_iii",
        "justification": "Auditoria do contrato 12/2026 da prefeitura"})
    assert bad.status_code == 422  # art. 4º, III, só para segurança pública, defesa e investigação
    ok = client.post("/api/governanca/checkpoints", json={
        "marking": "DADOS_PESSOAIS", "purpose": "controle_externo", "legal_basis": "lgpd_7_iii",
        "justification": "Auditoria do contrato 12/2026 da prefeitura", "hours": 2})
    assert ok.status_code == 201, ok.text
    det = client.get(f"/api/entities/{p.id}").json()
    assert det["name"] == "Maria da Silva" and det["properties"]["cpf_mascarado"] == "***456789**"
    log = client.get("/api/governanca/acessos", params={"entity_id": p.id}).json()
    assert any(a["action"] == "ler" and a["purpose"] for a in log)
    report = client.get(f"/api/governanca/titular/{p.id}").json()
    assert report["acessos"] and report["acessos"][0]["base_legal"].startswith("LGPD, art. 7º, III")
    client.post(f"/api/governanca/checkpoints/{ok.json()['id']}/encerrar")
    assert client.get(f"/api/entities/{p.id}").status_code == 428


def test_marked_entities_are_hidden_without_grant(db, client):
    p = _pessoa(db, "pessoa:teste2", "João Souza")
    upsert_entity(db, "orgao_publico:sigiloso", "orgao_publico", "Unidade reservada", markings=["SECRETO"],
                  source="teste")
    db.commit()
    clr = security.clearance(db, ANA)
    assert not clr.can_see(["DADOS_PESSOAIS"], security.catalog(db))
    with pytest.raises(HTTPException) as exc:
        security.guard_entity(db, ANA, p)
    assert exc.value.status_code == 404
    db.add(MarkingGrant(username="ana", marking="DADOS_PESSOAIS", granted_by="teste", justification="auditoria"))
    db.add(MarkingGrant(username="ana", marking="RESERVADO", granted_by="teste", justification="auditoria"))
    db.commit()
    with pytest.raises(HTTPException) as exc:
        security.guard_entity(db, ANA, p)
    assert exc.value.status_code == 428
    assert not security.clearance(db, ANA).can_see(["SECRETO"], security.catalog(db))
    ids = security.visible_ids(db, security.clearance(db, ANA), [p.id, "orgao_publico:sigiloso", "uf:SP"])
    assert ids == {p.id, "uf:SP"}
    security.open_checkpoint(db, ANA, "DADOS_PESSOAIS", "investigacao", "lgpd_4_iii",
                             "Apuração de fraude no processo SEI 0001/2026", 1)
    security.guard_entity(db, ANA, p)
    assert db.query(PersonalDataAccess).filter_by(username="ana", entity_id=p.id).count() == 1


def test_markings_removal_needs_admin_and_retention(client, db):
    p = _pessoa(db, "pessoa:retencao", "Pessoa Antiga")
    r = client.put(f"/api/governanca/entidades/{p.id}/marcacoes",
                   json={"markings": ["DADOS_PESSOAIS", "INVESTIGACAO"], "justification": "Abertura de apuração"})
    assert r.status_code == 200 and r.json()["markings"] == ["DADOS_PESSOAIS", "INVESTIGACAO"]
    pol = client.post("/api/governanca/retencao", json={"name": "Pessoas antigas", "target": "entidade",
                                                         "type_key": "pessoa", "days": 1, "action": "anonimizar"})
    assert pol.status_code == 201
    from datetime import UTC, datetime, timedelta

    from app.platform_models import RetentionPolicy

    out = security.apply_retention(db, db.get(RetentionPolicy, pol.json()["id"]),
                                   now=datetime.now(UTC) + timedelta(days=3))
    assert out["entidades"] >= 1
    db.expire_all()
    assert db.get(Entity, p.id).name.startswith("Titular ")


# --------------------------------------------------------------------------- investigação
def test_search_around_dossier_and_red_flags(client, db):
    upsert_entity(db, "orgao_publico:pref", "orgao_publico", "Prefeitura Teste", source="teste")
    upsert_entity(db, "empresa:forn", "empresa", "Fornecedora Nova",
                  properties={"data_abertura": "2026-01-10", "capital_social": 1000.0, "situacao": "ATIVA"},
                  source="teste")
    upsert_entity(db, "contrato:c1", "contrato", "Contrato 1/2026",
                  properties={"valor_global": 500000.0, "data_assinatura": "2026-03-01"}, source="teste")
    upsert_entity(db, "sancao:s1", "sancao", "CEIS 123", properties={"categoria": "Impedimento"}, source="teste")
    upsert_relation(db, "orgao_publico:pref", "contrato:c1", "contratou", source="teste")
    upsert_relation(db, "contrato:c1", "empresa:forn", "fornecido_por", source="teste")
    upsert_relation(db, "empresa:forn", "sancao:s1", "sancionado_em", source="teste",
                    valid_from=date(2026, 2, 1), valid_to=date(2027, 2, 1))
    db.commit()
    around = client.post("/api/search-around", json={"ids": ["empresa:forn"]}).json()
    assert {g["kind"] for g in around["groups"]} >= {"fornecido_por", "sancionado_em"}
    before = client.post("/api/search-around", json={"ids": ["empresa:forn"], "at": "2025-12-01"}).json()
    assert "sancionado_em" not in {g["kind"] for g in before["groups"]}
    path = client.get("/api/investigacao/caminho", params={"a": "orgao_publico:pref", "b": "sancao:s1"}).json()
    assert [n["id"] for n in path["path"]] == ["orgao_publico:pref", "contrato:c1", "empresa:forn", "sancao:s1"]
    d = client.get("/api/dossie/empresa:forn").json()
    kinds = {f["tipo"] for f in d["flags"]}
    assert {"contrato_durante_sancao", "empresa_recente", "capital_baixo"} <= kinds
    assert d["contracts"]["total"] == 500000.0


# --------------------------------------------------------------------------- ações
def test_actions_criteria_rules_and_log(client, db):
    upsert_entity(db, "empresa:acao", "empresa", "Empresa da Ação", source="teste")
    db.commit()
    actions = {a["key"] for a in client.get("/api/acoes").json()}
    assert {"abrir_apuracao", "corrigir_fornecedor", "registrar_unidade"} <= actions
    no_just = client.post("/api/acoes/abrir_apuracao/enviar",
                          json={"parameters": {"objeto": "empresa:acao", "referencia": "SEI 0042/2026"}})
    assert no_just.status_code == 422
    ok = client.post("/api/acoes/abrir_apuracao/enviar",
                     json={"parameters": {"objeto": "empresa:acao", "referencia": "SEI 0042/2026"},
                           "justification": "Indício apontado pela auditoria"})
    assert ok.status_code == 200, ok.text
    db.expire_all()
    assert "INVESTIGACAO" in db.get(Entity, "empresa:acao").markings
    bad_lat = client.post("/api/acoes/registrar_unidade/enviar",
                          json={"parameters": {"nome": "Base X", "organizacao": "Defesa Civil", "lat": 40, "lon": -50}})
    assert bad_lat.status_code == 422 and "criteria" in bad_lat.json()["detail"]
    custom = client.post("/api/acoes", json={
        "key": "ligar_contrato", "label": "Ligar contrato", "parameters": [
            {"key": "contrato", "type": "object", "object_type": "contrato", "required": True},
            {"key": "empresa", "type": "object", "object_type": "empresa", "required": True}],
        "rules": [{"op": "create_link", "source": "{contrato}", "target": "{empresa}", "kind": "fornecido_por"}]})
    assert custom.status_code == 201, custom.text
    upsert_entity(db, "contrato:acao", "contrato", "Contrato da ação", source="teste")
    db.commit()
    blocked = client.post("/api/acoes/ligar_contrato/enviar",
                          json={"parameters": {"contrato": "contrato:acao", "empresa": "empresa:acao"}})
    assert blocked.status_code == 428  # a empresa agora está sob apuração
    client.post("/api/governanca/checkpoints", json={
        "marking": "INVESTIGACAO", "purpose": "investigacao", "legal_basis": "lgpd_4_iii",
        "justification": "Apuração SEI 0042/2026 sobre sobrepreço", "hours": 1})
    r = client.post("/api/acoes/ligar_contrato/enviar",
                    json={"parameters": {"contrato": "contrato:acao", "empresa": "empresa:acao"}})
    assert r.status_code == 200
    assert db.query(Relation).filter_by(source_id="contrato:acao", target_id="empresa:acao").count() == 1
    log = client.get("/api/acoes/registro", params={"entidade": "empresa:acao"}).json()
    assert {item["action"] for item in log} >= {"abrir_apuracao", "ligar_contrato"}


# --------------------------------------------------------------------------- lake, transforms e linhagem
def _b64(text: str) -> str:
    return base64.b64encode(text.encode("latin-1")).decode()


def test_lake_upload_checks_transform_incremental_and_lineage(client, db):
    r = client.post("/api/lake/datasets", json={
        "name": "contratos_brutos", "primary_key": "id",
        "checks": [{"kind": "not_null", "column": "id"}, {"kind": "min_rows", "value": 1}]})
    assert r.status_code == 201, r.text
    csv = "id;fornecedor;valor\n1;Alfa;100\n2;Beta;250\n"
    up = client.post("/api/lake/datasets/contratos_brutos/enviar",
                     json={"filename": "c.csv", "content_base64": _b64(csv), "delimiter": ";", "encoding": "latin-1"})
    assert up.status_code == 201 and up.json()["rows"] == 2
    bad = client.post("/api/lake/datasets/contratos_brutos/enviar",
                      json={"filename": "c.csv", "content_base64": _b64("id;fornecedor;valor\n;Gama;1\n"),
                            "delimiter": ";"})
    assert bad.status_code == 422 and "Verificação" in bad.json()["detail"]
    t = client.post("/api/lake/transforms", json={
        "name": "por_fornecedor", "inputs": ["contratos_brutos"], "output": "contratos_por_fornecedor",
        "mode": "incremental",
        "sql": "SELECT fornecedor, CAST(valor AS DOUBLE) AS valor_total FROM contratos_brutos"})
    assert t.status_code == 201, t.text
    first = client.post("/api/lake/transforms/por_fornecedor/executar").json()
    assert first["kind"] == "SNAPSHOT" and first["rows"] == 2
    client.post("/api/lake/datasets/contratos_brutos/enviar",
                json={"filename": "c.csv", "content_base64": _b64("id;fornecedor;valor\n3;Ômega;10\n"),
                      "delimiter": ";", "encoding": "latin-1"})
    second = client.post("/api/lake/transforms/por_fornecedor/executar").json()
    assert second["kind"] == "APPEND" and second["rows"] == 1
    rows = client.post("/api/lake/consulta", json={
        "sql": "SELECT fornecedor FROM contratos_por_fornecedor ORDER BY valor_total"}).json()["rows"]
    assert [r[0] for r in rows] == ["Ômega", "Alfa", "Beta"]
    col = client.get("/api/lake/linhagem/coluna",
                     params={"dataset": "contratos_por_fornecedor", "column": "valor_total"}).json()
    assert col["upstream"] == [{"dataset": "contratos_brutos", "column": "valor", "transform": "por_fornecedor"}]
    graph = client.get("/api/lake/linhagem").json()
    assert {"source": "tf:por_fornecedor", "target": "ds:contratos_por_fornecedor"} in graph["edges"]
    # Versão anterior continua consultável (viagem no tempo por transação).
    old = client.get("/api/lake/datasets/contratos_por_fornecedor/previa", params={"at": first["id"]}).json()
    assert len(old["rows"]) == 2
    # Upsert pela chave primária.
    client.post("/api/lake/datasets/contratos_brutos/enviar",
                json={"filename": "c.json", "content_base64": base64.b64encode(
                    json.dumps([{"id": "1", "fornecedor": "Alfa", "valor": "999"}]).encode()).decode()})
    cur = client.post("/api/lake/consulta", json={"sql": "SELECT valor FROM contratos_brutos WHERE id = '1'"}).json()
    assert cur["rows"] == [["999"]]
    # Apagamento físico (LGPD) exige administrador e justificativa.
    er = client.post("/api/lake/datasets/contratos_brutos/apagar",
                     json={"where": "fornecedor = 'Beta'", "reason": "Pedido de eliminação do titular nº 42"})
    assert er.status_code == 200, er.text
    left = client.post("/api/lake/consulta", json={"sql": "SELECT count(*) FROM contratos_brutos"}).json()
    assert left["rows"] == [[2]]
    # As versões antigas foram removidas fisicamente: nem a viagem no tempo devolve a linha apagada.
    old_view = lake.preview(db, None, "contratos_brutos", at=up.json()["id"])
    assert not any("Beta" in r for r in old_view["rows"])


def test_lake_sql_sandbox_blocks_files_and_writes(client):
    for sql in ["SELECT * FROM read_csv('/etc/passwd')", "COPY contratos_brutos TO '/tmp/x.csv'",
                "SELECT 1; DROP TABLE x", "INSTALL httpfs"]:
        r = client.post("/api/lake/consulta", json={"sql": sql})
        assert r.status_code == 422, sql


def test_markings_restrict_lake_reads(client, db):
    lake.ensure(db, "folha_sigilosa", markings=["SIGILO_FISCAL"], created_by="teste")
    db.commit()
    lake.write(db, "folha_sigilosa", rows=[{"cpf": "1"}])
    assert "folha_sigilosa" not in lake.readable(db, ANA)
    with pytest.raises(lake.LakeError):
        lake.query(db, ANA, "SELECT * FROM folha_sigilosa")


# --------------------------------------------------------------------------- vínculos de dados
def test_object_and_link_bindings_materialize(client, db):
    lake.ensure(db, "empresas_cadastro", primary_key="cnpj", created_by="teste")
    lake.ensure(db, "socios_cadastro", created_by="teste")
    db.commit()
    lake.write(db, "empresas_cadastro", rows=[
        {"cnpj": "11222333000181", "razao": "Delta Obras LTDA", "uf": "SP", "abertura": "2020-05-01"},
        {"cnpj": "11444777000161", "razao": "Épsilon Serviços", "uf": "RJ", "abertura": "2026-01-02"}])
    lake.write(db, "socios_cadastro", rows=[
        {"cnpj_a": "11222333000181", "cnpj_b": "11444777000161", "desde": "2024-01-01"}])
    ob = client.post("/api/ontologia/vinculos-dados/objetos", json={
        "type_key": "empresa", "dataset": "empresas_cadastro", "id_prefix": "empresa", "pk_column": "cnpj",
        "title_column": "razao", "property_map": {"uf": "uf", "data_abertura": "abertura"},
        "identifier_map": {"cnpj": "cnpj"}})
    assert ob.status_code == 201, ob.text
    m = client.post(f"/api/ontologia/vinculos-dados/objetos/{ob.json()['id']}/materializar").json()
    assert m["objetos"] == 2
    assert identity.lookup(db, "cnpj", "11.444.777/0001-61") == "empresa:11444777000161"
    again = client.post(f"/api/ontologia/vinculos-dados/objetos/{ob.json()['id']}/materializar").json()
    assert again["objetos"] == 0  # incremental: nada novo
    lb = client.post("/api/ontologia/vinculos-dados/vinculos", json={
        "kind": "socio_de", "dataset": "socios_cadastro", "source_prefix": "empresa", "source_column": "cnpj_a",
        "target_prefix": "empresa", "target_column": "cnpj_b", "valid_from_column": "desde"})
    assert lb.status_code == 201, lb.text
    lm = client.post(f"/api/ontologia/vinculos-dados/vinculos/{lb.json()['id']}/materializar").json()
    assert lm["vinculos"] == 1
    rel = db.query(Relation).filter_by(source_id="empresa:11222333000181", kind="socio_de").one()
    assert rel.valid_from == date(2024, 1, 1)
    graph = client.get("/api/lake/linhagem").json()
    assert any(n["kind"] == "objeto" for n in graph["nodes"])


# --------------------------------------------------------------------------- fontes do cliente
def test_sources_sql_folder_and_push(client, db, tmp_path, monkeypatch):
    erp = tmp_path / "erp.db"
    con = sqlite3.connect(erp)
    con.execute("CREATE TABLE pedidos (id INTEGER, cliente TEXT, atualizado TEXT)")
    con.executemany("INSERT INTO pedidos VALUES (?, ?, ?)", [(1, "A", "2026-01-01"), (2, "B", "2026-01-02")])
    con.commit()
    monkeypatch.setitem(get_settings().source_secrets, "erp", {"url": f"sqlite:///{erp}"})
    bad = client.post("/api/fontes", json={"name": "erp_ruim", "kind": "sql", "dataset": "erp_ruim",
                                           "config": {"conexao": "erp", "consulta": "DELETE FROM pedidos"}})
    assert bad.status_code == 422
    r = client.post("/api/fontes", json={
        "name": "erp_pedidos", "kind": "sql", "dataset": "erp_pedidos",
        "config": {"conexao": "erp", "cursor_coluna": "atualizado",
                   "consulta": "SELECT * FROM pedidos WHERE :cursor IS NULL OR atualizado > :cursor"}})
    assert r.status_code == 201, r.text
    s1 = client.post("/api/fontes/erp_pedidos/sincronizar").json()
    assert s1["transacoes"][0]["rows"] == 2 and s1["fonte"]["cursor"]["valor"] == "2026-01-02"
    con.execute("INSERT INTO pedidos VALUES (3, 'C', '2026-01-03')")
    con.commit()
    con.close()
    s2 = client.post("/api/fontes/erp_pedidos/sincronizar").json()
    assert s2["transacoes"][0]["rows"] == 1

    f = client.post("/api/fontes", json={"name": "pasta_sei", "kind": "pasta", "dataset": "pasta_sei",
                                         "config": {"subpasta": "sei", "csv": {"delim": ";"}}})
    assert f.status_code == 201
    sources.write_sample_folder("sei", "a.csv", "processo;assunto\n1;Compra\n")
    sources.write_sample_folder("sei", "b.ndjson", '{"processo": "2", "assunto": "Obra"}\n')
    sf = client.post("/api/fontes/pasta_sei/sincronizar").json()
    assert len(sf["transacoes"]) == 2
    assert client.post("/api/fontes/pasta_sei/sincronizar").json()["transacoes"] == []

    p = client.post("/api/fontes", json={"name": "sensores", "kind": "envio", "dataset": "sensores"})
    token = p.json()["token"]
    denied = client.post("/api/fontes/sensores/envio", json=[{"value": {"a": 1}}],
                         headers={"X-Mirante-Fonte-Token": "errado"})
    assert denied.status_code == 401
    ok = client.post("/api/fontes/sensores/envio", json=[{"value": {"nivel": 3.2}}, {"value": {"nivel": 3.4}}],
                     headers={"X-Mirante-Fonte-Token": token})
    assert ok.status_code == 201 and ok.json()["linhas"] == 2
    listed = client.get("/api/fontes").json()
    assert "token" not in json.dumps(listed["fontes"])
    assert {"name": "erp", "kind": "sql", "driver": "sqlite"} in listed["conexoes"]


def test_rest_source_paginates(db, monkeypatch):
    import httpx
    import respx

    monkeypatch.setitem(get_settings().source_secrets, "sistema", {"url": "https://erp.test/api", "token": "abc"})
    src, _ = sources.create(db, "rest_itens", "rest", "rest_itens",
                            {"conexao": "sistema", "caminho": "/itens", "registros": "data",
                             "paginacao": {"tipo": "pagina", "parametro": "p"}})
    with respx.mock(assert_all_called=True) as mock:
        route = mock.get("https://erp.test/api/itens").mock(side_effect=lambda req: httpx.Response(
            200, json={"data": [{"id": 1}, {"id": 2}] if req.url.params["p"] == "1" else []}))
        txs = sources.sync(db, src)
    assert txs[0].rows == 2
    assert route.calls[0].request.headers["Authorization"] == "Bearer abc"
