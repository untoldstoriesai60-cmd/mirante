"""Vertical de compras: PNCP como objetos, cadastro CNPJ, sanções, TSE e arquivos da Receita."""

import base64

import httpx
import respx
from sqlalchemy import select

from app.config import get_settings
from app.connectors import investigacao, pncp
from app.models import Entity, IngestionRun, Relation
from app.platform_models import Identifier
from app.services import identity, ingest

DAY = "2026-03-10"
ORG = "46395000000139"   # CNPJ válido de teste para o órgão
FORN = "27183842000182"  # CNPJ válido de teste para o fornecedor
SOCIA = "60395028000105"


def collect(db, key, **params):
    run = ingest.start_run(db, key, params, "teste")
    assert ingest.execute_run(run.id)
    db.expire_all()
    return db.get(IngestionRun, run.id)


def contrato(control, ni, tipo="PJ", nome="Fornecedora Alfa LTDA", valor=120000.0, assinatura="2026-03-05"):
    return {"numeroControlePNCP": control, "dataPublicacaoPncp": DAY + "T10:00:00", "receita": False,
            "valorGlobal": valor, "valorInicial": valor, "dataAssinatura": assinatura,
            "dataVigenciaInicio": assinatura, "dataVigenciaFim": "2027-03-05", "numeroContratoEmpenho": "12/2026",
            "objetoContrato": "Manutenção predial. Contato: fulano@prefeitura.gov.br",
            "tipoContrato": {"id": 1, "nome": "Contrato"}, "categoriaProcesso": {"id": 4, "nome": "Serviços"},
            "orgaoEntidade": {"cnpj": ORG, "razaoSocial": "MUNICIPIO DE TESTE", "esferaId": "M", "poderId": "E"},
            "unidadeOrgao": {"ufSigla": "PA", "municipioNome": "Belém", "codigoIbge": "1501402",
                             "codigoUnidade": "925001", "nomeUnidade": "SECRETARIA DE OBRAS"},
            "tipoPessoa": tipo, "niFornecedor": ni, "nomeRazaoSocialFornecedor": nome}


def page(rows):
    return httpx.Response(200, json={"numeroPagina": 1, "totalPaginas": 1, "totalRegistros": len(rows), "data": rows})


