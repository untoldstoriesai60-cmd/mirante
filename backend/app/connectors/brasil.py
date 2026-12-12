"""Conectores de fontes públicas brasileiras: IBGE, Banco Central, INPE e ANEEL."""

import csv
import math
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select

from ..models import Entity
from ..seed.base_data import UFS
from ..services.store import (
    ensure_indicator,
    normalize,
    upsert_entity,
    upsert_event,
    upsert_observations,
    upsert_relation,
)
from .base import IngestContext, br_float

IBGE = "https://servicodados.ibge.gov.br/api"
UF_BY_CODE = {cod: sigla for sigla, cod, *_ in UFS}
UF_BY_NAME = {normalize(nome).upper(): sigla for sigla, _c, nome, *_ in UFS}


# --------------------------------------------------------------------------- IBGE
def ibge_municipios(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    uf = (params.get("uf") or "").upper().strip()
    url = f"{IBGE}/v1/localidades/estados/{uf}/municipios" if uf else f"{IBGE}/v1/localidades/municipios"
    data = ctx.get_json(url)
    n = 0
    for m in data:
        uf_info = None
        micro = m.get("microrregiao") or {}
        if micro:
            uf_info = micro.get("mesorregiao", {}).get("UF")
        if not uf_info:
            uf_info = ((m.get("regiao-imediata") or {}).get("regiao-intermediaria") or {}).get("UF")
        sigla = (uf_info or {}).get("sigla", "")
        upsert_entity(
            ctx.db, f"municipio:{m['id']}", "municipio", m["nome"],
            description=f"Município de {m['nome']} ({sigla})",
            properties={"codigo_ibge": m["id"], "uf": sigla, "microrregiao": micro.get("nome", "")},
            tags=[sigla] if sigla else [], source="ibge",
        )
        n += 1
        if n % 500 == 0:
            ctx.db.flush()
    ctx.db.flush()
    for m in data:
        uf_info = ((m.get("microrregiao") or {}).get("mesorregiao") or {}).get("UF") or (
            ((m.get("regiao-imediata") or {}).get("regiao-intermediaria") or {}).get("UF") or {}
        )
        if uf_info.get("sigla"):
            upsert_relation(ctx.db, f"municipio:{m['id']}", f"uf:{uf_info['sigla']}", "pertence_a", source="ibge")
    ctx.note(f"{n} municípios carregados")
    return {"municipios": n}


def ibge_populacao(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Estimativa de população residente (agregado 6579, variável 9324)."""
    ensure_indicator(ctx.db, "ibge.populacao", "População residente estimada", unit="pessoas",
                     source="IBGE", frequency="anual")
    url = f"{IBGE}/v3/agregados/6579/periodos/-6/variaveis/9324"
    data = ctx.get_json(url, params={"localidades": "N3[all]|N1[all]"})
    rows = []
    latest: dict[str, tuple[int, float]] = {}
    for res in data[0]["resultados"]:
        for serie in res["series"]:
            loc = serie["localidade"]
            if loc["nivel"]["id"] == "N1":
                ent_id = "pais:BR"
            else:
                ent_id = f"uf:{UF_BY_CODE.get(int(loc['id']), loc['id'])}"
            for ano, val in serie["serie"].items():
                v = br_float(val)
                if v is None:
                    continue
                rows.append((ent_id, date(int(ano), 7, 1), v))
                if ent_id not in latest or int(ano) > latest[ent_id][0]:
                    latest[ent_id] = (int(ano), v)
    n = upsert_observations(ctx.db, "ibge.populacao", rows)
    for ent_id, (ano, v) in latest.items():
        ent = ctx.db.get(Entity, ent_id)
        if ent:
            ent.properties = {**ent.properties, "populacao": v, "populacao_ano": ano}
    return {"observacoes": n}


# --------------------------------------------------------------------------- Banco Central (SGS)
BCB_SERIES = {
    432: ("bcb.selic", "Meta Selic", "% a.a.", "diária"),
    433: ("bcb.ipca", "IPCA — variação mensal", "%", "mensal"),
    13522: ("bcb.ipca_12m", "IPCA — acumulado 12 meses", "%", "mensal"),
    1: ("bcb.dolar", "Dólar comercial (venda)", "R$", "diária"),
    24363: ("bcb.ibc_br", "IBC-Br (índice de atividade econômica)", "índice", "mensal"),
}


def bcb_sgs(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    anos = min(int(params.get("anos", 5)), 10)
    codes = [int(c) for c in str(params.get("series", "")).split(",") if c.strip()] or list(BCB_SERIES)
    fim = date.today()
    ini = fim - timedelta(days=365 * anos)
    stats = {}
    for code in codes:
        key, label, unit, freq = BCB_SERIES.get(code, (f"bcb.sgs_{code}", f"SGS {code}", "", ""))
        ensure_indicator(ctx.db, key, label, unit=unit, source="Banco Central do Brasil (SGS)", frequency=freq,
                         description=f"Série SGS {code}")
        url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
        data = ctx.get_json(url, params={"formato": "json", "dataInicial": ini.strftime("%d/%m/%Y"),
                                         "dataFinal": fim.strftime("%d/%m/%Y")})
        rows = [
            ("pais:BR", datetime.strptime(r["data"], "%d/%m/%Y").date(), br_float(r["valor"]))
            for r in data
        ]
        stats[key] = upsert_observations(ctx.db, key, rows)
    return stats


# --------------------------------------------------------------------------- INPE Queimadas
INPE_URL = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/focos_diario_br_{d}.csv"


INPE_MONTH = "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/Brasil/focos_mensal_br_{m}.csv"


def _inpe_sources(ctx: IngestContext, end: date, days: int, historical: bool):
    months = {}
    covered = 0
    # Só a coleta automática pode compensar um dia ainda indisponível com o dia anterior.
    for delta in range(days if historical else days + 1):
        day = end - timedelta(days=delta)
        url = INPE_URL.format(d=day.strftime("%Y%m%d"))
        with ctx.http.stream("GET", url) as resp:
            if resp.status_code == 404:
                if historical:
                    months.setdefault(day.strftime("%Y%m"), []).append(day)
                continue
            resp.raise_for_status()
            yield url, [day], resp.iter_lines(), False
        covered += 1
        if covered == days:
            return
    for month, dates in months.items():
        url = INPE_MONTH.format(m=month)
        with ctx.http.stream("GET", url, timeout=60) as resp:
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            yield url, dates, resp.iter_lines(), True


def inpe_queimadas(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    dias = max(1, min(int(params.get("dias", 2)), 10))
    ensure_indicator(ctx.db, "inpe.focos", "Focos de calor (satélites INPE)", unit="focos", source="INPE",
                     frequency="diária")
    hoje = datetime.now(UTC).date()
    if params.get("data_fim"):
        hoje = date.fromisoformat(str(params["data_fim"]))
        if hoje > datetime.now(UTC).date():
            raise ValueError("A data final deve ser hoje ou anterior.")
    total, dias_ok, mensal = 0, [], []
    historical = bool(params.get("data_fim"))
    for url, dates, lines, monthly in _inpe_sources(ctx, hoje, dias, historical):
        ctx.db.info["source_url"] = url
        reader = csv.DictReader(line.lstrip("\ufeff") for line in lines)
        if not {"id", "lat", "lon", "data_hora_gmt"}.issubset(reader.fieldnames or []):
            raise ValueError(f"CSV do INPE inválido em {dates[0]}")
        selected = {d.isoformat(): d for d in dates}
        seen = set()
        counts = {d: {} for d in dates}
        for row in reader:
            stamp = row["data_hora_gmt"].strip()
            d = selected.get(stamp[:10])
            if d is None:
                if monthly:
                    continue
                raise ValueError("Data divergente no arquivo diário do INPE.")
            por_uf = counts[d]
            lat, lon = br_float(row.get("lat")), br_float(row.get("lon"))
            if lat is None or lon is None or not row["id"].strip():
                raise ValueError(f"Registro do INPE sem coordenadas ou identificador em {d}")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError(f"Coordenadas do INPE fora dos limites em {d}")
            if row["id"].strip() in seen:
                continue
            seen.add(row["id"].strip())
            sigla = UF_BY_NAME.get(normalize(row.get("estado", "")).upper())
            por_uf[sigla or "??"] = por_uf.get(sigla or "??", 0) + 1
            when = datetime.strptime(row["data_hora_gmt"].strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
            upsert_event(
                ctx.db, f"inpe:{row['id'].strip()}", "fire",
                f"Foco de calor — {row.get('municipio', '').title()}/{sigla or row.get('estado', '')}",
                when, source="INPE", url=url, lat=lat, lon=lon, magnitude=br_float(row.get("frp")),
                entity_id=f"uf:{sigla}" if sigla else None,
                properties={
                    "satelite": row.get("satelite"), "bioma": row.get("bioma"),
                    "municipio": row.get("municipio"), "risco_fogo": br_float(row.get("risco_fogo")),
                    "dias_sem_chuva": br_float(row.get("numero_dias_sem_chuva")),
                    "precipitacao": br_float(row.get("precipitacao")),
                },
            )
            total += 1
            if total % 500 == 0:
                ctx.db.flush()
        for d, por_uf in counts.items():
            if monthly:
                if not por_uf:
                    continue
                mensal.append(d.isoformat())
            upsert_observations(ctx.db, "inpe.focos",
                                [(f"uf:{s}", d, float(c)) for s, c in por_uf.items() if s != "??"]
                                + [("pais:BR", d, float(sum(por_uf.values())))])
            dias_ok.append(d.isoformat())
            ctx.db.flush()
    if not dias_ok:
        raise ValueError("Nenhum arquivo do INPE disponível para o período solicitado.")
    dias_ok.sort(reverse=True)
    ctx.note(f"Dias processados: {', '.join(dias_ok)}")
    if mensal:
        ctx.note(f"Recuperados do arquivo mensal: {', '.join(mensal)}")
    missing = [(hoje - timedelta(days=i)).isoformat() for i in range(dias)] if historical else []
    missing = [day for day in missing if day not in dias_ok]
    if missing:
        ctx.note(f"Dias sem cobertura: {', '.join(missing)}")
    return {"focos": total, "dias": dias_ok, "mensal": mensal, "sem_cobertura": missing}


# --------------------------------------------------------------------------- ANEEL SIGA
ANEEL_RESOURCE = "11ec447d-698d-4ab8-977f-b424d5deee6a"  # siga-empreendimentos-geracao.csv


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def aneel_usinas(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    tipos = [t.strip().upper() for t in str(params.get("tipos", "UHE,UTN,EOL,UFV,UTE")).split(",") if t.strip()]
    min_mw = float(params.get("min_mw", 300))
    assets = list(ctx.db.scalars(select(Entity).where(Entity.type_key == "usina")))
    by_ceg = {e.properties["ceg"]: e.id for e in assets if e.properties.get("ceg")}
    seeds = [e for e in assets if e.source == "seed:mirante" and not e.properties.get("ceg")]
    n = 0
    for tipo in tipos:
        offset = 0
        while True:
            records = ctx.get_json(
                "https://dadosabertos.aneel.gov.br/api/3/action/datastore_search",
                params={"resource_id": ANEEL_RESOURCE, "limit": 1000, "offset": offset,
                        "filters": f'{{"SigTipoGeracao":"{tipo}","DscFaseUsina":"Operação"}}'},
            )["result"]["records"]
            for r in records:
                kw = br_float(r.get("MdaPotenciaOutorgadaKw")) or 0
                mw = kw / 1000
                lat, lon = br_float(r.get("NumCoordNEmpreendimento")), br_float(r.get("NumCoordEEmpreendimento"))
                if mw < min_mw or lat is None or lon is None:
                    continue
                uf = r.get("SigUFPrincipal") or ""
                ceg = r["CodCEG"]
                ent_id = by_ceg.get(ceg)
                if not ent_id:
                    ent_id = f"usina:aneel:{ceg}"
                    for s in seeds:
                        if (s.lat is not None and s.lon is not None and s.properties.get("tipo") == tipo
                                and _haversine_km(s.lat, s.lon, lat, lon) < 15):
                            ent_id = s.id
                            seeds.remove(s)
                            break
                    by_ceg[ceg] = ent_id
                upsert_entity(
                    ctx.db, ent_id, "usina", r.get("NomEmpreendimento", "").strip() or r["CodCEG"],
                    description=f"{tipo} {r.get('NomEmpreendimento', '')} — {r.get('DscMuninicpios', '')}",
                    properties={
                        "tipo": tipo, "potencia_mw": round(mw, 1), "fonte": r.get("DscFonteCombustivel"),
                        "fase": r.get("DscFaseUsina"), "uf": uf, "ceg": ceg,
                        "data_referencia": r.get("DatGeracaoConjuntoDados"),
                        "proprietarios": r.get("DscPropriRegimePariticipacao"),
                        "municipios": r.get("DscMuninicpios"), "entrada_operacao": r.get("DatEntradaOperacao"),
                    },
                    tags=["energia", tipo.lower()], lat=lat, lon=lon,
                    source="aneel",
                )
                ctx.db.flush()
                if uf and ctx.db.get(Entity, f"uf:{uf}"):
                    upsert_relation(ctx.db, ent_id, f"uf:{uf}", "localizado_em", source="aneel")
                if ctx.db.get(Entity, "orgao:ANEEL"):
                    upsert_relation(ctx.db, "orgao:ANEEL", ent_id, "regula", source="aneel")
                n += 1
            if len(records) < 1000:
                break
            offset += 1000
    return {"usinas": n, "potencia_minima_mw": min_mw, "tipos": tipos}
