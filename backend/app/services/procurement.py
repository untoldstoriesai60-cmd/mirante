"""Vertical de compras públicas: contratos, órgãos, fornecedores, sócios, sanções e candidaturas.

Tudo vem de fontes oficiais abertas (PNCP, Receita Federal via BrasilAPI ou arquivo, CEIS/CNEP do Portal da
Transparência e TSE). Pessoas físicas entram só com CPF mascarado, como a própria fonte publica, e ficam
com a marcação DADOS_PESSOAIS. Não guardamos e-mail, telefone nem endereço de pessoas.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..models import Entity
from . import identity, security
from .provenance import record
from .store import upsert_entity, upsert_relation

EMAIL_OR_CPF = re.compile(r"\S+@\S+|\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
ESFERAS = {"F": "Federal", "E": "Estadual", "M": "Municipal", "D": "Distrital", "N": "Não se aplica"}
PODERES = {"E": "Executivo", "L": "Legislativo", "J": "Judiciário", "N": "Não se aplica"}


def clean_text(text: Any, size: int = 500) -> str:
    return EMAIL_OR_CPF.sub("…", " ".join(str(text or "").split()))[:size]


def parse_date(value: Any) -> date | None:
    if not value:
        return None
    text = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _iso(value: date | None) -> str | None:
    return value.isoformat() if value else None


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, int | float | Decimal):
        return float(value)
    text = str(value).strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _municipio(db: Session, ibge: Any) -> str | None:
    code = identity.digits(ibge)
    if len(code) == 7 and db.get(Entity, f"municipio:{code}") is not None:
        return f"municipio:{code}"
    return None


# --------------------------------------------------------------------------- organizações e pessoas
def empresa(db: Session, cnpj: str, name: str, source: str, properties: dict[str, Any] | None = None) -> str:
    cnpj = identity.normalize("cnpj", cnpj)
    eid = f"empresa:{cnpj}"
    existing = identity.lookup(db, "cnpj", cnpj)
    if existing and existing != eid:
        eid = existing
    current = db.get(Entity, eid)
    props = {"cnpj": cnpj, **{k: v for k, v in (properties or {}).items() if v not in (None, "")}}
    # Um CNPJ já conhecido como órgão continua órgão; o nome só é trocado quando vem um nome novo.
    upsert_entity(db, eid, current.type_key if current is not None else "empresa",
                  clean_text(name, 200) or (current.name if current is not None else cnpj), properties=props,
                  source=source)
    db.flush()
    identity.attach(db, eid, "cnpj", cnpj, source)
    identity.attach(db, eid, "cnpj_basico", cnpj[:8], source)
    return eid


def orgao(db: Session, cnpj: str, name: str, source: str, properties: dict[str, Any] | None = None) -> str:
    cnpj = identity.normalize("cnpj", cnpj)
    eid = identity.lookup(db, "cnpj", cnpj) or f"orgao_publico:{cnpj}"
    current = db.get(Entity, eid)
    type_key = current.type_key if current is not None else "orgao_publico"
    upsert_entity(db, eid, type_key, clean_text(name, 200) or cnpj,
                  properties={"cnpj": cnpj, **{k: v for k, v in (properties or {}).items() if v not in (None, "")}},
                  source=source)
    db.flush()
    identity.attach(db, eid, "cnpj", cnpj, source)
    return eid


def pessoa(db: Session, cpf: str, name: str, source: str, properties: dict[str, Any] | None = None) -> str | None:
    """Pessoa física só com CPF mascarado (seis dígitos centrais), como publicam Receita e Transparência."""
    masked = identity.mask_cpf(cpf) if len(identity.digits(cpf)) == 11 else None
    if masked is None and re.fullmatch(r"\*{3}\d{6}\*{2}", re.sub(r"[.\-\s]", "", str(cpf or ""))):
        masked = re.sub(r"[.\-\s]", "", str(cpf))
    nome = clean_text(name, 160).upper()
    if not nome:
        return None
    key = security.pseudonym(masked or "", identity.normalize_name(nome))
    eid = f"pessoa:{key}"
    props = {"cpf_mascarado": masked, **{k: v for k, v in (properties or {}).items() if v not in (None, "")}}
    upsert_entity(db, eid, "pessoa", nome, properties={k: v for k, v in props.items() if v},
                  markings=["DADOS_PESSOAIS"], source=source)
    db.flush()
    if masked:
        identity.attach(db, eid, "cpf_mascarado", f"{masked}|{identity.normalize_name(nome)}", source)
    return eid


# --------------------------------------------------------------------------- PNCP
def contract_from_pncp(db: Session, row: dict[str, Any]) -> dict[str, str | None]:
    """Materializa um contrato do PNCP com órgão, unidade, fornecedor e município."""
    source = "PNCP"
    control = row["numeroControlePNCP"]
    org = row.get("orgaoEntidade") or {}
    unit = row.get("unidadeOrgao") or {}
    uf = unit.get("ufSigla")
    mun = _municipio(db, unit.get("codigoIbge"))
    org_id = None
    if identity.valid_cnpj(str(org.get("cnpj", ""))):
        org_id = orgao(db, org["cnpj"], org.get("razaoSocial", ""), source, {
            "esfera": ESFERAS.get(str(org.get("esferaId", "")), org.get("esferaId")),
            "poder": PODERES.get(str(org.get("poderId", "")), org.get("poderId")), "uf": uf})
    unit_id = None
    if org_id and unit.get("codigoUnidade"):
        cnpj = identity.digits(org["cnpj"])
        unit_id = f"unidade_compradora:{cnpj}-{unit['codigoUnidade']}"
        upsert_entity(db, unit_id, "unidade_compradora", clean_text(unit.get("nomeUnidade"), 200) or unit_id,
                      properties={"codigo": str(unit["codigoUnidade"]), "uf": uf,
                                  "municipio_ibge": identity.digits(unit.get("codigoIbge")) or None},
                      source=source)
        upsert_relation(db, unit_id, org_id, "unidade_de", source=source)
        if mun:
            upsert_relation(db, unit_id, mun, "sede_em", source=source)
    cid = f"contrato:{control}"
    signed = parse_date(row.get("dataAssinatura"))
    start, end = parse_date(row.get("dataVigenciaInicio")), parse_date(row.get("dataVigenciaFim"))
    url = None
    m = re.fullmatch(r"(\d{14})-2-(\d+)/(\d{4})", control)
    if m:
        url = f"https://pncp.gov.br/app/contratos/{m.group(1)}/{m.group(3)}/{int(m.group(2))}"
    objeto = clean_text(row.get("objetoContrato"), 600)
    tipo = (row.get("tipoContrato") or {}).get("nome") if isinstance(row.get("tipoContrato"), dict) else None
    categoria = (row.get("categoriaProcesso") or {}).get("nome") \
        if isinstance(row.get("categoriaProcesso"), dict) else None
    upsert_entity(db, cid, "contrato", f"{row.get('numeroContratoEmpenho') or control} · {objeto[:80]}",
                  description=objeto, source=source, properties={
                      "numero_controle": control, "objeto": objeto, "valor_global": _num(row.get("valorGlobal")),
                      "valor_inicial": _num(row.get("valorInicial")),
                      "data_assinatura": signed.isoformat() if signed else None,
                      "vigencia_inicio": start.isoformat() if start else None,
                      "vigencia_fim": end.isoformat() if end else None, "tipo": tipo, "categoria": categoria,
                      "uf": uf, "url": url, "processo": clean_text(row.get("processo"), 80) or None})
    identity.attach(db, cid, "pncp", control, source)
    if org_id:
        upsert_relation(db, org_id, cid, "contratou", source=source, valid_from=start or signed, valid_to=end,
                        properties={"valor_global": _num(row.get("valorGlobal"))})
    if unit_id:
        upsert_relation(db, cid, unit_id, "publicado_por", source=source)
    if mun:
        upsert_relation(db, cid, mun, "executado_em", source=source)
    supplier = supplier_from(db, row.get("tipoPessoa"), row.get("niFornecedor"),
                             row.get("nomeRazaoSocialFornecedor"), source)
    if supplier:
        upsert_relation(db, cid, supplier, "fornecido_por", source=source, valid_from=start or signed, valid_to=end)
    record(db, "entity", cid, control, signed.isoformat() if signed else None,
           {"valor_global": _num(row.get("valorGlobal")), "fornecedor": supplier, "orgao": org_id})
    return {"contrato": cid, "orgao": org_id, "unidade": unit_id, "fornecedor": supplier}


def supplier_from(db: Session, kind: Any, ni: Any, name: Any, source: str) -> str | None:
    digits = identity.digits(ni)
    kind = str(kind or "").upper()
    if kind == "PJ" or (len(digits) == 14 and identity.valid_cnpj(digits)):
        return empresa(db, digits, str(name or ""), source) if identity.valid_cnpj(digits) else None
    if kind == "PF" or len(digits) == 11 or "*" in str(ni or ""):
        return pessoa(db, str(ni or ""), str(name or ""), source)
    if kind == "PE" and name:  # pessoa jurídica estrangeira: sem CNPJ
        eid = f"empresa:estrangeira:{security.pseudonym(identity.normalize_name(str(name)))}"
        upsert_entity(db, eid, "empresa", clean_text(name, 200), properties={"estrangeira": True}, source=source)
        return eid
    return None


# --------------------------------------------------------------------------- Receita Federal (via BrasilAPI)
SOCIO_PJ, SOCIO_PF = "1", "2"


def company_from_cnpj_record(db: Session, data: dict[str, Any], source: str) -> dict[str, Any]:
    """Cadastro da Receita: empresa, sede e quadro de sócios. Descarta e-mail, telefone e endereço de sócios."""
    cnpj = identity.digits(data.get("cnpj"))
    if not identity.valid_cnpj(cnpj):
        raise ValueError("CNPJ inválido no cadastro")
    ibge = identity.digits(data.get("codigo_municipio_ibge"))
    props = {
        "razao_social": clean_text(data.get("razao_social"), 200),
        "nome_fantasia": clean_text(data.get("nome_fantasia"), 200) or None,
        "situacao": data.get("descricao_situacao_cadastral"),
        "data_situacao": data.get("data_situacao_cadastral"),
        "cnae": str(data.get("cnae_fiscal") or "") or None,
        "cnae_descricao": data.get("cnae_fiscal_descricao"),
        "natureza_juridica": data.get("natureza_juridica"),
        "porte": data.get("porte") or data.get("descricao_porte"),
        "capital_social": _num(data.get("capital_social")),
        "data_abertura": _iso(parse_date(data.get("data_inicio_atividade"))),
        "uf": data.get("uf"), "municipio_ibge": ibge or None, "municipio": data.get("municipio"),
        "opcao_simples": data.get("opcao_pelo_simples"), "opcao_mei": data.get("opcao_pelo_mei"),
        "cadastro_atualizado_em": date.today().isoformat(),
    }
    eid = empresa(db, cnpj, props["razao_social"] or cnpj, source, props)
    mun = _municipio(db, ibge)
    if mun:
        upsert_relation(db, eid, mun, "sede_em", source=source)
    partners = [pid for s in data.get("qsa") or [] if (pid := partner(db, eid, s, source))]
    record(db, "entity", eid, cnpj, date.today().isoformat(), {"socios": len(partners), "situacao": props["situacao"]})
    return {"empresa": eid, "socios": partners}


def partner(db: Session, company_id: str, s: dict[str, Any], source: str) -> str | None:
    """Uma linha do quadro de sócios (QSA): 1 = pessoa jurídica, 2 = pessoa física, 3 = estrangeiro."""
    kind = str(s.get("identificador_de_socio") or "")
    name = s.get("nome_socio") or s.get("nome_socio_razao_social")
    doc = str(s.get("cnpj_cpf_do_socio") or "")
    since = parse_date(s.get("data_entrada_sociedade"))
    qual = s.get("qualificacao_socio") or s.get("codigo_qualificacao_socio")
    pid = None
    if kind == SOCIO_PJ and identity.valid_cnpj(identity.digits(doc)):
        pid = empresa(db, doc, name or "", source)
    elif kind == SOCIO_PF or "*" in doc:
        pid = pessoa(db, doc, name or "", source, {"faixa_etaria": s.get("faixa_etaria")})
    elif name:  # sócio estrangeiro: sem documento brasileiro
        pid = pessoa(db, "", name, source, {"estrangeiro": True})
    if pid:
        upsert_relation(db, pid, company_id, "socio_de", source=source, valid_from=since,
                        properties={"qualificacao": qual})
    return pid


# --------------------------------------------------------------------------- CEIS e CNEP
def _pick(row: dict[str, Any], *names: str) -> Any:
    norm = {identity.normalize_text(k).replace(" ", "_"): v for k, v in row.items()}
    for n in names:
        v = norm.get(identity.normalize_text(n).replace(" ", "_"))
        if v not in (None, ""):
            return v
    return None


def sanction_from_row(db: Session, row: dict[str, Any], cadastro: str, source: str) -> dict[str, Any] | None:
    """Aceita a linha do CSV de download ou o JSON achatado da API do Portal da Transparência."""
    doc = str(_pick(row, "cpf_ou_cnpj_do_sancionado", "cnpj_formatado", "cpf_formatado", "codigo_formatado",
                    "sancionado_codigo_formatado", "pessoa_cnpj_formatado", "pessoa_cpf_formatado") or "")
    name = _pick(row, "nome_do_sancionado", "razao_social_cadastro_receita", "sancionado_nome", "pessoa_nome",
                 "nome_informado_pelo_orgao_sancionador")
    code = _pick(row, "codigo_da_sancao", "id") or security.pseudonym(doc, str(name), str(_pick(row, "data_inicio_sancao",
                                                                                                  "data_inicio")))
    if not name:
        return None
    start = parse_date(_pick(row, "data_inicio_sancao", "data_inicio"))
    end = parse_date(_pick(row, "data_final_sancao", "data_fim_sancao", "data_fim"))
    categoria = _pick(row, "categoria_da_sancao", "tipo_sancao_descricao_resumida", "tipo_sancao")
    orgao_nome = _pick(row, "orgao_sancionador", "orgao_sancionador_nome")
    sid = f"sancao:{cadastro.lower()}:{code}"
    upsert_entity(db, sid, "sancao", f"{cadastro} · {clean_text(categoria, 120) or 'Sanção'}", source=source,
                  properties={"cadastro": cadastro, "categoria": clean_text(categoria, 200) or None,
                              "inicio": start.isoformat() if start else None, "fim": end.isoformat() if end else None,
                              "orgao_sancionador": clean_text(orgao_nome, 200) or None,
                              "uf_orgao": _pick(row, "uf_orgao_sancionador", "orgao_sancionador_sigla_uf"),
                              "processo": clean_text(_pick(row, "numero_do_processo", "numero_processo"), 80) or None,
                              "fundamentacao": clean_text(_pick(row, "fundamentacao_legal", "fundamentacao"), 300)
                              or None,
                              "abrangencia": clean_text(_pick(row, "abragencia_definida_em_decisao_judicial",
                                                              "abrangencia_definida_em_decisao_judicial",
                                                              "abrangencia_definida_decisao_judicial"), 200) or None})
    digits = identity.digits(doc)
    kind = str(_pick(row, "tipo_de_pessoa", "pessoa_tipo") or "").upper()
    if len(digits) == 14 and identity.valid_cnpj(digits):
        target = empresa(db, digits, str(name), source)
    elif kind.startswith(("F", "PF")) or len(digits) == 11 or "*" in doc:
        target = pessoa(db, doc, str(name), source)
    else:
        target = None
    if target:
        upsert_relation(db, target, sid, "sancionado_em", source=source, valid_from=start, valid_to=end)
        if target.startswith("pessoa:"):
            security.apply_markings(db.get(Entity, sid), ["DADOS_PESSOAIS"])
    record(db, "entity", sid, str(code), start.isoformat() if start else None, {"cadastro": cadastro})
    return {"sancao": sid, "sancionado": target}


def flatten(obj: Any, prefix: str = "") -> dict[str, Any]:
    """Achata o JSON da API do Portal da Transparência: {"pessoa": {"cnpjFormatado": x}} → pessoa_cnpj_formatado."""
    out: dict[str, Any] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = re.sub(r"(?<!^)(?=[A-Z])", "_", k).lower()
            out.update(flatten(v, f"{prefix}{key}_"))
    elif isinstance(obj, list):
        out[prefix.rstrip("_")] = "; ".join(str(x.get("descricao", x)) if isinstance(x, dict) else str(x) for x in obj)
    else:
        out[prefix.rstrip("_")] = obj
    return out


# --------------------------------------------------------------------------- TSE
def candidacy_from_row(db: Session, row: dict[str, Any], source: str = "TSE") -> dict[str, Any] | None:
    sq = _pick(row, "SQ_CANDIDATO")
    name = _pick(row, "NM_CANDIDATO")
    if not sq or not name:
        return None
    pid = pessoa(db, str(_pick(row, "NR_CPF_CANDIDATO") or ""), str(name), source,
                 {"uf": _pick(row, "SG_UF_NASCIMENTO")})
    ano = _pick(row, "ANO_ELEICAO")
    cid = f"candidatura:{sq}"
    upsert_entity(db, cid, "candidatura", f"{_pick(row, 'NM_URNA_CANDIDATO') or name} · {_pick(row, 'DS_CARGO')} "
                  f"{ano}", source=source, markings=["DADOS_PESSOAIS"], properties={
                      "ano": int(ano) if str(ano or "").isdigit() else None, "cargo": _pick(row, "DS_CARGO"),
                      "partido": _pick(row, "SG_PARTIDO"), "numero": str(_pick(row, "NR_CANDIDATO") or ""),
                      "uf": _pick(row, "SG_UF"), "unidade_eleitoral": _pick(row, "NM_UE"),
                      "situacao": _pick(row, "DS_SIT_TOT_TURNO", "DS_SITUACAO_CANDIDATURA")})
    identity.attach(db, cid, "sq_candidato", str(sq), source)
    if pid:
        upsert_relation(db, pid, cid, "candidato_em", source=source)
    return {"candidatura": cid, "pessoa": pid}


def donation_from_row(db: Session, row: dict[str, Any], source: str = "TSE") -> dict[str, Any] | None:
    """Receita de campanha declarada ao TSE: doador (CPF mascarado ou CNPJ) → candidatura."""
    sq = _pick(row, "SQ_CANDIDATO")
    doc = str(_pick(row, "NR_CPF_CNPJ_DOADOR") or "")
    name = _pick(row, "NM_DOADOR", "NM_DOADOR_RFB")
    if not sq or not name or db.get(Entity, f"candidatura:{sq}") is None:
        return None
    digits = identity.digits(doc)
    donor = empresa(db, digits, str(name), source) if len(digits) == 14 and identity.valid_cnpj(digits) \
        else pessoa(db, doc, str(name), source)
    if not donor:
        return None
    value = _num(_pick(row, "VR_RECEITA")) or 0.0
    receipt = str(_pick(row, "SQ_RECEITA") or security.pseudonym(doc, str(value), str(_pick(row, "DT_RECEITA"))))
    rel = upsert_relation(db, donor, f"candidatura:{sq}", "doou_para", source=source,
                          valid_from=parse_date(_pick(row, "DT_RECEITA")))
    # Por receita, para a recarga do mesmo arquivo não somar duas vezes.
    receipts = {**(rel.properties or {}).get("receitas", {}), receipt: value}
    rel.properties = {**(rel.properties or {}), "receitas": receipts, "valor": round(sum(receipts.values()), 2),
                      "origem": _pick(row, "DS_ORIGEM_RECEITA")}
    return {"doador": donor, "candidatura": f"candidatura:{sq}", "valor": value}
