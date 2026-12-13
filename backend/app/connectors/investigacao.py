"""Conectores da vertical de compras: PNCP com objetos, cadastro CNPJ, CEIS/CNEP, TSE e arquivos da Receita.

Os arquivos grandes (Receita, TSE, download do CEIS) entram primeiro no lake e daqui só se materializa o que
interessa: sócios de empresas já presentes no grafo, candidaturas de uma UF, sanções de um cadastro.
"""

from __future__ import annotations

import time
from datetime import date
from typing import Any

import httpx
from sqlalchemy import select

from ..config import get_settings
from ..models import Entity
from ..platform_models import Dataset, Identifier
from ..services import identity, lake, procurement
from . import pncp
from .base import IngestContext

BRASILAPI = "https://brasilapi.com.br/api/cnpj/v1/{cnpj}"
TRANSPARENCIA = "https://api.portaldatransparencia.gov.br/api-de-dados/{cadastro}"
MAX_CNPJ = 60

# Leiautes oficiais dos arquivos abertos do CNPJ (Receita Federal), sem cabeçalho, ';' e latin-1.
RECEITA_LAYOUTS = {
    "receita_empresas": ["cnpj_basico", "razao_social", "natureza_juridica", "qualificacao_responsavel",
                         "capital_social", "porte_empresa", "ente_federativo_responsavel"],
    "receita_estabelecimentos": [
        "cnpj_basico", "cnpj_ordem", "cnpj_dv", "identificador_matriz_filial", "nome_fantasia", "situacao_cadastral",
        "data_situacao_cadastral", "motivo_situacao_cadastral", "nome_cidade_exterior", "pais",
        "data_inicio_atividade", "cnae_fiscal_principal", "cnae_fiscal_secundaria", "tipo_logradouro", "logradouro",
        "numero", "complemento", "bairro", "cep", "uf", "municipio", "ddd_1", "telefone_1", "ddd_2", "telefone_2",
        "ddd_fax", "fax", "correio_eletronico", "situacao_especial", "data_situacao_especial"],
    "receita_socios": ["cnpj_basico", "identificador_socio", "nome_socio_razao_social", "cpf_cnpj_socio",
                       "qualificacao_socio", "data_entrada_sociedade", "pais", "representante_legal",
                       "nome_do_representante", "qualificacao_representante_legal", "faixa_etaria"],
}
# Contatos e endereço não entram no lake: em MEIs o endereço costuma ser a casa da pessoa.
RECEITA_KEEP = {
    "receita_empresas": RECEITA_LAYOUTS["receita_empresas"],
    "receita_estabelecimentos": ["cnpj_basico", "cnpj_ordem", "cnpj_dv", "identificador_matriz_filial",
                                 "nome_fantasia", "situacao_cadastral", "data_situacao_cadastral",
                                 "data_inicio_atividade", "cnae_fiscal_principal", "uf", "municipio"],
    "receita_socios": ["cnpj_basico", "identificador_socio", "nome_socio_razao_social", "cpf_cnpj_socio",
                       "qualificacao_socio", "data_entrada_sociedade", "faixa_etaria"],
}
SITUACOES = {"01": "NULA", "02": "ATIVA", "03": "SUSPENSA", "04": "INAPTA", "08": "BAIXADA"}


def _day(params: dict[str, Any]) -> date:
    raw = params.get("data") or pncp.yesterday().isoformat()
    try:
        day = date.fromisoformat(raw)
        if day.isoformat() != raw or day > pncp.yesterday():
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ValueError("Informe uma data encerrada em Brasília (AAAA-MM-DD).") from exc
    return day


