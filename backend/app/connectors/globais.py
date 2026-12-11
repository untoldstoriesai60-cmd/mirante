"""Conectores de fontes abertas internacionais: USGS, NASA EONET, GDELT, Banco Mundial, Open-Meteo, OSM."""

import hashlib
from datetime import UTC, date, datetime
from typing import Any

from ..seed.base_data import UFS
from ..services.store import ensure_indicator, upsert_entity, upsert_event, upsert_observations
from .base import IngestContext


def _ts(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


# --------------------------------------------------------------------------- USGS
def usgs_terremotos(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    feed = params.get("feed", "4.5_month")
    if feed not in {"significant_month", "4.5_week", "4.5_month", "2.5_week", "2.5_day", "all_day"}:
        raise ValueError("feed inválido")
    url = f"https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/{feed}.geojson"
    data = ctx.get_json(url)
    n = 0
    for f in data.get("features", []):
        p, coords = f["properties"], f["geometry"]["coordinates"]
        upsert_event(
            ctx.db, f"usgs:{f['id']}", "earthquake", p.get("title") or p.get("place") or f["id"],
            _ts(p["time"]), source="USGS", lat=coords[1], lon=coords[0], magnitude=p.get("mag"),
            url=p.get("url"),
            properties={"profundidade_km": coords[2] if len(coords) > 2 else None, "tsunami": p.get("tsunami"),
                        "alerta": p.get("alert"), "local": p.get("place")},
        )
        n += 1
    return {"terremotos": n, "feed": feed}


# --------------------------------------------------------------------------- NASA EONET
def nasa_eonet(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    dias = int(params.get("dias", 30))
    data = ctx.get_json("https://eonet.gsfc.nasa.gov/api/v3/events", params={"status": "open", "days": dias})
    n = 0
    for ev in data.get("events", []):
        geoms = ev.get("geometry") or []
        if not geoms:
            continue
        g = geoms[-1]
        coords = g.get("coordinates")
        if g.get("type") == "Point":
            lon, lat = coords[0], coords[1]
        else:  # polígono: usa o primeiro vértice como referência
            ring = coords[0] if coords and isinstance(coords[0][0], list) else coords
            lon, lat = ring[0][0], ring[0][1]
        when = datetime.fromisoformat(g["date"].replace("Z", "+00:00"))
        cats = [c.get("title") for c in ev.get("categories", [])]
        upsert_event(
            ctx.db, f"eonet:{ev['id']}", "natural_event", ev["title"], when, source="NASA EONET",
            lat=lat, lon=lon, magnitude=g.get("magnitudeValue"), url=ev.get("link"),
            properties={"categorias": cats, "unidade_magnitude": g.get("magnitudeUnit"),
                        "fontes": [s.get("url") for s in ev.get("sources", [])]},
        )
        n += 1
    return {"eventos": n}


# --------------------------------------------------------------------------- GDELT
def gdelt_noticias(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    query = params.get("query", "(Brasil OR Brazil) sourcelang:portuguese")
    # GDELT pede no máximo 1 requisição a cada 5 s por IP; get_json repete com espera em caso de 429
    data = ctx.get_json(
        "https://api.gdeltproject.org/api/v2/doc/doc", backoff=6.0,
        params={"query": query, "mode": "artlist", "format": "json", "maxrecords": int(params.get("max", 75)),
                "timespan": params.get("periodo", "3d"), "sort": "datedesc"},
    )
    arts = data.get("articles", [])
    n = 0
    for a in arts:
        when = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        upsert_event(
            ctx.db, "gdelt:" + hashlib.sha1(a["url"].encode()).hexdigest()[:16], "news", a.get("title", "").strip(), when,
            source="GDELT", url=a["url"],
            properties={"dominio": a.get("domain"), "idioma": a.get("language"),
                        "pais_fonte": a.get("sourcecountry"), "imagem": a.get("socialimage")},
        )
        n += 1
    return {"noticias": n, "consulta": query}


# --------------------------------------------------------------------------- Banco Mundial
WB_INDICATORS = {
    "NY.GDP.MKTP.CD": ("wb.pib_usd", "PIB (US$ correntes)", "US$"),
    "NY.GDP.MKTP.KD.ZG": ("wb.pib_crescimento", "Crescimento do PIB", "% a.a."),
    "FP.CPI.TOTL.ZG": ("wb.inflacao", "Inflação, preços ao consumidor", "% a.a."),
    "SL.UEM.TOTL.ZS": ("wb.desemprego", "Desemprego (estimativa OIT, % da força de trabalho)", "%"),
    "NE.EXP.GNFS.ZS": ("wb.exportacoes_pib", "Exportações de bens e serviços", "% do PIB"),
    "EG.ELC.RNEW.ZS": ("wb.eletricidade_renovavel", "Eletricidade de fontes renováveis", "% do total"),
}


def worldbank(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    pais = params.get("pais", "BRA")
    stats = {}
    for code, (key, label, unit) in WB_INDICATORS.items():
        ensure_indicator(ctx.db, key, label, unit=unit, source="Banco Mundial", frequency="anual",
                         description=f"World Development Indicators — {code}")
        data = ctx.get_json(f"https://api.worldbank.org/v2/country/{pais}/indicator/{code}",
                            params={"format": "json", "per_page": 100, "date": "1990:2100"})
        rows = [("pais:BR", date(int(r["date"]), 1, 1), r["value"])
                for r in (data[1] if len(data) > 1 and data[1] else []) if r.get("value") is not None]
        stats[key] = upsert_observations(ctx.db, key, rows)
    return stats


# --------------------------------------------------------------------------- Open-Meteo
METEO_VARS = {
    "temperature_2m": ("meteo.temperatura", "Temperatura do ar (capitais)", "°C"),
    "relative_humidity_2m": ("meteo.umidade", "Umidade relativa (capitais)", "%"),
    "precipitation": ("meteo.precipitacao", "Precipitação (capitais)", "mm"),
    "wind_speed_10m": ("meteo.vento", "Velocidade do vento (capitais)", "km/h"),
}


def open_meteo(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    lats = ",".join(str(u[5]) for u in UFS)
    lons = ",".join(str(u[6]) for u in UFS)
    results = ctx.get_json("https://api.open-meteo.com/v1/forecast", params={
        "latitude": lats, "longitude": lons, "current": ",".join(METEO_VARS),
        "daily": "temperature_2m_max,precipitation_sum", "forecast_days": 7, "timezone": "America/Sao_Paulo",
    })
    if isinstance(results, dict):
        if results.get("error"):
            raise RuntimeError(f"Open-Meteo: {results.get('reason')}")
        results = [results]
    for key, label, unit in METEO_VARS.values():
        ensure_indicator(ctx.db, key, label, unit=unit, source="Open-Meteo", frequency="diária")
    today = date.today()
    per_var: dict[str, list] = {k: [] for k, *_ in METEO_VARS.values()}
    for uf, res in zip(UFS, results, strict=False):
        cur = res.get("current", {})
        ent_id = f"uf:{uf[0]}"
        for var, (key, *_r) in METEO_VARS.items():
            if cur.get(var) is not None:
                per_var[key].append((ent_id, today, cur[var]))
        daily = res.get("daily", {})
        upsert_entity(ctx.db, ent_id, "uf", uf[2], properties={
            "clima_atual": {k: cur.get(k) for k in METEO_VARS},
            "previsao_7d": {"datas": daily.get("time"), "tmax": daily.get("temperature_2m_max"),
                            "chuva_mm": daily.get("precipitation_sum")},
        }, source="seed:mirante")
    return {k: upsert_observations(ctx.db, k, v) for k, v in per_var.items()}


# --------------------------------------------------------------------------- OpenStreetMap (Overpass)
OVERPASS_QUERY = """
[out:json][timeout:90];
area["ISO3166-1"="BR"][admin_level=2]->.br;
nwr["aeroway"="aerodrome"]["iata"](area.br);
out center tags;
"""


def osm_aeroportos(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    endpoint = params.get("endpoint", "https://overpass-api.de/api/interpreter")
    resp = ctx.http.post(endpoint, data={"data": OVERPASS_QUERY})
    if resp.status_code == 429:
        raise RuntimeError("Overpass limitou as requisições (429); tente novamente em alguns minutos")
    data = resp.raise_for_status().json()
    n = 0
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        iata = tags.get("iata")
        if not (iata and lat and lon):
            continue
        upsert_entity(
            ctx.db, f"aeroporto:{iata}", "aeroporto", tags.get("name", iata),
            description=f"Aeroporto {tags.get('name', '')} ({iata})",
            properties={"iata": iata, "icao": tags.get("icao"), "operador": tags.get("operator")},
            lat=lat, lon=lon, tags=["logistica", "aviacao"], source="openstreetmap",
        )
        n += 1
    return {"aeroportos": n, "licenca": "ODbL © colaboradores do OpenStreetMap"}