@respx.mock
def test_pncp_objects_cnpj_sanctions_and_dossier(client, db, monkeypatch):
    monkeypatch.setattr(pncp.time, "sleep", lambda _: None)
    monkeypatch.setattr(investigacao.time, "sleep", lambda _: None)
    monkeypatch.setattr(pncp, "yesterday", lambda: __import__("datetime").date(2026, 3, 11))
    respx.get(pncp.URL).mock(return_value=page([
        contrato(f"{ORG}-2-000012/2026", FORN),
        contrato(f"{ORG}-2-000013/2026", "52998224725", "PF", "José Pereira", 8000.0),
        {**contrato(f"{ORG}-2-000014/2026", FORN), "receita": True},
    ]))
    run = collect(db, "pncp_objetos", data=DAY)
    assert run.status == "success", run.message
    assert run.stats["contratos"] == 2 and run.stats["fornecedores_pf"] == 1 and run.stats["receitas_excluidas"] == 1
    c = db.get(Entity, f"contrato:{ORG}-2-000012/2026")
    assert "@" not in c.properties["objeto"] and c.properties["valor_global"] == 120000.0
    assert c.properties["url"] == f"https://pncp.gov.br/app/contratos/{ORG}/2026/12"
    assert identity.lookup(db, "cnpj", FORN) == f"empresa:{FORN}"
    assert db.get(Entity, f"orgao_publico:{ORG}").properties["esfera"] == "Municipal"
    pf = db.scalar(select(Relation).where(Relation.source_id == f"contrato:{ORG}-2-000013/2026",
                                          Relation.kind == "fornecido_por"))
    person = db.get(Entity, pf.target_id)
    assert person.type_key == "pessoa" and person.markings == ["DADOS_PESSOAIS"]
    assert person.properties["cpf_mascarado"] == "***982247**" and "52998224725" not in str(person.properties)

    respx.get(investigacao.BRASILAPI.format(cnpj=FORN)).mock(return_value=httpx.Response(200, json={
        "cnpj": FORN, "razao_social": "FORNECEDORA ALFA LTDA", "descricao_situacao_cadastral": "ATIVA",
        "data_inicio_atividade": "2026-01-02", "capital_social": 5000, "cnae_fiscal": 4120400,
        "cnae_fiscal_descricao": "Construção de edifícios", "uf": "PA", "codigo_municipio_ibge": 1501402,
        "email": "contato@alfa.com.br", "ddd_telefone_1": "9133334444",
        "qsa": [{"identificador_de_socio": 2, "nome_socio": "MARIA SOUZA", "cnpj_cpf_do_socio": "***123456**",
                 "qualificacao_socio": "Sócio-Administrador", "data_entrada_sociedade": "2026-01-02",
                 "faixa_etaria": "Entre 31 a 40 anos"},
                {"identificador_de_socio": 1, "nome_socio": "HOLDING BETA SA", "cnpj_cpf_do_socio": SOCIA,
                 "qualificacao_socio": "Sócio", "data_entrada_sociedade": "2026-01-02"}]}))
    cad = collect(db, "cnpj_cadastro", cnpjs=FORN)
    assert cad.status == "success", cad.message
    assert cad.stats["socios"] == 2
    emp = db.get(Entity, f"empresa:{FORN}")
    assert emp.properties["data_abertura"] == "2026-01-02" and "email" not in str(emp.properties)
    assert db.get(Entity, f"empresa:{SOCIA}").type_key == "empresa"

    # CEIS pelo arquivo de download carregado no lake (CSV com ';' em latin-1).
    csv = ('"CADASTRO";"CÓDIGO DA SANÇÃO";"TIPO DE PESSOA";"CPF OU CNPJ DO SANCIONADO";"NOME DO SANCIONADO";'
           '"CATEGORIA DA SANÇÃO";"DATA INÍCIO SANÇÃO";"DATA FINAL SANÇÃO";"ÓRGÃO SANCIONADOR";'
           '"UF ÓRGÃO SANCIONADOR";"FUNDAMENTAÇÃO LEGAL"\n'
           '"CEIS";"9001";"J";"27.183.842/0001-82";"FORNECEDORA ALFA LTDA";"Impedimento/proibição de contratar";'
           '"01/02/2026";"01/02/2028";"ESTADO DO PARÁ";"PA";"Lei 14.133/2021, art. 156"\n')
    client.post("/api/lake/datasets", json={"name": "ceis_download"})
    up = client.post("/api/lake/datasets/ceis_download/enviar", json={
        "filename": "ceis.csv", "content_base64": base64.b64encode(csv.encode("latin-1")).decode(),
        "delimiter": ";", "encoding": "latin-1"})
    assert up.status_code == 201, up.text
    s = collect(db, "sancoes", cadastro="ceis", dataset="ceis_download")
    assert s.status == "success", s.message
    assert s.stats["vinculadas"] == 1
    rel = db.scalar(select(Relation).where(Relation.source_id == f"empresa:{FORN}", Relation.kind == "sancionado_em"))
    assert str(rel.valid_from) == "2026-02-01"

    d = client.get(f"/api/dossie/empresa:{FORN}").json()
    flags = {f["tipo"] for f in d["flags"]}
    assert {"contrato_durante_sancao", "empresa_recente", "capital_baixo"} <= flags
    # A sócia pessoa física aparece protegida no dossiê sem checkpoint.
    socios = d["relations"]["socio_de"]
    assert any(r["other"].get("redacted") for r in socios)


