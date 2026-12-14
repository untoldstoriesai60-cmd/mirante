"""Quadro operacional comum (COP): trilhas em tempo real, satélites, áreas, alertas e rotas.

Inspirado no modelo de observações do Geotime e no mapa do Gaia, voltado à consciência situacional, à defesa
civil, à logística e ao monitoramento ambiental e de fronteira. Não há funções de engajamento de alvos.

- Observação: posição de uma trilha num instante, com propriedades estáticas (nome, matrícula, bandeira)
  separadas das vivas (velocidade, rumo, squawk, status de navegação).
- Trilhas simuladas (exercícios) ficam sempre identificadas e nunca se misturam às reais sem o rótulo.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import User
from ..models import Entity, Event
from ..platform_models import AreaOfInterest, CopAlert, Route, Track, TrackPoint
from . import geo, security

KINDS = {"aeronave", "embarcacao", "satelite", "unidade", "veiculo", "sensor"}
SQUAWKS = {"7500": "interferência ilícita", "7600": "falha de comunicação", "7700": "emergência"}
KNOT = 1.852  # km/h
MODES = {"aereo": 750.0, "maritimo": 22.0, "fluvial": 15.0, "terrestre": 60.0}
ROUTE_FLOW = {"rascunho": {"em_revisao"}, "em_revisao": {"aprovada", "rascunho"}, "aprovada": {"executando", "rascunho"},
              "executando": {"concluida", "suspensa"}, "suspensa": {"executando", "concluida"}, "concluida": set()}


def now() -> datetime:
    return datetime.now(UTC)


def _aware(t: datetime | None) -> datetime | None:
    if t is None:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def iso(t: datetime | None) -> str | None:
    t = _aware(t)
    return t.isoformat() if t else None


def parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return _aware(value)
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    text = str(value).replace("Z", "+00:00")
    return _aware(datetime.fromisoformat(text))


# --------------------------------------------------------------------------- visibilidade
def _visible(db: Session, user: User | None):
    if user is None:
        return lambda markings: True
    clr, cat = security.clearance(db, user), security.catalog(db)
    return lambda markings: clr.can_see(markings or [], cat)


def track_dict(t: Track) -> dict[str, Any]:
    return {"id": t.id, "kind": t.kind, "label": t.label, "source": t.source, "entity_id": t.entity_id,
            "static": t.static, "live": t.live, "markings": t.markings, "simulated": t.simulated,
            "t": iso(t.last_t), "lat": t.lat, "lon": t.lon, "alt": t.alt, "speed": t.speed, "heading": t.heading}


# --------------------------------------------------------------------------- ingestão
class _Context:
    """Cache de áreas ativas e portos durante um lote de observações."""

    def __init__(self, db: Session):
        self.db = db
        self.aois = list(db.scalars(select(AreaOfInterest).where(AreaOfInterest.active.is_(True),
                                                                AreaOfInterest.kind.in_(["geocerca", "exclusao"]))))
        self.boxes = {a.id: a.bbox for a in self.aois}
        self.alerts = 0


def observe(db: Session, obs: dict[str, Any], ctx: _Context | None = None, *, source: str = "manual",
            simulated: bool = False) -> Track:
    """Registra uma observação. Campos: id, kind, t, lat, lon e opcionais alt, speed (km/h), heading, label,
    static, live, markings, entity_id."""
    tid = str(obs["id"])[:120]
    kind = obs.get("kind") or tid.split(":", 1)[0]
    if kind not in KINDS:
        raise ValueError(f"Tipo de trilha desconhecido: {kind}")
    lat, lon = float(obs["lat"]), float(obs["lon"])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Coordenadas fora dos limites")
    t = parse_time(obs.get("t") or now())
    track = db.get(Track, tid)
    prev = None
    if track is None:
        track = Track(id=tid, kind=kind, label=str(obs.get("label") or tid)[:160], source=source, static={}, live={},
                      markings=sorted(set(obs.get("markings") or [])), simulated=simulated,
                      entity_id=obs.get("entity_id"))
        db.add(track)
        db.flush()  # entra no mapa de identidade para as próximas observações do lote
    else:
        if track.last_t and _aware(track.last_t) >= t:
            return track  # fora de ordem ou repetida: ignora sem regredir a posição atual
        prev = (track.lat, track.lon) if track.lat is not None else None
    if obs.get("label"):
        track.label = str(obs["label"])[:160]
    if obs.get("static"):
        track.static = {**(track.static or {}), **obs["static"]}
    live = {k: v for k, v in (obs.get("live") or {}).items() if v is not None}
    track.live = live
    if obs.get("entity_id"):
        track.entity_id = obs["entity_id"]
    track.last_t, track.lat, track.lon = t, lat, lon
    track.alt, track.speed, track.heading = obs.get("alt"), obs.get("speed"), obs.get("heading")
    track.geohash = geo.geohash(lat, lon, 7)
    db.add(TrackPoint(track_id=tid, t=t, lat=lat, lon=lon, alt=obs.get("alt"), speed=obs.get("speed"),
                      heading=obs.get("heading"), live=live))
    ctx = ctx or _Context(db)
    _instant_alerts(db, ctx, track, prev, t)
    return track


def observe_many(db: Session, items: list[dict[str, Any]], *, source: str, simulated: bool = False,
                 commit: bool = True) -> dict[str, int]:
    ctx = _Context(db)
    ok = errors = 0
    for obs in items:
        try:
            observe(db, obs, ctx, source=source, simulated=simulated)
            ok += 1
        except (KeyError, TypeError, ValueError):
            errors += 1
        if ok % 500 == 0:
            db.flush()
    if commit:
        db.commit()
    else:
        db.flush()
    return {"observacoes": ok, "rejeitadas": errors, "alertas": ctx.alerts}


# --------------------------------------------------------------------------- alertas
def raise_alert(db: Session, kind: str, severity: str, title: str, body: str, dedup: str, *,
                track_ids: list[str] | None = None, aoi_id: int | None = None, lat: float | None = None,
                lon: float | None = None, at: datetime | None = None, markings: list[str] | None = None,
                simulated: bool = False) -> CopAlert | None:
    if db.scalar(select(CopAlert.id).where(CopAlert.dedup == dedup)) is not None:
        return None
    alert = CopAlert(kind=kind, severity=severity, title=title[:200], body=body, dedup=dedup[:160],
                     track_ids=track_ids or [], aoi_id=aoi_id, lat=lat, lon=lon, at=at or now(),
                     markings=sorted(set(markings or [])), simulated=simulated,
                     history=[{"em": iso(now()), "por": "sistema", "acao": "criado"}])
    try:
        with db.begin_nested():
            db.add(alert)
    except IntegrityError:
        return None
    return alert


def _instant_alerts(db: Session, ctx: _Context, track: Track, prev: tuple[float, float] | None, t: datetime) -> None:
    sq = str((track.live or {}).get("squawk") or "")
    tag = "[EXERCÍCIO] " if track.simulated else ""
    if sq in SQUAWKS:
        if raise_alert(db, "squawk", "alta", f"{tag}{track.label}: código {sq} ({SQUAWKS[sq]})",
                       "Transponder declarou situação de emergência. Confirme com o órgão de controle de tráfego.",
                       f"sq:{track.id}:{sq}:{t:%Y%m%d}", track_ids=[track.id], lat=track.lat, lon=track.lon, at=t,
                       markings=track.markings, simulated=track.simulated):
            ctx.alerts += 1
    for aoi in ctx.aois:
        rules = aoi.rules or {}
        kinds = rules.get("tipos")
        if kinds and track.kind not in kinds:
            continue
        inside = geo.contains(aoi.geometry, track.lat, track.lon, ctx.boxes[aoi.id])
        was = geo.contains(aoi.geometry, prev[0], prev[1], ctx.boxes[aoi.id]) if prev else False
        sev = "alta" if aoi.kind == "exclusao" else "media"
        if inside and not was and rules.get("alertar_entrada", True):
            kind, verb = "entrada", "entrou em"
        elif was and not inside and rules.get("alertar_saida", False):
            kind, verb = "saida", "saiu de"
        else:
            continue
        if raise_alert(db, f"geocerca_{kind}", sev, f"{tag}{track.label} {verb} {aoi.name}",
                       f"{track.kind.capitalize()} {verb} {('área de exclusão' if aoi.kind == 'exclusao' else 'geocerca')}"
                       f" às {t:%H:%M} UTC.", f"geo:{aoi.id}:{track.id}:{kind}:{int(t.timestamp() // 600)}",
                       track_ids=[track.id], aoi_id=aoi.id, lat=track.lat, lon=track.lon, at=t,
                       markings=sorted(set(aoi.markings or []) | set(track.markings or [])),
                       simulated=track.simulated):
            ctx.alerts += 1


def periodic_alerts(db: Session, at: datetime | None = None, *, gap_minutes: int = 60) -> dict[str, int]:
    """Análises que dependem de janelas de tempo: lacunas de AIS, permanência em área e encontros no mar."""
    at = at or now()
    out = {"lacunas": 0, "permanencias": 0, "encontros": 0}
    # Lacuna de AIS: embarcação que reportava com regularidade e parou de reportar.
    window_start = at - timedelta(hours=24)
    for tr in db.scalars(select(Track).where(Track.kind == "embarcacao", Track.last_t >= window_start,
                                             Track.last_t <= at - timedelta(minutes=gap_minutes))):
        last = _aware(tr.last_t)
        recent = db.scalar(select(TrackPoint.id).where(TrackPoint.track_id == tr.id,
                                                       TrackPoint.t >= last - timedelta(hours=2)).offset(2).limit(1))
        if recent is None:
            continue
        minutes = int((at - last).total_seconds() // 60)
        tag = "[EXERCÍCIO] " if tr.simulated else ""
        if raise_alert(db, "lacuna_ais", "media", f"{tag}{tr.label}: sem posição AIS há {minutes} min",
                       "A embarcação reportava com regularidade. Pode ser falta de cobertura, desligamento ou falha. "
                       "Verifique a última posição e o histórico antes de concluir.", f"gap:{tr.id}:{iso(last)}",
                       track_ids=[tr.id], lat=tr.lat, lon=tr.lon, at=at, markings=tr.markings, simulated=tr.simulated):
            out["lacunas"] += 1
    # Permanência em área com regra "permanencia_min".
    for aoi in db.scalars(select(AreaOfInterest).where(AreaOfInterest.active.is_(True))):
        minutes = (aoi.rules or {}).get("permanencia_min")
        if not minutes:
            continue
        since = at - timedelta(minutes=int(minutes))
        box = aoi.bbox
        candidates = db.scalars(select(Track).where(Track.last_t >= since, Track.lat.between(box[1], box[3]),
                                                    Track.lon.between(box[0], box[2])))
        for tr in candidates:
            pts = list(db.scalars(select(TrackPoint).where(TrackPoint.track_id == tr.id, TrackPoint.t >= since - timedelta(
                minutes=10)).order_by(TrackPoint.t)))
            if not pts or _aware(pts[0].t) > since:
                continue
            if all(geo.contains(aoi.geometry, p.lat, p.lon, box) for p in pts):
                tag = "[EXERCÍCIO] " if tr.simulated else ""
                if raise_alert(db, "permanencia", "media", f"{tag}{tr.label} permanece em {aoi.name} há {minutes} min ou mais",
                               "Permanência contínua dentro da área monitorada.",
                               f"stay:{aoi.id}:{tr.id}:{int(at.timestamp() // 3600)}", track_ids=[tr.id], aoi_id=aoi.id,
                               lat=tr.lat, lon=tr.lon, at=at, markings=tr.markings, simulated=tr.simulated):
                    out["permanencias"] += 1
    # Encontro no mar: duas embarcações lentas a menos de 500 m por 30 min, longe de portos conhecidos.
    since = at - timedelta(minutes=30)
    slow = [t for t in db.scalars(select(Track).where(Track.kind == "embarcacao", Track.last_t >= since))
            if (t.speed or 0) < 2 * KNOT]
    ports = [(e.lat, e.lon) for e in db.scalars(select(Entity).where(Entity.type_key == "porto",
                                                                     Entity.lat.is_not(None)))]
    cells = defaultdict(list)
    for t in slow:
        cells[(t.geohash or "")[:5]].append(t)
    for group in cells.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if geo.haversine((a.lat, a.lon), (b.lat, b.lon)) > 0.5:
                    continue
                if any(geo.haversine((a.lat, a.lon), p) < 15 for p in ports):
                    continue
                pa = list(db.scalars(select(TrackPoint).where(TrackPoint.track_id == a.id, TrackPoint.t >= since)))
                pb = list(db.scalars(select(TrackPoint).where(TrackPoint.track_id == b.id, TrackPoint.t >= since)))
                if len(pa) < 2 or len(pb) < 2:
                    continue
                if max(geo.haversine((p.lat, p.lon), (b.lat, b.lon)) for p in pa) > 1.0:
                    continue
                sim = a.simulated or b.simulated
                tag = "[EXERCÍCIO] " if sim else ""
                pair = sorted([a.id, b.id])
                if raise_alert(db, "encontro", "media", f"{tag}Encontro no mar: {a.label} e {b.label}",
                               "Duas embarcações lentas a menos de 500 m por 30 min, a mais de 15 km de porto conhecido. "
                               "Pode indicar transbordo, apoio ou pesca em parelha.",
                               f"meet:{pair[0]}:{pair[1]}:{at:%Y%m%d}", track_ids=pair, lat=a.lat, lon=a.lon, at=at,
                               markings=sorted(set(a.markings or []) | set(b.markings or [])), simulated=sim):
                    out["encontros"] += 1
    db.commit()
    return out


def alert_dict(a: CopAlert) -> dict[str, Any]:
    return {"id": a.id, "kind": a.kind, "severity": a.severity, "title": a.title, "body": a.body,
            "track_ids": a.track_ids, "aoi_id": a.aoi_id, "lat": a.lat, "lon": a.lon, "at": iso(a.at),
            "status": a.status, "assignee": a.assignee, "markings": a.markings, "history": a.history,
            "simulated": a.simulated, "version": a.version}


def alerts(db: Session, user: User, status: str | None = None, limit: int = 200,
           since: datetime | None = None) -> list[dict[str, Any]]:
    stmt = select(CopAlert).order_by(CopAlert.at.desc()).limit(limit * 2)
    if status:
        stmt = stmt.where(CopAlert.status.in_(status.split(",")))
    if since:
        stmt = stmt.where(CopAlert.at >= since)
    ok = _visible(db, user)
    return [alert_dict(a) for a in db.scalars(stmt) if ok(a.markings)][:limit]


def update_alert(db: Session, user: User, alert_id: int, status: str, version: int, note: str = "",
                 assignee: str | None = None) -> CopAlert:
    a = db.get(CopAlert, alert_id)
    if a is None or not _visible(db, user)(a.markings):
        raise HTTPException(404, "Alerta não encontrado")
    if a.version != version:
        raise HTTPException(409, "O alerta foi alterado por outra pessoa. Recarregue.")
    if status not in {"novo", "em_analise", "resolvido", "descartado"}:
        raise HTTPException(422, "Situação inválida")
    if status in {"resolvido", "descartado"} and len(note.strip()) < 5:
        raise HTTPException(422, "Registre o motivo ao encerrar o alerta.")
    a.status = status
    if assignee is not None:
        a.assignee = assignee or None
    a.history = [*(a.history or []), {"em": iso(now()), "por": user.username, "acao": status, "nota": note.strip()}]
    db.commit()
    return a


# --------------------------------------------------------------------------- leitura de trilhas
def latest(db: Session, user: User, *, kinds: list[str] | None = None, bbox: list[float] | None = None,
           max_age_min: int = 60, at: datetime | None = None, simulated: bool = True,
           limit: int = 5000) -> list[dict[str, Any]]:
    at = at or now()
    stmt = select(Track).where(Track.last_t >= at - timedelta(minutes=max_age_min), Track.kind != "satelite")
    if kinds:
        stmt = stmt.where(Track.kind.in_(kinds))
    if bbox:
        stmt = stmt.where(Track.lon.between(bbox[0], bbox[2]), Track.lat.between(bbox[1], bbox[3]))
    if not simulated:
        stmt = stmt.where(Track.simulated.is_(False))
    ok = _visible(db, user)
    return [track_dict(t) for t in db.scalars(stmt.order_by(Track.last_t.desc()).limit(limit)) if ok(t.markings)]


def history(db: Session, user: User, track_id: str, start: datetime | None = None, end: datetime | None = None,
            max_points: int = 2000) -> dict[str, Any]:
    tr = db.get(Track, track_id)
    if tr is None or not _visible(db, user)(tr.markings):
        raise HTTPException(404, "Trilha não encontrada")
    end = end or now()
    start = start or end - timedelta(days=7)  # janela padrão do Geotime
    pts = list(db.scalars(select(TrackPoint).where(TrackPoint.track_id == track_id, TrackPoint.t >= start,
                                                   TrackPoint.t <= end).order_by(TrackPoint.t)))
    if len(pts) > max_points:
        step = math.ceil(len(pts) / max_points)
        pts = pts[::step] + ([pts[-1]] if (len(pts) - 1) % step else [])
    return {"track": track_dict(tr), "points": [
        {"t": iso(p.t), "lat": p.lat, "lon": p.lon, "alt": p.alt, "speed": p.speed, "heading": p.heading,
         "live": p.live} for p in pts]}


def snapshot(db: Session, user: User, at: datetime, *, kinds: list[str] | None = None, max_gap_min: int = 30,
             interpolation: str = "linear", trail_min: int = 20) -> list[dict[str, Any]]:
    """Posições no instante escolhido na linha do tempo, com interpolação e um rastro curto."""
    start = at - timedelta(minutes=max(max_gap_min, trail_min))
    stmt = select(TrackPoint, Track).join(Track, Track.id == TrackPoint.track_id) \
        .where(TrackPoint.t >= start, TrackPoint.t <= at + timedelta(minutes=max_gap_min)).order_by(TrackPoint.t)
    if kinds:
        stmt = stmt.where(Track.kind.in_(kinds))
    ok = _visible(db, user)
    by_track: dict[str, list[TrackPoint]] = defaultdict(list)
    tracks: dict[str, Track] = {}
    for p, t in db.execute(stmt.limit(200000)):
        if t.id not in tracks and not ok(t.markings):
            continue
        tracks[t.id] = t
        by_track[t.id].append(p)
    out = []
    for tid, pts in by_track.items():
        before = [p for p in pts if _aware(p.t) <= at]
        after = [p for p in pts if _aware(p.t) > at]
        if not before:
            continue
        a = before[-1]
        if (at - _aware(a.t)) > timedelta(minutes=max_gap_min):
            continue
        lat, lon = a.lat, a.lon
        if interpolation == "linear" and after:
            b = after[0]
            span = (_aware(b.t) - _aware(a.t)).total_seconds()
            if 0 < span <= max_gap_min * 60:
                f = (at - _aware(a.t)).total_seconds() / span
                lat, lon = geo.interpolate((a.lat, a.lon), (b.lat, b.lon), f)
        trail = [[p.lon, p.lat] for p in before if _aware(p.t) >= at - timedelta(minutes=trail_min)]
        d = track_dict(tracks[tid])
        d.update(lat=lat, lon=lon, t=iso(at), age_s=int((at - _aware(a.t)).total_seconds()), alt=a.alt,
                 speed=a.speed, heading=a.heading, live=a.live, trail=[*trail, [lon, lat]])
        out.append(d)
    return out


def changes(db: Session, user: User, since: datetime) -> dict[str, Any]:
    ok = _visible(db, user)
    tracks = [track_dict(t) for t in db.scalars(select(Track).where(Track.last_t > since, Track.kind != "satelite")
                                                .limit(5000)) if ok(t.markings)]
    new_alerts = [alert_dict(a) for a in db.scalars(select(CopAlert).where(CopAlert.at > since)
                                                    .order_by(CopAlert.at)) if ok(a.markings)]
    return {"tracks": tracks, "alerts": new_alerts}


# --------------------------------------------------------------------------- áreas
def area_revision(a: AreaOfInterest) -> str:
    values = [a.geometry, a.name, a.project_id, sorted(a.markings or [])]
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def aoi_dict(a: AreaOfInterest) -> dict[str, Any]:
    return {"id": a.id, "revision": area_revision(a), "project_id": a.project_id, "name": a.name, "kind": a.kind, "geometry": a.geometry,
            "bbox": a.bbox, "rules": a.rules, "markings": a.markings, "active": a.active, "created_by": a.created_by,
            "created_at": iso(a.created_at), "area_km2": round(geo.area_km2(a.geometry), 2)}


def save_aoi(db: Session, user: User, *, name: str, kind: str, geometry: dict[str, Any], rules: dict[str, Any],
             markings: list[str], project_id: int | None = None, aoi_id: int | None = None) -> AreaOfInterest:
    if kind not in {"aoi", "geocerca", "exclusao", "referencia"}:
        raise HTTPException(422, "Tipo de área inválido")
    try:
        geometry = geo.validate_polygon(geometry)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    a = db.get(AreaOfInterest, aoi_id) if aoi_id else None
    if aoi_id and a is None:
        raise HTTPException(404, "Área não encontrada")
    if a is None:
        a = AreaOfInterest(created_by=user.username)
        db.add(a)
    a.name, a.kind, a.geometry, a.bbox, a.rules = name, kind, geometry, geo.bbox(geometry), rules
    a.markings, a.project_id = sorted(set(markings)), project_id
    db.commit()
    return a


def aois(db: Session, user: User, kinds: list[str] | None = None, bbox: list[float] | None = None,
         limit: int = 2000) -> list[AreaOfInterest]:
    stmt = select(AreaOfInterest).where(AreaOfInterest.active.is_(True)).order_by(AreaOfInterest.id).limit(limit * 2)
    if kinds:
        stmt = stmt.where(AreaOfInterest.kind.in_(kinds))
    ok = _visible(db, user)
    out = []
    for a in db.scalars(stmt):
        if not ok(a.markings):
            continue
        if bbox and (a.bbox[2] < bbox[0] or a.bbox[0] > bbox[2] or a.bbox[3] < bbox[1] or a.bbox[1] > bbox[3]):
            continue
        out.append(a)
    return out[:limit]


def inside_aoi(db: Session, user: User, aoi: AreaOfInterest, start: datetime | None = None,
               end: datetime | None = None) -> dict[str, Any]:
    """Tudo que cai dentro do polígono: eventos (focos, alertas DETER, sismos), entidades e trilhas."""
    box = aoi.bbox
    end = end or now()
    start = start or end - timedelta(days=30)
    events = db.scalars(select(Event).where(Event.lat.between(box[1], box[3]), Event.lon.between(box[0], box[2]),
                                            Event.occurred_at >= start, Event.occurred_at <= end).limit(20000))
    ev = [e for e in events if geo.contains(aoi.geometry, e.lat, e.lon, box)]
    clr = security.clearance(db, user)
    ents = db.scalars(select(Entity).where(Entity.lat.between(box[1], box[3]), Entity.lon.between(box[0], box[2]),
                                           security.visible_filter(db, clr)).limit(5000))
    en = [e for e in ents if geo.contains(aoi.geometry, e.lat, e.lon, box)]
    ok = _visible(db, user)
    tr = [t for t in db.scalars(select(Track).where(Track.lat.between(box[1], box[3]),
                                                    Track.lon.between(box[0], box[2]), Track.last_t >= start))
          if ok(t.markings) and geo.contains(aoi.geometry, t.lat, t.lon, box)]
    by_kind: dict[str, int] = defaultdict(int)
    for e in ev:
        by_kind[e.kind] += 1
    return {"area": {"id": aoi.id, "name": aoi.name, "area_km2": round(geo.area_km2(aoi.geometry), 2)},
            "periodo": {"inicio": iso(start), "fim": iso(end)}, "eventos_por_tipo": dict(by_kind),
            "eventos": [{"id": e.id, "kind": e.kind, "title": e.title, "lat": e.lat, "lon": e.lon,
                         "at": iso(e.occurred_at), "magnitude": e.magnitude} for e in ev[:1000]],
            "entidades": [{"id": e.id, "name": e.name, "type": e.type_key, "lat": e.lat, "lon": e.lon} for e in en],
            "trilhas": [track_dict(t) for t in tr]}


# --------------------------------------------------------------------------- rotas
def analyze_route(db: Session, user: User, r: Route) -> dict[str, Any]:
    pts = [(float(w["lat"]), float(w["lon"])) for w in r.waypoints]
    legs, dense, total = [], [pts[0]], 0.0
    departure = _aware(r.departure) or now()
    eta = departure
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        d = geo.haversine(a, b)
        path = geo.great_circle(a, b, 25) if r.mode in {"aereo", "maritimo"} else [a, b]
        hours = d / r.speed_kmh
        eta = eta + timedelta(hours=hours)
        dwell = float(r.waypoints[i + 1].get("permanencia_min") or 0)
        legs.append({"de": r.waypoints[i].get("nome") or f"P{i + 1}", "para": r.waypoints[i + 1].get("nome") or f"P{i + 2}",
                     "distancia_km": round(d, 1), "rumo": round(geo.bearing(a, b)), "horas": round(hours, 2),
                     "chegada": iso(eta)})
        eta += timedelta(minutes=dwell)
        total += d
        dense += path[1:]
    buffer_km = r.buffer_km
    box = geo.bbox({"type": "LineString", "coordinates": [[p[1], p[0]] for p in dense]})
    pad = buffer_km / 100 + 0.2
    box = [box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad]
    corridor = geo.corridor(dense, buffer_km)
    # Áreas restritas e de referência atravessadas pelo corredor.
    crossings = []
    for a in aois(db, user, ["exclusao", "geocerca", "referencia", "aoi"], box):
        if geo.polygons_intersect(corridor, a.geometry) or any(geo.contains(a.geometry, p[0], p[1], a.bbox) for p in dense):
            crossings.append({"id": a.id, "name": a.name, "kind": a.kind,
                              "severidade": "alta" if a.kind == "exclusao" else "media"})
    # Ameaças recentes no corredor: focos de calor, alertas DETER, eventos naturais e sismos.
    since = now() - timedelta(days=3)
    hazards = []
    for e in db.scalars(select(Event).where(Event.lat.between(box[1], box[3]), Event.lon.between(box[0], box[2]),
                                            Event.occurred_at >= since,
                                            Event.kind.in_(["fire", "deter", "natural", "earthquake", "alert"]))
                        .limit(20000)):
        d = geo.distance_to_line((e.lat, e.lon), dense)
        if d <= buffer_km:
            hazards.append({"id": e.id, "kind": e.kind, "title": e.title, "distancia_km": round(d, 1),
                            "lat": e.lat, "lon": e.lon, "at": iso(e.occurred_at)})
    hazards.sort(key=lambda h: h["distancia_km"])
    # Tráfego atual próximo do corredor.
    traffic = [t for t in latest(db, user, bbox=box, max_age_min=30)
               if geo.distance_to_line((t["lat"], t["lon"]), dense) <= buffer_km]
    alerts_open = [a for a in alerts(db, user, "novo,em_analise", 500)
                   if a["lat"] is not None and geo.distance_to_line((a["lat"], a["lon"]), dense) <= buffer_km]
    summary_hazards = defaultdict(int)
    for h in hazards:
        summary_hazards[h["kind"]] += 1
    return {"distancia_km": round(total, 1), "duracao_h": round((eta - departure).total_seconds() / 3600, 2),
            "partida": iso(departure), "chegada": iso(eta), "pernas": legs,
            "geometria": {"type": "LineString", "coordinates": [[p[1], p[0]] for p in dense]},
            "corredor": corridor, "areas": crossings, "ameacas": hazards[:200], "ameacas_por_tipo": dict(summary_hazards),
            "trafego": [{"id": t["id"], "label": t["label"], "kind": t["kind"]} for t in traffic[:100]],
            "alertas_abertos": [{"id": a["id"], "title": a["title"]} for a in alerts_open[:50]],
            "observacao": "Trechos terrestres são retas entre pontos: não há malha viária carregada. "
                          if r.mode == "terrestre" else "",
            "calculado_em": iso(now())}


def route_dict(r: Route) -> dict[str, Any]:
    return {"id": r.id, "project_id": r.project_id, "name": r.name, "mode": r.mode, "waypoints": r.waypoints,
            "speed_kmh": r.speed_kmh, "departure": iso(r.departure), "buffer_km": r.buffer_km, "status": r.status,
            "markings": r.markings, "analysis": r.analysis, "history": r.history, "created_by": r.created_by,
            "reviewed_by": r.reviewed_by, "updated_at": iso(r.updated_at), "version": r.version}


def save_route(db: Session, user: User, data: dict[str, Any], route_id: int | None = None) -> Route:
    wps = data["waypoints"]
    if len(wps) < 2:
        raise HTTPException(422, "A rota precisa de ao menos dois pontos.")
    for w in wps:
        if not (-90 <= float(w["lat"]) <= 90 and -180 <= float(w["lon"]) <= 180):
            raise HTTPException(422, "Ponto fora dos limites.")
    if data["mode"] not in MODES:
        raise HTTPException(422, "Modal inválido")
    r = db.get(Route, route_id) if route_id else None
    if route_id and r is None:
        raise HTTPException(404, "Rota não encontrada")
    if r is not None:
        if r.version != data.get("version"):
            raise HTTPException(409, "A rota foi alterada por outra pessoa. Recarregue.")
        if r.status not in {"rascunho"}:
            raise HTTPException(409, "Só rotas em rascunho podem ser editadas. Devolva para rascunho antes.")
    else:
        r = Route(created_by=user.username, status="rascunho", history=[])
        db.add(r)
    r.name, r.mode, r.waypoints = data["name"], data["mode"], wps
    r.speed_kmh = float(data.get("speed_kmh") or MODES[data["mode"]])
    r.departure = parse_time(data["departure"]) if data.get("departure") else None
    r.buffer_km = float(data.get("buffer_km") or 10)
    r.markings = sorted(set(data.get("markings") or []))
    r.project_id = data.get("project_id")
    r.updated_at = now()
    r.history = [*(r.history or []), {"em": iso(now()), "por": user.username, "acao": "salva"}]
    db.flush()
    r.analysis = analyze_route(db, user, r)
    db.commit()
    return r


def transition_route(db: Session, user: User, r: Route, status: str, version: int, note: str) -> Route:
    if r.version != version:
        raise HTTPException(409, "A rota foi alterada por outra pessoa. Recarregue.")
    if status not in ROUTE_FLOW.get(r.status, set()):
        raise HTTPException(422, f"Não é possível passar de {r.status} para {status}.")
    if status == "aprovada":
        # Quatro olhos: quem aprova não pode ser quem criou ou editou por último.
        editors = {h["por"] for h in r.history or [] if h.get("acao") == "salva"} | {r.created_by}
        if user.username in editors and not user.local:
            raise HTTPException(403, "A aprovação deve ser feita por outra pessoa.")
        r.analysis = analyze_route(db, user, r)
        if any(a["kind"] == "exclusao" for a in r.analysis["areas"]) and len(note.strip()) < 10:
            raise HTTPException(422, "A rota cruza área de exclusão. Registre a autorização ao aprovar.")
        r.reviewed_by = user.username
    r.status = status
    r.updated_at = now()
    r.history = [*(r.history or []), {"em": iso(now()), "por": user.username, "acao": status, "nota": note.strip()}]
    db.commit()
    return r


def route_position(r: Route, at: datetime) -> dict[str, Any] | None:
    """Posição planejada no instante (para acompanhar a rota na linha do tempo)."""
    if not r.analysis or not r.departure:
        return None
    t = _aware(r.departure)
    pts = [(float(w["lat"]), float(w["lon"])) for w in r.waypoints]
    if at <= t:
        return {"lat": pts[0][0], "lon": pts[0][1], "fase": "antes da partida"}
    for i in range(len(pts) - 1):
        hours = geo.haversine(pts[i], pts[i + 1]) / r.speed_kmh
        end = t + timedelta(hours=hours)
        if at <= end:
            f = (at - t).total_seconds() / max(1.0, (end - t).total_seconds())
            lat, lon = geo.interpolate(pts[i], pts[i + 1], f)
            return {"lat": lat, "lon": lon, "fase": f"perna {i + 1}"}
        t = end + timedelta(minutes=float(r.waypoints[i + 1].get("permanencia_min") or 0))
        if at <= t:
            return {"lat": pts[i + 1][0], "lon": pts[i + 1][1], "fase": f"parada em {r.waypoints[i + 1].get('nome', '')}"}
    return {"lat": pts[-1][0], "lon": pts[-1][1], "fase": "chegada"}


# --------------------------------------------------------------------------- limpeza
def prune(db: Session, keep_days: int = 7) -> int:
    n = db.execute(delete(TrackPoint).where(TrackPoint.t < now() - timedelta(days=keep_days))).rowcount
    db.commit()
    return n


def search(db: Session, user: User, q: str, limit: int = 30) -> list[dict[str, Any]]:
    like = f"%{q.strip()}%"
    ok = _visible(db, user)
    stmt = select(Track).where(or_(Track.label.ilike(like), Track.id.ilike(like))).limit(limit * 2)
    return [track_dict(t) for t in db.scalars(stmt) if ok(t.markings)][:limit]
