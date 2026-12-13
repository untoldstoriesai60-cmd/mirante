"""Exercício simulado do quadro operacional: trilhas fictícias, sempre rotuladas, para treino e demonstração.

Indicativos começam com EXR (aeronaves), EXN (embarcações) e EXU (unidades). Nada aqui representa tráfego
real. O cenário cobre os alertas do COP: entrada em área de exclusão, código 7700, lacuna de AIS, encontro no
mar e permanência em geocerca.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import User
from ..platform_models import AreaOfInterest, CopAlert, Track, TrackPoint
from . import cop, geo

PLANS: list[dict[str, Any]] = [
    {"id": "aeronave:EXR101", "label": "EXR101 (exercício)", "vel": 800, "alt": 11000,
     "pontos": [(-15.87, -47.92), (-3.04, -60.05)], "static": {"modelo": "Transporte", "origem": "Brasília",
                                                               "destino": "Manaus"}},
    {"id": "aeronave:EXR102", "label": "EXR102 (exercício)", "vel": 780, "alt": 10600,
     "pontos": [(-23.43, -46.47), (-8.13, -34.92)], "static": {"origem": "Guarulhos", "destino": "Recife"}},
    {"id": "aeronave:EXR103", "label": "EXR103 (exercício)", "vel": 750, "alt": 9800,
     "pontos": [(-29.99, -51.17), (-22.81, -43.25)], "squawk": {"min": 20, "codigo": "7700"},
     "static": {"origem": "Porto Alegre", "destino": "Rio de Janeiro"}},
    {"id": "aeronave:EXR104", "label": "EXR104 (exercício)", "vel": 420, "alt": 3000, "ciclo": True,
     "pontos": [(-9.0, -63.0), (-8.0, -61.5), (-9.5, -60.5), (-10.5, -62.0), (-9.0, -63.0)],
     "static": {"missao": "Patrulha ambiental simulada"}},
    {"id": "embarcacao:EXN201", "label": "EXN201 (exercício)", "vel": 22, "ciclo": True,
     "pontos": [(-24.05, -46.2), (-25.5, -43.5), (-24.05, -46.2)], "static": {"tipo": "Apoio offshore"}},
    {"id": "embarcacao:EXN202", "label": "EXN202 (exercício)", "vel": 24, "pontos": [(-23.0, -43.1), (-20.3, -40.2)],
     "static": {"tipo": "Carga geral"}},
    {"id": "embarcacao:EXN203", "label": "EXN203 (exercício)", "vel": 15, "ciclo": True,
     "pontos": [(-4.5, -35.0), (-4.2, -34.5), (-4.8, -34.4), (-4.5, -35.0)], "silencio": [15, 90],
     "static": {"tipo": "Pesca"}},
    {"id": "embarcacao:EXN204", "label": "EXN204 (exercício)", "vel": 18,
     "pontos": [(-1.95, -44.06), (-2.0, -44.0)], "permanencia": 240, "static": {"tipo": "Pesca"}},
    {"id": "embarcacao:EXN205", "label": "EXN205 (exercício)", "vel": 20,
     "pontos": [(-2.06, -43.95), (-2.0, -44.002)], "permanencia": 240, "static": {"tipo": "Carga"}},
    {"id": "embarcacao:EXN206", "label": "EXN206 (exercício)", "vel": 15, "pontos": [(-3.14, -60.02), (-2.42, -54.71)],
     "static": {"tipo": "Fluvial"}},
    {"id": "unidade:EXU301", "label": "Equipe EXU301 (exercício)", "vel": 40, "ciclo": True,
     "pontos": [(-8.76, -63.9), (-8.9, -63.6), (-9.1, -63.8), (-8.76, -63.9)], "static": {"orgao": "Defesa civil"}},
]

AREAS = [
    {"name": "[EXERCÍCIO] Área restrita simulada", "kind": "exclusao",
     "rules": {"alertar_entrada": True, "tipos": ["aeronave"]},
     "geometry": {"type": "Polygon", "coordinates": [[[-54.5, -11.5], [-52.0, -11.5], [-52.0, -9.0],
                                                      [-54.5, -9.0], [-54.5, -11.5]]]}},
    {"name": "[EXERCÍCIO] Geocerca Bacia de Santos", "kind": "geocerca",
     "rules": {"alertar_entrada": True, "alertar_saida": True, "tipos": ["embarcacao"], "permanencia_min": 30},
     "geometry": {"type": "Polygon", "coordinates": [[[-44.2, -26.0], [-43.0, -26.0], [-43.0, -25.0],
                                                      [-44.2, -25.0], [-44.2, -26.0]]]}},
]


def _legs(plan: dict[str, Any]) -> list[tuple[tuple[float, float], tuple[float, float], float]]:
    pts = plan["pontos"]
    return [(pts[i], pts[i + 1], geo.haversine(pts[i], pts[i + 1]) / plan["vel"] * 3600) for i in range(len(pts) - 1)]


def at_time(plan: dict[str, Any], elapsed: float) -> dict[str, Any] | None:
    """Posição planejada após `elapsed` segundos. None quando a trilha está em silêncio."""
    silence = plan.get("silencio")
    if silence and silence[0] * 60 <= elapsed < silence[1] * 60:
        return None
    legs = _legs(plan)
    total = sum(s for *_, s in legs)
    if plan.get("ciclo") and total > 0:
        elapsed %= total
    t = 0.0
    for a, b, secs in legs:
        if elapsed <= t + secs:
            f = (elapsed - t) / secs if secs else 1.0
            lat, lon = geo.interpolate(a, b, f)
            return {"lat": lat, "lon": lon, "heading": geo.bearing(a, b), "speed": float(plan["vel"])}
        t += secs
    last = plan["pontos"][-1]
    if plan.get("permanencia") and elapsed <= t + plan["permanencia"] * 60:
        return {"lat": last[0], "lon": last[1], "heading": 0.0, "speed": 1.0}
    if plan.get("ciclo"):
        return None
    return None if not plan.get("permanencia") else {"lat": last[0], "lon": last[1], "heading": 0.0, "speed": 0.5}


def _observation(plan: dict[str, Any], start: datetime, at: datetime) -> dict[str, Any] | None:
    elapsed = (at - start).total_seconds()
    pos = at_time(plan, elapsed)
    if pos is None:
        return None
    kind = plan["id"].split(":")[0]
    live: dict[str, Any] = {"exercicio": True}
    if kind == "aeronave":
        sq = plan.get("squawk")
        live["squawk"] = sq["codigo"] if sq and elapsed >= sq["min"] * 60 else "2000"
        live["callsign"] = plan["id"].split(":")[1]
    if kind == "embarcacao":
        live["status_navegacao"] = "fundeado" if pos["speed"] < 2 else "navegando"
    return {"id": plan["id"], "kind": kind, "t": at, "label": plan["label"], "lat": pos["lat"], "lon": pos["lon"],
            "alt": plan.get("alt") if kind == "aeronave" else None, "speed": pos["speed"], "heading": pos["heading"],
            "live": live, "static": {**plan.get("static", {}), "exercicio": True,
                                     "plano": {"inicio": start.isoformat()}}}


def start(db: Session, user: User, minutes_back: int = 30, step_s: int = 60) -> dict[str, Any]:
    stop(db)
    begin = cop.now() - timedelta(minutes=minutes_back)
    for area in AREAS:
        cop.save_aoi(db, user, name=area["name"], kind=area["kind"], geometry=area["geometry"], rules=area["rules"],
                     markings=[])
    db.flush()
    ctx = cop._Context(db)
    n = 0
    for s in range(0, minutes_back * 60 + 1, step_s):
        at = begin + timedelta(seconds=s)
        for plan in PLANS:
            obs = _observation(plan, begin, at)
            if obs:
                cop.observe(db, obs, ctx, source="exercicio", simulated=True)
                n += 1
    db.commit()
    alerts = cop.periodic_alerts(db)
    return {"inicio": begin.isoformat(), "trilhas": len(PLANS), "observacoes": n, "alertas": ctx.alerts,
            "alertas_periodicos": alerts}


def active(db: Session) -> datetime | None:
    tr = db.scalar(select(Track).where(Track.simulated.is_(True), Track.source == "exercicio").limit(1))
    if tr is None:
        return None
    return cop.parse_time(tr.static["plano"]["inicio"])


def tick(db: Session, at: datetime | None = None) -> int:
    begin = active(db)
    if begin is None:
        return 0
    at = at or cop.now()
    ctx = cop._Context(db)
    n = 0
    for plan in PLANS:
        obs = _observation(plan, begin, at)
        if obs:
            cop.observe(db, obs, ctx, source="exercicio", simulated=True)
            n += 1
    db.commit()
    return n


def stop(db: Session) -> dict[str, int]:
    ids = list(db.scalars(select(Track.id).where(Track.simulated.is_(True))))
    db.execute(delete(TrackPoint).where(TrackPoint.track_id.in_(ids)))
    db.execute(delete(Track).where(Track.id.in_(ids)))
    alerts = db.execute(delete(CopAlert).where(CopAlert.simulated.is_(True))).rowcount
    areas = db.execute(delete(AreaOfInterest).where(AreaOfInterest.name.like("[EXERCÍCIO]%"))).rowcount
    db.commit()
    return {"trilhas": len(ids), "alertas": alerts, "areas": areas}
