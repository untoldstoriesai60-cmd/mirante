"""Mineração de processos: importação, descoberta, conformidade, métricas, seleção, marcações e demonstração."""

from datetime import UTC, datetime, timedelta

from app.analysis_models import ProcessEvent
from app.auth import User, current_user
from app.main import app
from app.models import Entity
from app.platform_models import MarkingGrant, PersonalDataAccess
from app.services import security
from app.services.store import upsert_entity

CSV = """processo;estado;data_hora;responsavel
P1;aberto;01/03/2026 09:00;ana
P1;analise;02/03/2026 09:00;ana
P1;concluido;05/03/2026 09:00;bia
P2;aberto;01/03/2026 10:00;ana
P2;analise;03/03/2026 10:00;ana
P2;analise;03/03/2026 11:00;ana
P2;concluido;06/03/2026 10:00;bia
P3;aberto;02/03/2026 10:00;ana
P3;retrabalho;03/03/2026 10:00;caio
P3;analise;04/03/2026 10:00;caio
P3;concluido;08/03/2026 10:00;bia
P4;aberto;2026-03-04T08:00:00-03:00;ana
P4;analise;2026-03-05T08:00:00-03:00;ana
linha;ruim;sem data;x
"""

DEF = {
    "key": "atendimento_teste", "nome": "Atendimento (teste)",
    "estados": [{"key": "aberto", "label": "Aberto", "inicial": True},
                {"key": "analise", "label": "Em análise", "sla_horas": 24},
                {"key": "concluido", "label": "Concluído", "final": True}],
    "transicoes": [{"de": "aberto", "para": "analise"}, {"de": "analise", "para": "concluido"}],
}


def _model(client):
    if client.get("/api/processos/atendimento_teste").status_code == 404:
        assert client.post("/api/processos", json=DEF).status_code == 201
        r = client.post("/api/processos/atendimento_teste/importar", json={"conteudo": CSV})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["importados"] == 13 and out["casos"] == 4
        assert out["ignorados"] == 1 and out["erros"][0]["linha"] == 14
        again = client.post("/api/processos/atendimento_teste/importar", json={"conteudo": CSV}).json()
        assert again["importados"] == 0  # repetidos são ignorados


