"""PNCP com agregados de despesa por território e avisos individuais de pregões eletrônicos."""

import re
import time
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from ..models import utcnow
from ..seed.base_data import UFS
from ..services.store import ensure_indicator, upsert_event, upsert_observations
from .base import IngestContext

URL = "https://pncp.gov.br/api/consulta/v1/contratos"
PAGE_SIZE = 500
MAX_PAGES = 60
STATES = {uf: str(code) for uf, code, *_ in UFS}


def yesterday() -> date:
    # O PNCP começou em 2021, já sem horário de verão em Brasília.
    return (utcnow() - timedelta(hours=3, days=1)).date()


def _pages(ctx: IngestContext, day: date):
    stamp = day.strftime("%Y%m%d")
    total = pages = None
    for number in range(1, MAX_PAGES + 1):
        if number > 1:
            time.sleep(2)
        result = ctx.get_json(URL, params={"dataInicial": stamp, "dataFinal": stamp,
                                           "pagina": number, "tamanhoPagina": PAGE_SIZE},
                              allow_empty=True, parse_float=Decimal, backoff=10)
        if not result or not result.get("data"):
            raise ValueError(f"PNCP sem registros na página {number} de {day}. Nenhum dado publicado.")
        if number == 1:
            total, pages = result["totalRegistros"], result["totalPaginas"]
            if pages > MAX_PAGES:
                raise ValueError(f"O dia excede o limite de {MAX_PAGES} páginas do PNCP.")
        if (result["numeroPagina"] != number or result["totalPaginas"] != pages
                or result["totalRegistros"] != total or pages != (total + PAGE_SIZE - 1) // PAGE_SIZE
                or len(result["data"]) != min(PAGE_SIZE, total - (number - 1) * PAGE_SIZE)):
            raise ValueError("Paginação do PNCP incompleta ou alterada. Repita a coleta.")
        yield result["data"]
        if number == pages:
            return


