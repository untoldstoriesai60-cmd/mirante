"""Fontes em tempo real e geoespaciais: tráfego aéreo (OpenSky), navios (AISStream), satélites (CelesTrak),
alertas de desmatamento (DETER) e camadas de terras indígenas e unidades de conservação (TerraBrasilis)."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..config import get_settings
from ..platform_models import Track
from ..services import cop, environment, geo, identity, orbits
from ..services.store import upsert_entity, upsert_event
from .base import IngestContext

BRASIL = {"lamin": -34.0, "lomin": -74.0, "lamax": 6.0, "lomax": -28.0}
OPENSKY = "https://opensky-network.org/api/states/all"
OPENSKY_TOKEN = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
CELESTRAK = "https://celestrak.org/NORAD/elements/gp.php"
AISSTREAM = "wss://stream.aisstream.io/v0/stream"
TERRABRASILIS = "https://terrabrasilis.dpi.inpe.br/geoserver/ows"
DETER_LAYERS = {"amazonia": "deter-amz:deter_amz", "cerrado": "deter-cerrado-nb:deter_cerrado"}
REFERENCE_LAYERS = {
    ("terras_indigenas", "amazonia_legal"): "prodes-legal-amz:indigenous_area_legal_amazon",
    ("terras_indigenas", "cerrado"): "prodes-cerrado-nb:indigenous_area_cerrado_biome",
    ("terras_indigenas", "mata_atlantica"): "prodes-mata-atlantica-nb:indigenous_area_mata_atlantica_biome",
    ("terras_indigenas", "caatinga"): "prodes-caatinga-nb:indigenous_area_caatinga_biome",
    ("terras_indigenas", "pantanal"): "prodes-pantanal-nb:indigenous_area_pantanal_biome",
    ("terras_indigenas", "pampa"): "prodes-pampa-nb:indigenous_area_pampa_biome",
    ("unidades_conservacao", "amazonia_legal"): "prodes-legal-amz:conservation_units_legal_amazon",
    ("unidades_conservacao", "cerrado"): "prodes-cerrado-nb:conservation_units_cerrado_biome",
    ("unidades_conservacao", "mata_atlantica"): "prodes-mata-atlantica-nb:conservation_units_mata_atlantica_biome",
    ("unidades_conservacao", "caatinga"): "prodes-caatinga-nb:conservation_units_caatinga_biome",
    ("unidades_conservacao", "pantanal"): "prodes-pantanal-nb:conservation_units_pantanal_biome",
    ("unidades_conservacao", "pampa"): "prodes-pampa-nb:conservation_units_pampa_biome",
}
MS_TO_KMH = 3.6


def _bbox(params: dict[str, Any]) -> dict[str, float]:
    raw = str(params.get("bbox") or "").strip()
    if not raw:
        return BRASIL
    try:
        w, s, e, n = (float(x) for x in raw.split(","))
    except ValueError as exc:
        raise ValueError("bbox deve ser oeste,sul,leste,norte") from exc
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("bbox fora dos limites")
    return {"lamin": s, "lomin": w, "lamax": n, "lomax": e}


# --------------------------------------------------------------------------- OpenSky
def _opensky_headers(ctx: IngestContext) -> dict[str, str]:
    s = get_settings()
    if not s.opensky_client_id:
        return {}
    r = ctx.http.post(OPENSKY_TOKEN, data={"grant_type": "client_credentials", "client_id": s.opensky_client_id,
                                           "client_secret": s.opensky_client_secret.get_secret_value()})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def opensky_estados(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Vetores de estado ADS-B/Mode S. Sem conta, a OpenSky limita as consultas diárias."""
    box = _bbox(params)
    data = ctx.get_json(OPENSKY, params=box, headers=_opensky_headers(ctx), backoff=5)
    items = []
    for s in (data or {}).get("states") or []:
        if s[5] is None or s[6] is None:
            continue
        t = s[3] or s[4] or data.get("time")
        callsign = (s[1] or "").strip()
        items.append({
            "id": f"aeronave:{s[0]}", "kind": "aeronave", "t": datetime.fromtimestamp(t, UTC),
            "label": callsign or s[0].upper(), "lat": s[6], "lon": s[5],
            "alt": s[13] if s[13] is not None else s[7],
            "speed": round(s[9] * MS_TO_KMH, 1) if s[9] is not None else None, "heading": s[10],
            "static": {"icao24": s[0], "pais_origem": s[2]},
            "live": {"callsign": callsign, "no_solo": s[8], "taxa_vertical": s[11], "squawk": s[14],
                     "categoria": s[17] if len(s) > 17 else None},
        })
    out = cop.observe_many(ctx.db, items, source="OpenSky", commit=False)
    return {"aeronaves": len(items), **out}