@respx.mock
def test_sanctions_api_and_tse(client, db, monkeypatch):
    monkeypatch.setattr(investigacao.time, "sleep", lambda _: None)
    monkeypatch.setattr(get_settings(), "transparencia_api_key", __import__("pydantic").SecretStr("chave"))
    route = respx.get(investigacao.TRANSPARENCIA.format(cadastro="cnep"))
    route.side_effect = [httpx.Response(200, json=[{
        "id": 77, "dataInicioSancao": "10/01/2025", "dataFimSancao": "", "tipoSancao": {"descricaoResumida": "Multa"},
        "orgaoSancionador": {"nome": "CGU", "siglaUf": "DF"}, "pessoa": {"cnpjFormatado": "60.395.028/0001-05",
                                                                          "nome": "HOLDING BETA SA", "tipo": "J"},
        "sancionado": {"nome": "HOLDING BETA SA", "codigoFormatado": "60.395.028/0001-05"},
        "fundamentacao": [{"codigo": "1", "descricao": "Lei 12.846/2013, art. 6º"}]}]), httpx.Response(200, json=[])]
    r = collect(db, "sancoes", cadastro="cnep", paginas=3)
    assert r.status == "success", r.message
    assert route.calls[0].request.headers["chave-api-dados"] == "chave"
    s = db.get(Entity, "sancao:cnep:77")
    assert s.properties["categoria"] == "Multa" and s.properties["inicio"] == "2025-01-10"
    assert "Lei 12.846" in s.properties["fundamentacao"]

    csv = ("ANO_ELEICAO;SQ_CANDIDATO;NM_CANDIDATO;NM_URNA_CANDIDATO;NR_CPF_CANDIDATO;DS_CARGO;SG_UF;NM_UE;"
           "SG_PARTIDO;NR_CANDIDATO;DS_SIT_TOT_TURNO\n"
           "2024;250001;MARIA SOUZA;MARIA;11312345600;VEREADOR;PA;BELÉM;XYZ;12345;ELEITO\n")
    client.post("/api/lake/datasets", json={"name": "tse_cand_2024"})
    client.post("/api/lake/datasets/tse_cand_2024/enviar", json={
        "filename": "c.csv", "content_base64": base64.b64encode(csv.encode("latin-1")).decode(),
        "delimiter": ";", "encoding": "latin-1"})
    t = collect(db, "tse", tipo="candidatos", dataset="tse_cand_2024", uf="PA")
    assert t.status == "success", t.message
    cand = db.get(Entity, "candidatura:250001")
    assert cand.properties["cargo"] == "VEREADOR" and "DADOS_PESSOAIS" in cand.markings
    link = db.scalar(select(Relation).where(Relation.target_id == "candidatura:250001", Relation.kind == "candidato_em"))
    person = db.get(Entity, link.source_id)
    assert person.properties["cpf_mascarado"] == "***123456**" and "11312345600" not in str(person.properties)

    rec = ("SQ_CANDIDATO;SQ_RECEITA;NR_CPF_CNPJ_DOADOR;NM_DOADOR;VR_RECEITA;DT_RECEITA;DS_ORIGEM_RECEITA\n"
           f"250001;1;{FORN};FORNECEDORA ALFA LTDA;1500,50;01/09/2024;Recursos de pessoas jurídicas\n"
           f"250001;2;{FORN};FORNECEDORA ALFA LTDA;499,50;02/09/2024;Recursos de pessoas jurídicas\n")
    client.post("/api/lake/datasets", json={"name": "tse_receitas_2024"})
    client.post("/api/lake/datasets/tse_receitas_2024/enviar", json={
        "filename": "r.csv", "content_base64": base64.b64encode(rec.encode("latin-1")).decode(), "delimiter": ";",
        "encoding": "latin-1"})
    for _ in range(2):  # recarregar o arquivo não soma duas vezes
        assert collect(db, "tse", tipo="receitas", dataset="tse_receitas_2024").status == "success"
    don = db.scalar(select(Relation).where(Relation.kind == "doou_para", Relation.target_id == "candidatura:250001"))
    assert don.properties["valor"] == 2000.0


def test_receita_layout_upload_and_partners(client, db):
    socios = (f"{FORN[:8]};2;CARLOS LIMA;***987654**;49;20250315;;***000000**;;00;4\n"
              "99999999;2;FORA DO GRAFO;***111111**;49;20250315;;;;00;4\n")
    client.post("/api/lake/datasets", json={"name": "receita_socios_2026_03"})
    up = client.post("/api/lake/datasets/receita_socios_2026_03/enviar", json={
        "filename": "Socios0.csv", "content_base64": base64.b64encode(socios.encode("latin-1")).decode(),
        "layout": "receita_socios"})
    assert up.status_code == 201, up.text
    ds = client.get("/api/lake/datasets/receita_socios_2026_03").json()
    assert "representante_legal" not in {c["name"] for c in ds["schema"]}
    if not identity.lookup(db, "cnpj", FORN):
        from app.services import procurement

        procurement.empresa(db, FORN, "FORNECEDORA ALFA LTDA", "teste")
        db.commit()
    r = collect(db, "receita_arquivos", dataset_socios="receita_socios_2026_03")
    assert r.status == "success", r.message
    assert r.stats["socios"] == 1
    names = {db.get(Entity, rel.source_id).name for rel in db.scalars(select(Relation).where(
        Relation.target_id == f"empresa:{FORN}", Relation.kind == "socio_de"))}
    assert "CARLOS LIMA" in names and "FORA DO GRAFO" not in names
    assert db.scalar(select(Identifier).where(Identifier.value.like("***987654**|%"))) is not None