def contratos(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    raw = params.get("data") or yesterday().isoformat()
    try:
        day = date.fromisoformat(raw)
        if day.isoformat() != raw or day > yesterday():
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ValueError("Informe uma data encerrada em Brasília (AAAA-MM-DD).") from exc

    counts = dict.fromkeys(STATES, 0)
    totals = dict.fromkeys(STATES, Decimal(0))
    cities = defaultdict(dict)
    seen = set()
    revenue = missing = 0
    for page, rows in enumerate(_pages(ctx, day), 1):
        if page == 1:
            source = ctx.db.info["source_url"]
        for row in rows:
            control = row.get("numeroControlePNCP")
            if not control or control in seen:
                raise ValueError("Identificador ausente ou repetido no PNCP. Repita a coleta.")
            seen.add(control)
            if (row.get("dataPublicacaoPncp", "")[:10] != raw or not isinstance(row.get("receita"), bool)):
                raise ValueError("Registro do PNCP com data ou classificação inconsistente.")
            if row["receita"]:
                revenue += 1
                continue
            unit = row.get("unidadeOrgao") or {}
            uf, value = unit.get("ufSigla"), row.get("valorGlobal")
            if uf not in STATES or type(value) not in (int, Decimal) or not Decimal(value).is_finite():
                raise ValueError("Despesa do PNCP sem UF ou valor global válido.")
            counts[uf] += 1
            totals[uf] += value
            code = str(unit.get("codigoIbge", ""))
            name = unit.get("municipioNome")
            if not (len(code) == 7 and code.isdecimal() and code.startswith(STATES[uf]) and name):
                code, name = "", "Município não identificado"
                missing += 1
            city = cities[uf].setdefault(code, {"ibge": code, "nome": name, "registros": 0, "valor_global": Decimal(0)})
            city["registros"] += 1
            city["valor_global"] += value

    # Gravar os zeros de um lote completo também corrige UFs que perderam registros em retificações.
    ctx.db.info["source_url"] = source
    observations = 0
    for key, label, unit, values in [
        ("pncp.contratos", "Contratos e empenhos publicados", "registros", counts),
        ("pncp.valor_global", "Valor global publicado", "R$", totals),
    ]:
        ensure_indicator(ctx.db, key, f"PNCP · {label}", unit=unit, source="PNCP", frequency="diária",
                         description="Publicações de despesa por UF da unidade. Valor global não equivale a pagamento.")
        points = [(f"uf:{uf}", day, val) for uf, val in values.items()]
        observations += upsert_observations(ctx.db, key, [*points, ("pais:BR", day, sum(values.values()))])
    for uf, count in counts.items():
        municipalities = [{**city, "valor_global": float(city["valor_global"])} for city in cities[uf].values()]
        upsert_event(ctx.db, f"pncp:{day}:{uf}", "procurement", f"PNCP · {uf} · {count} publicações de despesa",
                     datetime(day.year, day.month, day.day, 12, tzinfo=UTC), source="PNCP", url=source,
                     entity_id=f"uf:{uf}", properties={"data": raw, "registros": count,
                     "valor_global": float(totals[uf]), "municipios": municipalities})
    return {"data": raw, "paginas": page, "lidos": len(seen), "receitas_excluidas": revenue,
            "despesas": sum(counts.values()), "valor_global": float(sum(totals.values())),
            "sem_municipio": missing, "observacoes": observations, "boletins": len(counts)}


BIDS_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
BRT = timezone(timedelta(hours=-3))
BID_SIZE = 50
SITUATIONS = {1: "Divulgada", 2: "Revogada", 3: "Anulada", 4: "Suspensa"}


def _brasilia(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(BRT) if parsed.tzinfo else parsed.replace(tzinfo=BRT)


def editais(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Consulta pública de propostas. A ausência em uma página não prova cancelamento."""
    uf = str(params.get("uf", "")).strip().upper()
    horizon = str(params.get("dias", 15)).strip()
    if uf not in STATES or not re.fullmatch(r"[0-9]{1,2}", horizon) or not 1 <= int(horizon) <= 30:
        raise ValueError("Informe uma UF e um horizonte de 1 a 30 dias.")
    days = int(horizon)
    now = utcnow().astimezone(BRT)
    end = now.date() + timedelta(days=days)
    seen = set()
    total = pages = opened = 0
    for number in range(1, 101):
        if number > 1:
            time.sleep(2)
        response = ctx.get_json(BIDS_URL, params={"dataFinal": end.strftime("%Y%m%d"),
            "codigoModalidadeContratacao": 6, "uf": uf, "pagina": number, "tamanhoPagina": BID_SIZE},
            allow_empty=True, backoff=10)
        if number == 1 and (response is None or (not response.get("data") and response.get("totalRegistros") == 0)):
            return {"uf": uf, "avisos": 0, "paginas": 0, "em_prazo": 0, "ate": str(end)}
        if not response or not response.get("data"):
            raise ValueError("Dia sem resposta completa do PNCP.")
        if number == 1:
            total, pages = response["totalRegistros"], response["totalPaginas"]
        if (pages > 100 or pages != (total + BID_SIZE - 1) // BID_SIZE or response["numeroPagina"] != number
                or response["totalRegistros"] != total or response["totalPaginas"] != pages
                or len(response["data"]) != min(BID_SIZE, total - len(seen))):
            raise ValueError("Paginação do PNCP instável ou acima de 100 páginas. Reduza o horizonte.")
        for row in response["data"]:
            unit = row["unidadeOrgao"]
            match = re.fullmatch(r"(\d{14})-1-(\d+)/(\d{4})", row["numeroControlePNCP"])
            if (not match or row["numeroControlePNCP"] in seen or unit["ufSigla"] != uf
                    or row["modalidadeId"] != 6 or row["situacaoCompraId"] not in SITUATIONS):
                raise ValueError("Registro de pregão inconsistente. Confira a UF e tente novamente.")
            seen.add(row["numeroControlePNCP"])
            cnpj, seq, year = match.groups()
            status = SITUATIONS[row["situacaoCompraId"]]
            start, finish = _brasilia(row["dataAberturaProposta"]), _brasilia(row["dataEncerramentoProposta"])
            if finish < start:
                raise ValueError("Período de propostas inconsistente no PNCP.")
            opened += int(status == "Divulgada" and start <= now < finish)
            # Apenas uma descrição curta do objeto. Não copiar contatos ou documentos pessoais.
            title = re.sub(r"\S+@\S+|\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", "…", " ".join(row["objetoCompra"].split()))[:420]
            url = f"https://pncp.gov.br/app/editais/{cnpj}/{year}/{int(seq)}"
            upsert_event(ctx.db, "pregao:" + row["numeroControlePNCP"], "bid", title,
                         _brasilia(row["dataPublicacaoPncp"]).astimezone(UTC), entity_id=f"uf:{uf}",
                         source="PNCP", url=url, properties={"situacao": status, "municipio": unit["municipioNome"],
                         "abertura": start.isoformat(), "encerramento": finish.isoformat(),
                         "valor_estimado": row.get("valorTotalEstimado"), "atualizacao": row.get("dataAtualizacaoGlobal")})
        if number == pages:
            break
    return {"uf": uf, "avisos": len(seen), "paginas": pages, "em_prazo": opened, "ate": str(end)}