# --------------------------------------------------------------------------- CelesTrak
def celestrak_satelites(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Elementos GP (formato OMM) dos satélites de interesse; a posição é propagada com SGP4.

    `catnr` lista números NORAD; `nomes` pede famílias pelo nome (ex.: "SENTINEL-1, SENTINEL-2" traz todos os
    satélites em órbita dessas séries, inclusive os lançados depois deste catálogo).
    """
    raw = str(params.get("catnr") or "").strip()
    names = [x.strip().upper() for x in str(params.get("nomes") or "").split(",") if x.strip()]
    catnrs = [int(x) for x in re.split(r"[,\s]+", raw) if x] if raw else ([] if names else list(orbits.CATALOG))
    if len(catnrs) + len(names) > 60:
        raise ValueError("Use até 60 satélites ou nomes por coleta.")
    records: dict[int, dict[str, Any]] = {}
    queries = [{"CATNR": n} for n in catnrs] + [{"NAME": name} for name in names]
    for i, q in enumerate(queries):
        if i:
            time.sleep(float(params.get("pausa", 1.0)))
        rows = ctx.get_json(CELESTRAK, params={**q, "FORMAT": "json"}, backoff=5)
        if not rows:
            ctx.note(f"{next(iter(q.values()))}: sem elementos")
            continue
        for rec in rows if "NAME" in q else rows[:1]:
            records[int(rec.get("NORAD_CAT_ID") or q.get("CATNR"))] = rec
    if len(records) > 120:
        raise ValueError("A busca por nome trouxe satélites demais. Use um nome mais específico.")
    updated = []
    for n, rec in records.items():
        info = orbits.describe(n, rec.get("OBJECT_NAME", str(n)))
        orbits.satrec(rec)  # valida os elementos antes de gravar
        tid = f"satelite:{n}"
        tr = ctx.db.get(Track, tid)
        if tr is None:
            tr = Track(id=tid, kind="satelite", label=info["nome"], source="CelesTrak", live={}, markings=[])
            ctx.db.add(tr)
        tr.label, tr.static = info["nome"], {**info, "norad": n, "omm": rec, "cospar": rec.get("OBJECT_ID")}
        tr.last_t = cop.parse_time(rec["EPOCH"] + ("" if "+" in rec["EPOCH"] else "+00:00"))
        upsert_entity(ctx.db, tid, "satelite", info["nome"], source="CelesTrak", properties={
            "norad": n, "cospar": rec.get("OBJECT_ID"), "operador": info.get("operador"), "sensor": info.get("sensor"),
            "faixa_km": info.get("faixa_km"), "inclinacao": rec.get("INCLINATION"),
            "periodo_min": round(1440 / float(rec["MEAN_MOTION"]), 1) if rec.get("MEAN_MOTION") else None})
        tr.entity_id = tid
        ctx.db.flush()
        identity.attach(ctx.db, tid, "norad", n, "CelesTrak")
        updated.append(n)
    return {"satelites": len(updated)}


# --------------------------------------------------------------------------- AISStream
def _ais_time(value: str | None) -> datetime:
    if not value:
        return cop.now()
    m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})(\.\d+)?", value)
    if not m:
        return cop.now()
    return datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}{(m.group(3) or '')[:7]}+00:00")


def ais_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Converte mensagens do AISStream em observações; dados estáticos acompanham a próxima posição."""
    statics: dict[str, dict[str, Any]] = {}
    items = []
    for msg in messages:
        meta = msg.get("MetaData") or {}
        mmsi = str(meta.get("MMSI") or "")
        if not re.fullmatch(r"\d{9}", mmsi):
            continue
        body = msg.get("Message") or {}
        if msg.get("MessageType") == "ShipStaticData":
            st = body.get("ShipStaticData") or {}
            statics[mmsi] = {k: v for k, v in {
                "mmsi": mmsi, "nome": (st.get("Name") or meta.get("ShipName") or "").strip(),
                "indicativo": (st.get("CallSign") or "").strip(), "imo": st.get("ImoNumber") or None,
                "tipo_ais": st.get("Type"), "destino": (st.get("Destination") or "").strip()}.items() if v}
            continue
        pr = body.get("PositionReport") or body.get("StandardClassBPositionReport")
        if not pr:
            continue
        lat, lon = pr.get("Latitude", meta.get("latitude")), pr.get("Longitude", meta.get("longitude"))
        if lat is None or lon is None or abs(lat) > 90 or abs(lon) > 180:
            continue
        sog = pr.get("Sog")
        heading = pr.get("TrueHeading")
        items.append({
            "id": f"embarcacao:{mmsi}", "kind": "embarcacao", "t": _ais_time(meta.get("time_utc")),
            "label": (meta.get("ShipName") or "").strip() or f"MMSI {mmsi}", "lat": lat, "lon": lon,
            "speed": round(sog * 1.852, 1) if isinstance(sog, int | float) and sog < 102.3 else None,
            "heading": heading if isinstance(heading, int | float) and heading < 360 else pr.get("Cog"),
            "static": {"mmsi": mmsi, **statics.get(mmsi, {})},
            "live": {"status_navegacao": pr.get("NavigationalStatus"), "rumo_fundo": pr.get("Cog")},
        })
    return items


def aisstream(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Escuta o AISStream por alguns segundos (chave gratuita) e grava as posições recebidas."""
    key = get_settings().aisstream_key.get_secret_value()
    if not key:
        raise ValueError("Configure MIRANTE_AISSTREAM_KEY para receber posições AIS.")
    seconds = int(params.get("segundos") or 30)
    if not 5 <= seconds <= 120:
        raise ValueError("Escute entre 5 e 120 segundos.")
    box = _bbox(params)
    from websockets.sync.client import connect

    messages: list[dict[str, Any]] = []
    deadline = time.monotonic() + seconds
    with connect(AISSTREAM, open_timeout=20) as ws:
        ws.send(json.dumps({"APIKey": key, "BoundingBoxes": [[[box["lamin"], box["lomin"]], [box["lamax"], box["lomax"]]]],
                            "FilterMessageTypes": ["PositionReport", "StandardClassBPositionReport",
                                                   "ShipStaticData"]}))
        while time.monotonic() < deadline and len(messages) < 50000:
            try:
                raw = ws.recv(timeout=max(0.1, deadline - time.monotonic()))
            except TimeoutError:
                break
            try:
                messages.append(json.loads(raw))
            except ValueError:
                continue
    ctx.db.info["source_url"] = AISSTREAM
    items = ais_messages(messages)
    out = cop.observe_many(ctx.db, items, source="AISStream", commit=False)
    return {"mensagens": len(messages), "posicoes": len(items), **out}


# --------------------------------------------------------------------------- TerraBrasilis
def _wfs(ctx: IngestContext, layer: str, *, cql: str | None = None, count: int = 2000,
         start: int = 0) -> dict[str, Any]:
    params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeName": layer,
              "outputFormat": "application/json", "count": count, "startIndex": start, "srsName": "EPSG:4326"}
    if cql:
        params["CQL_FILTER"] = cql
    return ctx.get_json(TERRABRASILIS, params=params, backoff=10)


def deter(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Alertas DETER (INPE) dos últimos dias, com polígono simplificado e cruzamento com TIs, UCs e áreas."""
    bioma = str(params.get("bioma") or "amazonia")
    if bioma not in DETER_LAYERS:
        raise ValueError("Bioma deve ser amazonia ou cerrado")
    days = int(params.get("dias") or 7)
    if not 1 <= days <= 60:
        raise ValueError("Use de 1 a 60 dias.")
    start = (date.today() - timedelta(days=days)).isoformat()
    uf = str(params.get("uf") or "").upper()
    cql = f"view_date >= '{start}'" + (f" AND uf = '{uf}'" if re.fullmatch(r"[A-Z]{2}", uf) else "")
    count = n = 0
    while True:
        data = _wfs(ctx, DETER_LAYERS[bioma], cql=cql, count=1000, start=count)
        feats = data.get("features") or []
        for f in feats:
            p = f.get("properties") or {}
            gid = p.get("gid") or f.get("id")
            if not f.get("geometry") or not gid or not p.get("view_date"):
                continue
            try:
                shape = geo.simplify_geometry(f["geometry"], 0.03)
            except (ValueError, KeyError, TypeError):
                continue
            lat, lon = geo.centroid(shape)
            area = p.get("areatotalkm") or p.get("areamunkm")
            classe = str(p.get("classname") or "ALERTA")
            when = datetime.fromisoformat(p["view_date"][:10]).replace(hour=12, tzinfo=UTC)
            upsert_event(ctx.db, f"deter:{bioma}:{gid}", "deter",
                         f"DETER · {classe.replace('_', ' ').title()} · {str(p.get('municipality') or '').title()}/"
                         f"{p.get('uf') or ''}", when, source="INPE/DETER", lat=lat, lon=lon,
                         magnitude=float(area) if area else None,
                         url="https://terrabrasilis.dpi.inpe.br/app/map/alerts", properties={
                             "classe": classe, "area_km2": float(area) if area else None,
                             "municipio": p.get("municipality"), "municipio_ibge": p.get("mun_geocod"),
                             "uf": p.get("uf"), "uc": p.get("uc"), "satelite": p.get("satellite"),
                             "sensor": p.get("sensor"), "bioma": bioma, "geometry": shape})
            n += 1
        count += len(feats)
        if len(feats) < 1000 or count >= int(params.get("max", 5000)):
            break
        time.sleep(1)
    ctx.db.flush()
    cross = environment.cross_events(ctx.db, since=datetime.fromisoformat(start).replace(tzinfo=UTC))
    return {"bioma": bioma, "desde": start, "alertas_deter": n, **{f"cruzamento_{k}": v for k, v in cross.items()}}


def camadas_referencia(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    """Polígonos oficiais de terras indígenas (FUNAI) e unidades de conservação (CNUC) publicados no TerraBrasilis."""
    layer = str(params.get("camada") or "terras_indigenas")
    region = str(params.get("regiao") or "amazonia_legal")
    key = REFERENCE_LAYERS.get((layer, region))
    if key is None:
        raise ValueError("Camada ou região inválida")
    features, start = [], 0
    while True:
        data = _wfs(ctx, key, count=500, start=start)
        feats = data.get("features") or []
        features += feats
        start += len(feats)
        if len(feats) < 500 or start >= 5000:
            break
        time.sleep(1)
    out = environment.reference_layer(ctx.db, layer, features, source=f"TerraBrasilis ({key})",
                                      tolerance_km=float(params.get("tolerancia_km") or 0.3))
    cross = environment.cross_events(ctx.db, since=cop.now() - timedelta(days=30))
    return {"camada": layer, "regiao": region, **out, **{f"cruzamento_{k}": v for k, v in cross.items()}}

