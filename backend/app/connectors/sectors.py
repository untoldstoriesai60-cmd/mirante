"""Séries públicas do IBGE. Não substituir dados ausentes por zeros."""

import math
from datetime import date

from ..seed.base_data import UFS
from ..services.cities import city_code
from ..services.store import ensure_indicator, upsert_observations
from .base import IngestContext

IBGE = "https://servicodados.ibge.gov.br/api"
STATES = {str(code): uf for uf, code, *_ in UFS}
AMS = {
    "28163": ("unidades", "Estabelecimentos de saúde"),
    "28311": ("leitos", "Leitos para internação"),
    "28318": ("leitos_sus", "Leitos para internação pelo SUS"),
    "28309": ("tomografos", "Tomógrafos"),
}


def _collect(ctx: IngestContext, params: dict, *, industrial: bool):
    size, default = (6, "202601") if industrial else (4, "2024")
    period = str(params.get("periodo") or default)
    if not (len(period) == size and period.isascii() and period.isdecimal()):
        raise ValueError("Confira o período solicitado.")
    day = date(int(period[:4]), int(period[4:] or 1), 1)
    table, var, klass, category = (
        ("8888", "12606", "544", "129314") if industrial else ("1612", "214", "81", "2713")
    )
    url = f"{IBGE}/v3/agregados/{table}/periodos/{period}/variaveis/{var}"
    response = ctx.get_json(url, params={"localidades": "N3[all]", "classificacao": f"{klass}[{category}]"})
    if not response or len(response) != 1 or response[0]["id"] != var:
        raise ValueError("Série indisponível no IBGE para o período solicitado.")
    (result,) = response[0]["resultados"]
    (group,) = result["classificacoes"]
    if group["id"] != klass or category not in group["categoria"]:
        raise ValueError("Classificação divergente no IBGE.")
    points = []
    seen = set()
    for row in result["series"]:
        code = row["localidade"]["id"]
        if code not in STATES or code in seen:
            raise ValueError("UF inválida ou repetida no IBGE.")
        seen.add(code)
        raw = row["serie"][period]
        if raw in ("..", "...", "X", None):
            continue
        value = 0 if raw == "-" else float(raw)
        if not math.isfinite(value) or value < 0:
            raise ValueError("Valor inválido no IBGE.")
        points.append(("uf:" + STATES[code], day, value))
    if not points or (not industrial and len(seen) != 27):
        raise ValueError("Dados ausentes ou incompletos no IBGE.")
    key, label, unit, freq = (
        ("ibge.pim", "Produção industrial geral · base 2022 = 100", "índice", "mensal")
        if industrial
        else ("ibge.soja", "Produção de soja em grão", "t", "anual")
    )
    ensure_indicator(
        ctx.db,
        key,
        label,
        unit=unit,
        source="IBGE",
        frequency=freq,
        description=f"SIDRA · tabela {table}, variável {var}.",
    )
    return {"periodo": period, "observacoes": upsert_observations(ctx.db, key, points), "indicador": key}


def soy(ctx, params):
    return _collect(ctx, params, industrial=False)


def industry(ctx, params):
    return _collect(ctx, params, industrial=True)


def ams(ctx, params):
    code = str(params.get("municipio") or "").strip()
    targets = [city_code(code)] if code else list(STATES)
    url = f"{IBGE}/v1/pesquisas/32/indicadores/{'|'.join(AMS)}/resultados/{'|'.join(targets)}"
    data = ctx.get_json(url)
    if not data or len(data) != len(AMS) or {str(d["id"]) for d in data} != set(AMS):
        raise ValueError("Resposta incompleta da AMS.")
    count = 0
    for item in data:
        suffix, label = AMS[str(item["id"])]
        key = "ams." + suffix
        points = []
        seen = set()
        for loc in item["res"]:
            region = loc["localidade"]
            if region not in targets or region in seen:
                raise ValueError("Localidade divergente na AMS.")
            seen.add(region)
            entity = "ams:" + region if code else "uf:" + STATES[region]
            for year in ("2005", "2009"):
                val = loc["res"].get(year)
                if val is not None and val not in ("...", "..", "X"):
                    number = 0 if val == "-" else int(val)
                    if number < 0:
                        raise ValueError("Contagem negativa na AMS.")
                    points.append((entity, date(int(year), 1, 1), number))
        if not points:
            raise ValueError("Sem dados para a localidade na AMS.")
        ensure_indicator(
            ctx.db,
            key,
            "AMS · " + label,
            unit="unidades",
            source="IBGE",
            frequency="histórica",
            description="Pesquisa de Assistência Médico-Sanitária. Contagem histórica, sem disponibilidade em tempo real.",
        )
        count += upsert_observations(ctx.db, key, points)
    return {"observacoes": count, "municipio": code[:6], "pesquisa": "AMS · 2005 e 2009"}