def analise(client, **body):
    r = client.post("/api/processos/atendimento_teste/analise", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_definition_validation(client):
    bad = {**DEF, "key": "ruim_teste", "transicoes": [{"de": "aberto", "para": "inexistente"}]}
    assert client.post("/api/processos", json=bad).status_code == 422
    assert client.post("/api/processos", json={**DEF, "key": "Maiúscula"}).status_code == 422
    r = client.post("/api/processos/atendimento_teste_x/importar", json={"conteudo": "a;b\n1;2"})
    assert r.status_code == 404


def test_import_requires_columns(client):
    _model(client)
    r = client.post("/api/processos/atendimento_teste/importar", json={"conteudo": "foo;bar\n1;2\n"})
    assert r.status_code == 422 and "caso" in r.json()["detail"]


def test_definition_mode_metrics_and_conformance(client):
    _model(client)
    out = analise(client)
    resumo = out["resumo"]
    assert resumo["casos_no_registro"] == 4 and resumo["desvios"] == 1  # P3 passou por retrabalho
    assert resumo["casos"] == 3 and resumo["concluidos"] == 2 and resumo["abertos"] == 1
    nodes = {n["key"]: n for n in out["estados"]}
    assert set(nodes) == {"aberto", "analise", "concluido"}
    # Estados repetidos seguidos contam uma vez: P2 entrou em análise uma vez só.
    assert nodes["analise"]["visitas"] == 3 and nodes["analise"]["atuais"] == 1
    assert nodes["analise"]["duracao"]["mediana"] == 72.0  # 3 dias (P1) e 3 dias (P2)
    assert nodes["analise"]["sla_violados_hist"] == 2 and nodes["analise"]["sla_violados_agora"] == 1
    assert out["alertas_sla"][0]["caso"] == "P4"
    assert [n["coluna"] for n in sorted(out["estados"], key=lambda n: n["coluna"])] == [0, 1, 2]
    edges = {(e["de"], e["para"]): e for e in out["transicoes"]}
    assert edges[("aberto", "analise")]["n"] == 3 and edges[("analise", "concluido")]["status"] == "existente"
    com = analise(client, incluir_desvios=True)
    assert com["resumo"]["casos"] == 4
    assert {n["key"] for n in com["estados"]} == {"aberto", "analise", "concluido"}  # definição continua igual


def test_mining_mode_shows_mined_elements_and_filters(client):
    _model(client)
    out = analise(client, modo="mineracao")
    nodes = {n["key"]: n for n in out["estados"]}
    assert nodes["retrabalho"]["status"] == "minerado" and nodes["aberto"]["status"] == "existente"
    edges = {(e["de"], e["para"]): e["status"] for e in out["transicoes"]}
    assert edges[("aberto", "retrabalho")] == "minerado"
    # Com 70% das transições, as raras mineradas somem; as definidas ficam.
    filtrado = analise(client, modo="mineracao", percentual=70)
    pares = {(e["de"], e["para"]) for e in filtrado["transicoes"]}
    assert ("aberto", "retrabalho") not in pares and ("aberto", "analise") in pares
    assert filtrado["resumo"]["transicoes_mineradas_ocultas"] == 2
    caminhos = {tuple(c["estados"]): c for c in out["caminhos"]}
    assert caminhos[("aberto", "analise", "concluido")]["n"] == 2
    assert not caminhos[("aberto", "retrabalho", "analise", "concluido")]["conforme"]


def test_exclude_and_accept(client):
    _model(client)
    client.post("/api/processos/atendimento_teste/excluir", json={"elementos": ["s:retrabalho"]})
    out = analise(client, modo="mineracao")
    assert "retrabalho" not in {n["key"] for n in out["estados"]}
    assert out["resumo"]["desvios"] == 0  # sem o passo excluído, P3 segue a definição
    client.post("/api/processos/atendimento_teste/excluir", json={"elementos": ["s:retrabalho"], "excluir": False})
    r = client.post("/api/processos/atendimento_teste/aceitar", json={
        "estados": ["retrabalho"], "transicoes": [["aberto", "retrabalho"], ["retrabalho", "analise"]]})
    assert r.status_code == 200
    out = analise(client)
    assert out["resumo"]["desvios"] == 0 and out["resumo"]["casos"] == 4
    assert client.post("/api/processos/atendimento_teste/excluir", json={"elementos": ["xyz"]}).status_code == 422


def test_case_selection_and_timeline(client):
    _model(client)
    atual = client.post("/api/processos/atendimento_teste/casos", json={
        "incluir_desvios": True, "selecao": {"estado": "analise", "modo": "atual"}}).json()
    assert [c["caso"] for c in atual["casos"]] == ["P4"] and atual["casos"][0]["sla_violado"]
    hist = client.post("/api/processos/atendimento_teste/casos", json={
        "incluir_desvios": True, "selecao": {"estado": "analise"}}).json()
    assert hist["total"] == 4
    ultima = client.post("/api/processos/atendimento_teste/casos", json={
        "incluir_desvios": True, "selecao": {"transicao": ["analise", "concluido"], "modo": "ultima"}}).json()
    assert ultima["total"] == 3
    caminho = client.post("/api/processos/atendimento_teste/casos", json={
        "incluir_desvios": True, "selecao": {"caminho": ["aberto", "analise", "concluido"]}}).json()
    assert {c["caso"] for c in caminho["casos"]} == {"P1", "P2"}
    sla = client.post("/api/processos/atendimento_teste/casos", json={
        "incluir_desvios": True, "selecao": {"sla": True}}).json()
    assert [c["caso"] for c in sla["casos"]] == ["P4"]
    linha = client.get("/api/processos/atendimento_teste/casos/P2").json()
    assert [e["estado"] for e in linha["eventos"]] == ["aberto", "analise", "analise", "concluido"]
    assert linha["eventos"][0]["ator"] == "ana" and linha["eventos"][0]["origem"] == "importado"


def test_ontology_changes_are_recorded(client, db):
    r = client.post("/api/processos/demo/contratacoes")
    assert r.status_code == 200 and r.json()["processo"]["casos"] >= 250
    proc = db.query(Entity).filter(Entity.type_key == "processo_contratacao",
                                   Entity.properties["situacao"].as_string() == "edital_publicado").first()
    assert proc is not None
    antes = db.query(ProcessEvent).filter_by(case_id=proc.id).count()
    r = client.post("/api/acoes/avancar_contratacao/enviar",
                    json={"parameters": {"objeto": proc.id, "situacao": "impugnado"}, "justification": ""})
    assert r.status_code == 200, r.text
    eventos = db.query(ProcessEvent).filter_by(case_id=proc.id).order_by(ProcessEvent.id).all()
    assert len(eventos) == antes + 1
    assert eventos[-1].state == "impugnado" and eventos[-1].origin == "ontologia"
    assert eventos[-1].action == "avancar_contratacao"
    # Mudar outra propriedade não gera evento; mudar a situação por edição gera.
    client.patch(f"/api/entities/{proc.id}", json={"properties": {"objeto": "Objeto revisto"}})
    assert db.query(ProcessEvent).filter_by(case_id=proc.id).count() == antes + 1
    client.patch(f"/api/entities/{proc.id}", json={"properties": {"situacao": "edital_publicado"}})
    assert db.query(ProcessEvent).filter_by(case_id=proc.id).count() == antes + 2
    out = client.post("/api/processos/contratacoes_14133/analise", json={"modo": "mineracao"}).json()
    nodes = {n["key"]: n for n in out["estados"]}
    assert nodes["impugnado"]["status"] == "minerado"
    assert nodes["parecer_juridico"]["duracao"]["mediana"] > nodes["termo_referencia"]["duracao"]["mediana"]
    diligencia = next(e for e in out["transicoes"] if (e["de"], e["para"]) == ("parecer_juridico", "termo_referencia"))
    assert diligencia["n"] > 10
    # O gargalo da Secretaria de Obras aparece ao selecionar quem estourou o prazo do parecer.
    casos = client.post("/api/processos/contratacoes_14133/casos", json={
        "modo": "mineracao", "selecao": {"estado": "parecer_juridico"}}).json()
    assert casos["objetos"] == casos["total"] > 0
    assert client.post("/api/processos/demo/contratacoes").json()["criado"] is False


def test_cases_follow_entity_markings(client, db):
    if client.get("/api/processos/sigilo_teste").status_code == 404:
        client.post("/api/processos", json={"key": "sigilo_teste", "nome": "Sigilo (teste)", "estados": [
            {"key": "a", "inicial": True}, {"key": "b", "final": True}], "transicoes": [{"de": "a", "para": "b"}]})
        upsert_entity(db, "xp_caso:secreto", "orgao", "Caso secreto", markings=["SECRETO"], source="teste")
        upsert_entity(db, "xp_caso:pessoal", "orgao", "Caso pessoal", markings=["DADOS_PESSOAIS"], source="teste")
        upsert_entity(db, "xp_caso:livre", "orgao", "Caso livre", source="teste")
        db.add(MarkingGrant(username="rui", marking="DADOS_PESSOAIS", granted_by="admin", justification="teste"))
        db.commit()
        t0 = datetime(2026, 3, 1, tzinfo=UTC)
        eventos = [{"caso": c, "estado": s, "quando": (t0 + timedelta(hours=h)).isoformat()}
                   for c in ("xp_caso:secreto", "xp_caso:pessoal", "xp_caso:livre", "externo-1")
                   for s, h in (("a", 0), ("b", 5))]
        assert client.post("/api/processos/sigilo_teste/eventos", json={"eventos": eventos}).json()["importados"] == 8
    rui = User("rui", ["analyst"])
    app.dependency_overrides[current_user] = lambda: rui
    try:
        out = client.post("/api/processos/sigilo_teste/analise", json={}).json()
        assert out["resumo"]["casos"] == 2  # livre e externo
        assert out["resumo"]["ocultos_por_marcacao"] == 1 and out["resumo"]["protegidos"] == 1
        assert client.get("/api/processos/sigilo_teste/casos/xp_caso:secreto").status_code == 404
        assert client.get("/api/processos/sigilo_teste/casos/xp_caso:pessoal").status_code == 428
        security.open_checkpoint(db, rui, "DADOS_PESSOAIS", "investigacao", "lgpd_4_iii",
                                 "Auditoria do fluxo de atendimento, processo 7/2026", 1)
        out = client.post("/api/processos/sigilo_teste/analise", json={}).json()
        assert out["resumo"]["casos"] == 3
        assert db.query(PersonalDataAccess).filter_by(username="rui", action="processo").count() >= 1
    finally:
        app.dependency_overrides.clear()


def test_reset_demo(client, db):
    client.post("/api/processos/demo/contratacoes")
    out = client.delete("/api/processos/demo/contratacoes").json()
    assert out["removidos"] > 250
    assert client.get("/api/processos/contratacoes_14133").status_code == 404
    assert db.query(Entity).filter(Entity.source == "simulado:processos").count() == 0
