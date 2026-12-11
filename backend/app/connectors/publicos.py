"""Fontes brasileiras de preços, calendário e cadastro de entes públicos."""

import math
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any

from ..models import utcnow
from ..seed.base_data import UFS
from ..services.store import ensure_indicator, upsert_event, upsert_observations
from .base import IngestContext, br_float

SIDRA = "https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/-12/variaveis/63"
SICONFI = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/entes"
FERIADOS = "https://brasilapi.com.br/api/feriados/v1"


def ipca(ctx: IngestContext, params: dict[str, Any]) -> dict:
    data = ctx.get_json(SIDRA, params={"localidades": "N1[all]"})
    rows = []
    for var in data:
        if str(var["id"]) != "63":
            continue
        for group in var["resultados"]:
            for series in group["series"]:
                for month, raw in series["serie"].items():
                    value = br_float(raw)
                    if value is not None and math.isfinite(value):
                        day = datetime.strptime(month, "%Y%m").date()
                        rows.append(("pais:BR", day, value))
    if not rows:
        raise ValueError("SIDRA não retornou valores mensais do IPCA.")
    key = "ibge.ipca_mensal"
    ensure_indicator(ctx.db, key, "IPCA · variação mensal", unit="%", source="IBGE/SIDRA", frequency="mensal")
    return {"observacoes": upsert_observations(ctx.db, key, rows)}


def feriados(ctx: IngestContext, params: dict[str, Any]) -> dict:
    year = int(params.get("ano", utcnow().year))
    if not 1900 <= year <= 2199:
        raise ValueError("Informe um ano de 1900 a 2199.")
    url = f"{FERIADOS}/{year}"
    items = ctx.get_json(url)
    seen = set()
    for item in items:
        day = date.fromisoformat(item["date"])
        name = item["name"].strip()
        if day.year != year or not name:
            raise ValueError("Data ou nome de feriado inválido.")
        if day in seen:
            continue
        seen.add(day)
        upsert_event(ctx.db, f"brasilapi:{day}", "holiday", name,
                     datetime(day.year, day.month, day.day, 12, tzinfo=UTC), source="BrasilAPI",
                     url=url, entity_id="pais:BR", properties={"data": str(day), "tipo": item.get("type")})
    if not seen:
        raise ValueError("Calendário vazio.")
    return {"ano": year, "feriados": len(seen)}


def siconfi(ctx: IngestContext, params: dict[str, Any]) -> dict:
    # Usa somente códigos públicos e UFs. Nunca segue links vindos da resposta.
    states = {uf for uf, *_ in UFS}
    municipalities = {}
    offset = 0
    for _ in range(100):
        page = ctx.get_json(SICONFI, params={"limit": 1000, "offset": offset})
        items = page["items"]
        for row in items:
            uf = str(row["uf"]).upper()
            code = str(row["cod_ibge"])
            if row["esfera"] == "M" and uf in states and len(code) == 7 and code.isdigit():
                municipalities[code] = uf
        if not page.get("hasMore"):
            break
        if not items:
            raise ValueError("Página incompleta do Siconfi.")
        offset += len(items)
    else:
        raise ValueError("Limite de páginas do Siconfi atingido.")
    if not municipalities:
        raise ValueError("Nenhum município identificado no cadastro do Siconfi.")
    ctx.db.info["source_url"] = SICONFI
    day = utcnow().date()
    counts = Counter(municipalities.values())
    rows = [(f"uf:{uf}", day, count) for uf, count in sorted(counts.items())]
    rows.append(("pais:BR", day, len(municipalities)))
    key = "tesouro.municipios_siconfi"
    ensure_indicator(ctx.db, key, "Municípios cadastrados no Siconfi", unit="municípios",
                     source="Tesouro Nacional", frequency="por coleta")
    return {"municipios": len(municipalities), "observacoes": upsert_observations(ctx.db, key, rows)}
