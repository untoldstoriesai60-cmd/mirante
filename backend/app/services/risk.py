"""Análise de riscos operacionais de ativos a partir de eventos observados (queimadas, sismos, eventos naturais, clima).

O modelo é deliberadamente simples e transparente: cada componente tem peso, raio e janela explícitos
e o resultado vem com a decomposição do score, para ser auditável e ajustável.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, Event


@dataclass
class RiskParams:
    raio_fogo_km: float = 50
    janela_fogo_dias: int = 7
    raio_sismo_km: float = 500
    janela_sismo_dias: int = 30
    raio_evento_km: float = 300
    janela_evento_dias: int = 30
    multiplicador_fogo: float = 1.0  # usado pelo Scenario Lab para estressar o cenário


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def fire_component(n_fires: float, frp_total: float, mult: float = 1.0) -> float:
    n, frp = n_fires * mult, frp_total * mult
    return min(40.0, 6 * math.log2(1 + n) + frp / 250) if n else 0.0


def level(score: float) -> str:
    return "baixo" if score < 20 else "moderado" if score < 45 else "alto" if score < 70 else "crítico"


class EventCache:
    def __init__(self, db: Session, p: RiskParams, now: datetime | None = None):
        now = now or datetime.now(UTC)

        def recent(kind: str, days: int) -> list[Event]:
            query = select(Event).where(Event.kind == kind, Event.occurred_at >= now - timedelta(days=days),
                                        Event.lat.is_not(None), Event.lon.is_not(None))
            return list(db.scalars(query.where(Event.occurred_at <= now)))

        self.fires = recent("fire", p.janela_fogo_dias)
        self.quakes = recent("earthquake", p.janela_sismo_dias)
        self.natural = recent("natural_event", p.janela_evento_dias)


def _near(events: list[Event], lat: float, lon: float, radius: float) -> list[tuple[Event, float]]:
    dlat = radius / 111.0
    dlon = radius / (111.0 * max(math.cos(math.radians(lat)), 0.1))
    out = []
    for e in events:
        if abs(e.lat - lat) > dlat or abs(e.lon - lon) > dlon:
            continue
        d = haversine_km(lat, lon, e.lat, e.lon)
        if d <= radius:
            out.append((e, d))
    return out


def score_entity(e: Entity, cache: EventCache, p: RiskParams, uf_weather: dict | None = None,
                 *, include_fires: bool = False) -> dict[str, Any]:
    if e.lat is None or e.lon is None:
        return {"id": e.id, "name": e.name, "type": e.type_key, "score": None, "nivel": "sem coordenadas"}
    if e.type_key == "uf":
        fires = [(f, 0.0) for f in cache.fires if f.entity_id == e.id]
    else:
        fires = _near(cache.fires, e.lat, e.lon, p.raio_fogo_km)
    frp_total = sum((f.magnitude or 0) for f, _ in fires)
    fogo = fire_component(len(fires), frp_total, p.multiplicador_fogo)

    quakes = _near(cache.quakes, e.lat, e.lon, p.raio_sismo_km)
    sismo = min(25.0, sum(max(0.0, (q.magnitude or 0) - 3.5) * 5 * (1 - d / p.raio_sismo_km) for q, d in quakes))

    nat = _near(cache.natural, e.lat, e.lon, p.raio_evento_km)
    natural = min(20.0, 7.0 * len(nat))

    clima = 0.0
    w = (uf_weather or {}).get("clima_atual") or {}
    if (w.get("precipitation") or 0) > 10:
        clima += 5
    if (w.get("wind_speed_10m") or 0) > 50:
        clima += 5
    if (w.get("temperature_2m") or 0) > 38:
        clima += 5
    if (w.get("relative_humidity_2m") or 100) < 20:
        clima += 5
    clima = min(15.0, clima)

    total = round(fogo + sismo + natural + clima, 1)
    has_data = bool(fires or quakes or nat or w)
    details = {}
    if include_fires:
        details["focos"] = [
            {"id": f.id, "title": f.title, "lat": f.lat, "lon": f.lon, "frp": f.magnitude,
             "dist_km": round(d, 2), "at": (f.occurred_at.replace(tzinfo=UTC)).isoformat(), "url": f.url}
            for f, d in sorted(fires, key=lambda pair: (pair[1], pair[0].id))
        ]
    return {
        "id": e.id, "name": e.name, "type": e.type_key, "lat": e.lat, "lon": e.lon,
        "score": total if has_data else None, "nivel": level(total) if has_data else "sem dados",
        "componentes": {"queimadas": round(fogo, 1), "sismos": round(sismo, 1),
                        "eventos_naturais": round(natural, 1), "clima": clima},
        "evidencias": {
            **details,
            "focos_proximos": len(fires),
            "frp_total": round(frp_total, 1),
            "sismos_proximos": [{"titulo": q.title, "mag": q.magnitude, "dist_km": round(d)} for q, d in quakes[:5]],
            "eventos_naturais": [{"titulo": n.title, "dist_km": round(d)} for n, d in nat[:5]],
        },
    }


def uf_weather(db: Session) -> dict[str, dict]:
    return {u.properties.get("sigla"): u.properties for u in db.scalars(select(Entity).where(Entity.type_key == "uf"))}


def score_one(db: Session, entity_id: str, p: RiskParams | None = None) -> dict[str, Any]:
    p = p or RiskParams()
    e = db.get(Entity, entity_id)
    if e is None:
        raise KeyError(entity_id)
    uf = e.properties.get("uf") or e.properties.get("sigla")
    return score_entity(e, EventCache(db, p), p, uf_weather(db).get(uf))


def ranking(db: Session, types: list[str] | None = None, p: RiskParams | None = None,
            limit: int = 50) -> list[dict[str, Any]]:
    p = p or RiskParams()
    types = types or ["usina", "porto", "aeroporto"]
    cache = EventCache(db, p)
    weather = uf_weather(db)
    out = []
    for e in db.scalars(select(Entity).where(Entity.type_key.in_(types), Entity.lat.is_not(None))):
        uf = e.properties.get("uf") or e.properties.get("sigla")
        out.append(score_entity(e, cache, p, weather.get(uf)))
    out.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return out[:limit]


def nearby_assets(db: Session, entity_id: str, radius_km: float = 300) -> list[dict[str, Any]]:
    e = db.get(Entity, entity_id)
    if e is None or e.lat is None:
        return []
    res = []
    for o in db.scalars(select(Entity).where(Entity.type_key.in_(["usina", "porto", "aeroporto"]),
                                             Entity.lat.is_not(None), Entity.id != entity_id)):
        d = haversine_km(e.lat, e.lon, o.lat, o.lon)
        if d <= radius_km:
            res.append({"id": o.id, "name": o.name, "type": o.type_key, "dist_km": round(d, 1)})
    return sorted(res, key=lambda r: r["dist_km"])