def pncp_objetos(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Cada contrato do dia vira objeto ligado a órgão, unidade, município e fornecedor."""
    day = _day(params)
    uf = str(params.get("uf") or "").upper().strip()
    if uf and uf not in pncp.STATES:
        raise ValueError("UF inválida")
    stats = {"data": day.isoformat(), "uf": uf or "todas", "contratos": 0, "fornecedores_pj": 0,
             "fornecedores_pf": 0, "sem_fornecedor": 0, "receitas_excluidas": 0}
    suppliers: set[str] = set()
    for rows in pncp._pages(ctx, day):
        for row in rows:
            if row.get("receita"):
                stats["receitas_excluidas"] += 1
                continue
            if uf and (row.get("unidadeOrgao") or {}).get("ufSigla") != uf:
                continue
            out = procurement.contract_from_pncp(ctx.db, row)
            stats["contratos"] += 1
            if out["fornecedor"]:
                suppliers.add(out["fornecedor"])
            else:
                stats["sem_fornecedor"] += 1
        ctx.db.flush()
    stats["fornecedores_pj"] = sum(1 for s in suppliers if not s.startswith("pessoa:"))
    stats["fornecedores_pf"] = len(suppliers) - stats["fornecedores_pj"]
    return stats


def _pending_cnpjs(ctx: IngestContext, limit: int) -> list[str]:
    """Fornecedores e órgãos ainda sem cadastro da Receita, priorizando quem tem contratos."""
    ids = ctx.db.execute(select(Identifier.value, Entity.properties).join(Entity, Entity.id == Identifier.entity_id)
                         .where(Identifier.scheme == "cnpj", Entity.type_key == "empresa")).all()
    return [v for v, props in ids if not (props or {}).get("cadastro_atualizado_em")][:limit]


def cnpj_cadastro(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Cadastro público da Receita (via BrasilAPI) com o quadro de sócios. CPF de sócio vem mascarado."""
    raw = str(params.get("cnpjs") or "").strip()
    if raw:
        cnpjs = [identity.digits(c) for c in raw.replace(";", ",").split(",") if c.strip()]
        bad = [c for c in cnpjs if not identity.valid_cnpj(c)]
        if bad:
            raise ValueError("CNPJ inválido: " + ", ".join(bad[:5]))
    else:
        limit = int(params.get("pendentes") or 20)
        if not 1 <= limit <= MAX_CNPJ:
            raise ValueError(f"Use de 1 a {MAX_CNPJ} CNPJs por coleta.")
        cnpjs = _pending_cnpjs(ctx, limit)
    if len(cnpjs) > MAX_CNPJ:
        raise ValueError(f"Use até {MAX_CNPJ} CNPJs por coleta.")
    found = missing = partners = 0
    for i, cnpj in enumerate(dict.fromkeys(cnpjs)):
        if i:
            time.sleep(float(params.get("pausa", 1.0)))
        try:
            data = ctx.get_json(BRASILAPI.format(cnpj=cnpj), backoff=5)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (400, 404):
                missing += 1
                ctx.note(f"{cnpj}: não encontrado no cadastro")
                continue
            raise
        out = procurement.company_from_cnpj_record(ctx.db, data, "Receita Federal (BrasilAPI)")
        found += 1
        partners += len(out["socios"])
        ctx.db.flush()
    return {"consultados": len(cnpjs), "encontrados": found, "nao_encontrados": missing, "socios": partners}


def sancoes(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """CEIS e CNEP pela API do Portal da Transparência (chave gratuita) ou por arquivo já carregado no lake."""
    cadastro = str(params.get("cadastro") or "ceis").lower()
    if cadastro not in {"ceis", "cnep"}:
        raise ValueError("Cadastro deve ser ceis ou cnep")
    dataset = str(params.get("dataset") or "").strip()
    count = linked = 0
    if dataset:
        for row in _dataset_rows(ctx, dataset):
            out = procurement.sanction_from_row(ctx.db, row, cadastro.upper(), "Portal da Transparência (arquivo)")
            count += bool(out)
            linked += bool(out and out["sancionado"])
        return {"cadastro": cadastro, "origem": f"lake:{dataset}", "sancoes": count, "vinculadas": linked}
    key = get_settings().transparencia_api_key
    if key is None or not key.get_secret_value():
        raise ValueError("Configure MIRANTE_TRANSPARENCIA_API_KEY ou carregue o arquivo de download no lake.")
    headers = {"chave-api-dados": key.get_secret_value(), "Accept": "application/json"}
    query: dict[str, Any] = {}
    if params.get("cnpj"):
        query["codigoSancionado"] = identity.digits(params["cnpj"])
    pages = int(params.get("paginas") or 5)
    if not 1 <= pages <= 50:
        raise ValueError("Use de 1 a 50 páginas.")
    for page in range(1, pages + 1):
        if page > 1:
            time.sleep(0.8)  # limite da API: 90 requisições por minuto em horário comercial
        rows = ctx.get_json(TRANSPARENCIA.format(cadastro=cadastro), params={**query, "pagina": page},
                            headers=headers, backoff=10)
        if not rows:
            break
        for item in rows:
            out = procurement.sanction_from_row(ctx.db, procurement.flatten(item), cadastro.upper(),
                                                "Portal da Transparência")
            count += bool(out)
            linked += bool(out and out["sancionado"])
        ctx.db.flush()
    return {"cadastro": cadastro, "origem": "api", "sancoes": count, "vinculadas": linked}


def _dataset_rows(ctx: IngestContext, dataset: str, where: str = "", params: list | None = None):
    if ctx.db.get(Dataset, dataset) is None:
        raise ValueError(f"Dataset {dataset} não existe no lake")
    con = lake.connect(ctx.db, [dataset])
    try:
        cur = con.execute(f"SELECT * FROM {lake._q(dataset)} {where}", params or [])
        names = [d[0] for d in cur.description]
        while batch := cur.fetchmany(2000):
            for r in batch:
                yield dict(zip(names, r, strict=True))
    finally:
        con.close()


def tse(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Candidaturas e receitas de campanha a partir dos arquivos do Portal de Dados Abertos do TSE."""
    kind = str(params.get("tipo") or "candidatos")
    dataset = str(params.get("dataset") or "").strip()
    if kind not in {"candidatos", "receitas"} or not dataset:
        raise ValueError("Informe tipo (candidatos ou receitas) e o dataset do lake com o arquivo do TSE.")
    uf = str(params.get("uf") or "").upper()
    where, args = ("WHERE SG_UF = ?", [uf]) if uf else ("", [])
    done = skipped = 0
    for row in _dataset_rows(ctx, dataset, where, args):
        out = procurement.candidacy_from_row(ctx.db, row) if kind == "candidatos" \
            else procurement.donation_from_row(ctx.db, row)
        if out:
            done += 1
        else:
            skipped += 1
        if done % 1000 == 0:
            ctx.db.flush()
    return {"tipo": kind, "uf": uf or "todas", "materializados": done, "ignorados": skipped}


def receita_arquivos(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Sócios e estabelecimentos dos arquivos abertos do CNPJ, só para empresas já presentes no grafo."""
    basicos = {v for v in ctx.db.scalars(select(Identifier.value).where(Identifier.scheme == "cnpj_basico"))}
    if not basicos:
        return {"empresas_no_grafo": 0, "socios": 0, "estabelecimentos": 0}
    stats = {"empresas_no_grafo": len(basicos), "socios": 0, "estabelecimentos": 0}
    marks = ",".join("?" * len(basicos))
    if ds := params.get("dataset_estabelecimentos"):
        for row in _dataset_rows(ctx, ds, f"WHERE cnpj_basico IN ({marks})", sorted(basicos)):
            cnpj = f"{row['cnpj_basico']}{row['cnpj_ordem']}{row['cnpj_dv']}"
            if not identity.valid_cnpj(cnpj) or not identity.lookup(ctx.db, "cnpj", cnpj):
                continue
            opened = procurement.parse_date(row.get("data_inicio_atividade"))
            procurement.empresa(ctx.db, cnpj, "", "Receita Federal (arquivo)", {
                "nome_fantasia": procurement.clean_text(row.get("nome_fantasia"), 200) or None,
                "situacao": SITUACOES.get(str(row.get("situacao_cadastral") or "").zfill(2)),
                "data_abertura": opened.isoformat() if opened else None,
                "cnae": row.get("cnae_fiscal_principal"), "uf": row.get("uf"),
                "cadastro_atualizado_em": date.today().isoformat()})
            stats["estabelecimentos"] += 1
    if ds := params.get("dataset_socios"):
        for row in _dataset_rows(ctx, ds, f"WHERE cnpj_basico IN ({marks})", sorted(basicos)):
            companies = list(ctx.db.scalars(select(Identifier.entity_id).where(
                Identifier.scheme == "cnpj_basico", Identifier.value == row["cnpj_basico"])))
            record = {"identificador_de_socio": row.get("identificador_socio"),
                      "nome_socio": row.get("nome_socio_razao_social"), "cnpj_cpf_do_socio": row.get("cpf_cnpj_socio"),
                      "qualificacao_socio": row.get("qualificacao_socio"),
                      "data_entrada_sociedade": row.get("data_entrada_sociedade"), "faixa_etaria": row.get("faixa_etaria")}
            for company in companies:
                procurement.partner(ctx.db, company, record, "Receita Federal (arquivo)")
                stats["socios"] += 1
            if stats["socios"] % 1000 == 0:
                ctx.db.flush()
    return stats
