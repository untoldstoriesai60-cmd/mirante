"""API do quadro operacional comum: trilhas, satélites, áreas, alertas, rotas, eventos e fluxo ao vivo."""

import asyncio
import json
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import User, current_user, require
from ..connectors import CONNECTORS
from ..db import SessionLocal, get_db
from ..models import Event, IngestionRun
from ..platform_models import AreaOfInterest, CopAlert, ObservationRequest, Route, Track
from ..services import coleta, cop, environment, exercise, geo, observation_briefs, orbits, security

router = APIRouter(prefix="/api/cop", tags=["quadro operacional"])

GIBS = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/{layer}/default/{date}/{matrix}/{{z}}/{{y}}/{{x}}.{ext}"
IMAGERY = [
    {"key": "MODIS_Terra_CorrectedReflectance_TrueColor", "label": "Terra MODIS · cor verdadeira", "matrix":
     "GoogleMapsCompatible_Level9", "ext": "jpg", "max_zoom": 9, "diaria": True},
    {"key": "VIIRS_SNPP_CorrectedReflectance_TrueColor", "label": "Suomi NPP VIIRS · cor verdadeira", "matrix":
     "GoogleMapsCompatible_Level9", "ext": "jpg", "max_zoom": 9, "diaria": True},
    {"key": "VIIRS_NOAA20_CorrectedReflectance_TrueColor", "label": "NOAA-20 VIIRS · cor verdadeira", "matrix":
     "GoogleMapsCompatible_Level9", "ext": "jpg", "max_zoom": 9, "diaria": True},
    {"key": "VIIRS_SNPP_DayNightBand_ENCC", "label": "VIIRS · luzes noturnas", "matrix": "GoogleMapsCompatible_Level8",
     "ext": "png", "max_zoom": 8, "diaria": True},
    {"key": "BlueMarble_ShadedRelief_Bathymetry", "label": "Blue Marble · relevo e batimetria", "matrix":
     "GoogleMapsCompatible_Level8", "ext": "jpg", "max_zoom": 8, "diaria": False},
]
LIVE = ["opensky_estados", "aisstream", "celestrak_satelites", "deter", "inpe_queimadas", "camadas_referencia"]


def _bbox(raw: str | None) -> list[float] | None:
    if not raw:
        return None
    try:
        box = [float(x) for x in raw.split(",")]
    except ValueError as exc:
        raise HTTPException(422, "bbox deve ser oeste,sul,leste,norte") from exc
    if len(box) != 4:
        raise HTTPException(422, "bbox deve ter 4 números")
    return box


def _time(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return cop.parse_time(raw)
    except ValueError as exc:
        raise HTTPException(422, "Data e hora em ISO 8601") from exc


def _kinds(raw: str | None) -> list[str] | None:
    return [k for k in raw.split(",") if k] if raw else None


# --------------------------------------------------------------------------- estado e camadas
@router.get("/estado")
def state(db: Session = Depends(get_db), user: User = Depends(current_user)):
    since = cop.now() - timedelta(minutes=60)
    counts = dict(db.execute(select(Track.kind, func.count()).where(Track.last_t >= since)
                             .group_by(Track.kind)).all())
    sats = db.scalar(select(func.count()).select_from(Track).where(Track.kind == "satelite"))
    open_alerts = len(cop.alerts(db, user, "novo,em_analise", 1000))
    runs = {}
    for key in LIVE:
        r = db.scalar(select(IngestionRun).where(IngestionRun.connector == key)
                      .order_by(IngestionRun.id.desc()).limit(1))
        info = CONNECTORS.get(key)
        runs[key] = {"name": info.info.name if info else key, "status": info.info.status if info else None,
                     "ultima": {"status": r.status, "em": cop.iso(r.finished_at or r.started_at),
                                "mensagem": (r.message or "")[:200], "stats": r.stats} if r else None}
    begin = exercise.active(db)
    return {"agora": cop.iso(cop.now()), "trilhas_ultima_hora": counts, "satelites": sats or 0,
            "alertas_abertos": open_alerts, "fontes": runs,
            "exercicio": {"ativo": begin is not None, "inicio": cop.iso(begin)}}


@router.get("/camadas")
def layers(db: Session = Depends(get_db), user: User = Depends(current_user)):
    refs = dict(db.execute(select(AreaOfInterest.kind, func.count()).group_by(AreaOfInterest.kind)).all())
    yesterday = (cop.now() - timedelta(days=1)).date().isoformat()
    return {"imagens": [{**i, "url": GIBS.format(layer=i["key"], date=yesterday if i["diaria"] else "default",
                                                 matrix=i["matrix"], ext=i["ext"]),
                         "atribuicao": "NASA EOSDIS GIBS"} for i in IMAGERY],
            "areas": refs, "data_imagens": yesterday}


# --------------------------------------------------------------------------- trilhas
@router.get("/trilhas")
def tracks(tipos: str | None = None, bbox: str | None = None, idade_min: int = Query(60, ge=1, le=10080),
           simuladas: bool = True, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cop.latest(db, user, kinds=_kinds(tipos), bbox=_bbox(bbox), max_age_min=idade_min, simulated=simuladas)


@router.get("/trilhas/{track_id}/historico")
def track_history(track_id: str, inicio: str | None = None, fim: str | None = None,
                  max_pontos: int = Query(2000, le=20000), db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    return cop.history(db, user, track_id, _time(inicio), _time(fim), max_pontos)


@router.get("/instante")
def at_instant(t: str, tipos: str | None = None, lacuna_min: int = Query(30, ge=1, le=1440),
               interpolacao: Literal["linear", "ultima"] = "linear", rastro_min: int = Query(20, ge=0, le=720),
               db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cop.snapshot(db, user, _time(t), kinds=_kinds(tipos), max_gap_min=lacuna_min, interpolation=interpolacao,
                        trail_min=rastro_min)


@router.get("/busca")
def find(q: str = Query(min_length=2), db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = cop.search(db, user, q)
    areas = [{"id": a.id, "name": a.name, "kind": a.kind, "bbox": a.bbox} for a in cop.aois(db, user)
             if q.lower() in a.name.lower()][:20]
    return {"trilhas": out, "areas": areas}


class Observation(BaseModel):
    id: str = Field(min_length=3, max_length=120)
    kind: Literal["aeronave", "embarcacao", "unidade", "veiculo", "sensor"] | None = None
    t: str | None = None
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    alt: float | None = None
    speed: float | None = None
    heading: float | None = None
    label: str | None = None
    static: dict[str, Any] = {}
    live: dict[str, Any] = {}
    markings: list[str] = []
    entity_id: str | None = None


@router.post("/observacoes", status_code=201)
def push_observations(items: list[Observation], db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    """Ingestão por envio (formato de stream): sensores próprios, rádios, rastreadores de viaturas."""
    if len(items) > 5000:
        raise HTTPException(422, "Envie até 5000 observações por requisição.")
    clr, cat = security.clearance(db, user), security.catalog(db)
    if any(not clr.can_see(o.markings, cat) for o in items):
        raise HTTPException(403, "Você só pode aplicar marcações que possui.")
    return cop.observe_many(db, [o.model_dump() for o in items], source=f"envio:{user.username}")


# --------------------------------------------------------------------------- satélites
@router.get("/satelites")
def satellites(t: str | None = None, orbita_min: int = Query(95, ge=0, le=300), db: Session = Depends(get_db),
               _: User = Depends(current_user)):
    at = _time(t) or cop.now()
    out = []
    for tr in db.scalars(select(Track).where(Track.kind == "satelite")):
        omm = (tr.static or {}).get("omm")
        if not omm:
            continue
        sat = orbits.satrec(omm)
        p = orbits.position(sat, at)
        if p is None:
            continue
        info = tr.static
        epoch_age = (at - cop.parse_time(omm["EPOCH"] + ("" if "+" in omm["EPOCH"] else "+00:00"))).days
        out.append({"id": tr.id, "norad": info.get("norad"), "label": tr.label, "operador": info.get("operador"),
                    "sensor": info.get("sensor"), "tipo": info.get("tipo"), "faixa_km": info.get("faixa_km"),
                    "lat": p["lat"], "lon": p["lon"], "alt_km": round(p["alt_km"], 1), "vel_kms": round(p["vel_kms"], 2),
                    "orbita": orbits.ground_track(sat, at - timedelta(minutes=orbita_min // 3), orbita_min, 60)
                    if orbita_min else [],
                    "cobertura": orbits.footprint(p, info), "idade_elementos_dias": epoch_age,
                    "aviso": "Elementos com mais de 14 dias: a posição pode ter erro grande." if abs(epoch_age) > 14
                    else ""})
    return {"t": cop.iso(at), "satelites": out}


@router.get("/satelites/{norad}/passagens")
def sat_passes(norad: int, lat: float | None = None, lon: float | None = None, area: int | None = None,
               horas: int = Query(48, ge=1, le=240), db: Session = Depends(get_db), user: User = Depends(current_user)):
    tr = db.get(Track, f"satelite:{norad}")
    if tr is None or not (tr.static or {}).get("omm"):
        raise HTTPException(404, "Satélite sem elementos orbitais. Rode a coleta do CelesTrak.")
    radius = 0.0
    if area is not None:
        a = db.get(AreaOfInterest, area)
        if a is None or not cop._visible(db, user)(a.markings):
            raise HTTPException(404, "Área não encontrada")
        lat, lon = geo.centroid(a.geometry)
        b = a.bbox
        radius = geo.haversine((b[1], b[0]), (b[3], b[2])) / 2
    if lat is None or lon is None:
        raise HTTPException(422, "Informe lat e lon ou uma área.")
    sat = orbits.satrec(tr.static["omm"])
    step = 20 if (tr.static.get("faixa_km") or 0) < 1000 else 60
    return {"satelite": tr.label, "alvo": {"lat": lat, "lon": lon, "raio_km": round(radius, 1)},
            "passagens": orbits.passes(sat, tr.static, (lat, lon), cop.now(), horas, step, radius)}


# --------------------------------------------------------------------------- eventos geográficos
@router.get("/eventos")
def geo_events(tipos: str = "fire,deter,earthquake,natural", dias: int = Query(3, ge=1, le=60),
               bbox: str | None = None, limit: int = Query(5000, le=20000), db: Session = Depends(get_db),
               _: User = Depends(current_user)):
    stmt = select(Event).where(Event.kind.in_(tipos.split(",")), Event.lat.is_not(None),
                               Event.occurred_at >= cop.now() - timedelta(days=dias)) \
        .order_by(Event.occurred_at.desc()).limit(limit)
    box = _bbox(bbox)
    if box:
        stmt = stmt.where(Event.lon.between(box[0], box[2]), Event.lat.between(box[1], box[3]))
    feats = []
    for e in db.scalars(stmt):
        props = dict(e.properties or {})
        shape = props.pop("geometry", None)
        feats.append({"type": "Feature", "id": e.id,
                      "geometry": shape or {"type": "Point", "coordinates": [e.lon, e.lat]},
                      "properties": {"kind": e.kind, "title": e.title, "at": cop.iso(e.occurred_at),
                                     "magnitude": e.magnitude, "url": e.url, "lat": e.lat, "lon": e.lon,
                                     **{k: v for k, v in props.items() if isinstance(v, str | int | float | bool | list)}}})
    return {"type": "FeatureCollection", "features": feats}


# --------------------------------------------------------------------------- áreas
class AreaIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["aoi", "geocerca", "exclusao", "referencia"] = "aoi"
    geometry: dict[str, Any]
    rules: dict[str, Any] = {}
    markings: list[str] = []
    project_id: int | None = None


@router.get("/areas")
def areas(tipos: str | None = None, bbox: str | None = None, geometria: bool = True,
          db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for a in cop.aois(db, user, _kinds(tipos), _bbox(bbox)):
        d = cop.aoi_dict(a)
        if not geometria:
            d.pop("geometry")
        out.append(d)
    return out


@router.post("/areas", status_code=201)
def create_area(body: AreaIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    clr, cat = security.clearance(db, user), security.catalog(db)
    if not clr.can_see(body.markings, cat):
        raise HTTPException(403, "Você só pode aplicar marcações que possui.")
    return cop.aoi_dict(cop.save_aoi(db, user, **body.model_dump()))


@router.put("/areas/{aoi_id}")
def update_area(aoi_id: int, body: AreaIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    a = db.get(AreaOfInterest, aoi_id)
    if a is None or not cop._visible(db, user)(a.markings):
        raise HTTPException(404, "Área não encontrada")
    return cop.aoi_dict(cop.save_aoi(db, user, aoi_id=aoi_id, **body.model_dump()))


@router.delete("/areas/{aoi_id}", status_code=204)
def delete_area(aoi_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    a = db.get(AreaOfInterest, aoi_id)
    if a is None or not cop._visible(db, user)(a.markings):
        raise HTTPException(404, "Área não encontrada")
    a.active = False
    db.commit()


@router.get("/areas/{aoi_id}/conteudo")
def area_content(aoi_id: int, inicio: str | None = None, fim: str | None = None, db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    a = db.get(AreaOfInterest, aoi_id)
    if a is None or not cop._visible(db, user)(a.markings):
        raise HTTPException(404, "Área não encontrada")
    return cop.inside_aoi(db, user, a, _time(inicio), _time(fim))


# --------------------------------------------------------------------------- alertas
class AlertUpdate(BaseModel):
    status: Literal["novo", "em_analise", "resolvido", "descartado"]
    version: int
    note: str = Field("", max_length=1000)
    assignee: str | None = None


@router.get("/alertas")
def list_alerts(status: str | None = "novo,em_analise", limit: int = Query(200, le=1000),
                db: Session = Depends(get_db), user: User = Depends(current_user)):
    return cop.alerts(db, user, status, limit)


@router.post("/alertas/{alert_id}")
def change_alert(alert_id: int, body: AlertUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require("analyst"))):
    return cop.alert_dict(cop.update_alert(db, user, alert_id, body.status, body.version, body.note, body.assignee))


@router.post("/analisar")
def analyze(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    out = cop.periodic_alerts(db)
    out.update({f"ambiental_{k}": v for k, v in environment.cross_events(db).items()})
    db.commit()
    return out


# --------------------------------------------------------------------------- rotas
class Waypoint(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    nome: str = Field("", max_length=80)
    permanencia_min: float = Field(0, ge=0, le=10080)


class RouteIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    mode: Literal["aereo", "maritimo", "fluvial", "terrestre"]
    waypoints: list[Waypoint] = Field(min_length=2, max_length=200)
    speed_kmh: float | None = Field(None, gt=0, le=3000)
    departure: str | None = None
    buffer_km: float = Field(10, gt=0, le=500)
    markings: list[str] = []
    project_id: int | None = None
    version: int | None = None


class Transition(BaseModel):
    status: Literal["rascunho", "em_revisao", "aprovada", "executando", "suspensa", "concluida"]
    version: int
    note: str = Field("", max_length=1000)


def _route(db: Session, user: User, route_id: int) -> Route:
    r = db.get(Route, route_id)
    if r is None or not cop._visible(db, user)(r.markings):
        raise HTTPException(404, "Rota não encontrada")
    return r


@router.get("/rotas")
def routes(db: Session = Depends(get_db), user: User = Depends(current_user)):
    ok = cop._visible(db, user)
    return [cop.route_dict(r) for r in db.scalars(select(Route).order_by(Route.updated_at.desc()).limit(200))
            if ok(r.markings)]


@router.post("/rotas", status_code=201)
def create_route(body: RouteIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    data = body.model_dump()
    data["waypoints"] = [w.model_dump() for w in body.waypoints]
    return cop.route_dict(cop.save_route(db, user, data))


@router.put("/rotas/{route_id}")
def update_route(route_id: int, body: RouteIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    _route(db, user, route_id)
    data = body.model_dump()
    data["waypoints"] = [w.model_dump() for w in body.waypoints]
    return cop.route_dict(cop.save_route(db, user, data, route_id))


@router.post("/rotas/{route_id}/analisar")
def reanalyze_route(route_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    r = _route(db, user, route_id)
    r.analysis = cop.analyze_route(db, user, r)
    db.commit()
    return cop.route_dict(r)


@router.post("/rotas/{route_id}/transicao")
def route_transition(route_id: int, body: Transition, db: Session = Depends(get_db),
                     user: User = Depends(require("analyst"))):
    r = _route(db, user, route_id)
    return cop.route_dict(cop.transition_route(db, user, r, body.status, body.version, body.note))


@router.get("/rotas/{route_id}/posicao")
def route_position(route_id: int, t: str | None = None, db: Session = Depends(get_db),
                   user: User = Depends(current_user)):
    r = _route(db, user, route_id)
    return cop.route_position(r, _time(t) or cop.now()) or {}


# --------------------------------------------------------------------------- pedidos de observação
class PlanIn(BaseModel):
    area_id: int
    pergunta: Literal["desmatamento", "fogo", "alagamento", "embarcacoes", "mudanca"]
    horas: int = Field(72, ge=6, le=240)


class RequestIn(PlanIn):
    prioridade: Literal["rotina", "urgente"] = "rotina"
    cobertura_min: float = Field(90, ge=0, le=100)
    nuvens_max: float = Field(60, ge=0, le=100)
    nota: str = Field("", max_length=1000)


class DeliveryIn(BaseModel):
    satelite: str = Field(min_length=2, max_length=120)
    sensor: str = Field("", max_length=80)
    tipo: Literal["optico", "radar", "termico", "aereo", "campo", "outro"] = "outro"
    data: str
    resolucao_m: float | None = Field(None, gt=0, le=10000)
    nuvens: float | None = Field(None, ge=0, le=100)
    link: str = Field("", max_length=500, pattern=r"^(https://.*)?$")
    nota: str = Field("", max_length=1000)
    util: bool = True


class RequestTransition(BaseModel):
    status: Literal["planejado", "atendido", "encerrado", "cancelado"]
    version: int
    note: str = Field("", max_length=1000)


def _aoi(db: Session, user: User, aoi_id: int) -> AreaOfInterest:
    a = db.get(AreaOfInterest, aoi_id)
    if a is None or not a.active or not cop._visible(db, user)(a.markings):
        raise HTTPException(404, "Área não encontrada")
    return a


def _request(db: Session, user: User, req_id: int) -> tuple[ObservationRequest, AreaOfInterest]:
    r = db.get(ObservationRequest, req_id)
    if r is None or not cop._visible(db, user)(r.markings):
        raise HTTPException(404, "Pedido não encontrado")
    a = db.get(AreaOfInterest, r.area_id)
    if a is None or not cop._visible(db, user)(a.markings):
        raise HTTPException(404, "Área do pedido não encontrada")
    return r, a


@router.get("/observacao/perguntas")
def observation_questions(_: User = Depends(current_user)):
    return {k: {"rotulo": v["rotulo"], "sensores": v["sensores"], "dica": v["dica"]} for k, v in coleta.QUESTIONS.items()}


@router.post("/observacao/planejar")
def observation_plan(body: PlanIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return coleta.plan(db, user, _aoi(db, user, body.area_id), body.pergunta, body.horas)


@router.get("/observacao/cenas")
def observation_scenes(area_id: int, pergunta: str = "mudanca", dias: int = Query(15, ge=1, le=90),
                       nuvens_max: float = Query(60, ge=0, le=100), cobertura_min: float = Query(90, ge=0, le=100),
                       ate: date | None = None,
                       db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    """Cenas já publicadas sobre a área (acervo recente), antes de abrir um pedido."""
    if pergunta not in coleta.QUESTIONS:
        raise HTTPException(422, "Pergunta desconhecida.")
    a = _aoi(db, user, area_id)
    if ate and ate.year < 1970:
        raise HTTPException(422, "Informe uma data a partir de 1970.")
    end = datetime.combine(ate, time.max, UTC) if ate else cop.now()
    start = end - timedelta(days=dias)
    if ate:
        start = datetime.combine(ate - timedelta(days=dias - 1), time.min, UTC)
    return coleta.search_scenes(a, coleta.QUESTIONS[pergunta]["colecoes"], start, end, nuvens_max,
                                min_coverage=cobertura_min)


class SceneIn(BaseModel):
    item_id: str = Field(max_length=160, pattern=r"^S2[A-Z]_MSIL2A_[A-Za-z0-9_-]+$")


class MeasureIn(SceneIn):
    com_cor: bool = False
    revisao: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    area_id: int
    cobertura_min: float = Field(90, ge=0, le=100)
    nuvens_max: float = Field(60, ge=0, le=100)


@router.post("/observacao/medir")
def measure_scene(body: MeasureIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    area = _aoi(db, user, body.area_id)
    if body.revisao and body.revisao != cop.area_revision(area):
        raise HTTPException(409, "A área mudou. Atualize a consulta antes de comparar.")
    return coleta.measure_scene(area, body.item_id, body.cobertura_min, body.nuvens_max, body.com_cor)


@router.post("/pedidos/{req_id}/medir")
def measure_delivery(req_id: int, body: SceneIn, db: Session = Depends(get_db),
                     user: User = Depends(require("analyst"))):
    r, a = _request(db, user, req_id)
    return coleta.measure_delivery(db, user, r, a, body.item_id)


@router.get("/pedidos")
def observation_requests(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ok = cop._visible(db, user)
    stmt = select(ObservationRequest).order_by(ObservationRequest.updated_at.desc()).limit(300)
    if status:
        stmt = stmt.where(ObservationRequest.status.in_(status.split(",")))
    rows = [r for r in db.scalars(stmt) if ok(r.markings)]
    names = {a.id: a.name for a in db.scalars(select(AreaOfInterest).where(
        AreaOfInterest.id.in_({r.area_id for r in rows})))} if rows else {}
    # A lista não precisa transferir as prévias PNG nem os polígonos de cada entrega.
    results = []
    for r in rows:
        if r.area_id not in names:
            continue
        entry = coleta.request_dict(r, names[r.area_id])
        entry["entregas"] = [{k: v for k, v in item.items() if k not in ("scl", "recorte")} for item in r.deliveries]
        results.append(entry)
    return results


@router.post("/pedidos", status_code=201)
def create_observation_request(body: RequestIn, db: Session = Depends(get_db),
                               user: User = Depends(require("analyst"))):
    a = _aoi(db, user, body.area_id)
    r = coleta.create(db, user, a, body.pergunta, body.prioridade, body.horas, body.nuvens_max, body.nota,
                      body.cobertura_min)
    return coleta.request_dict(r, a.name)


@router.get("/pedidos/{req_id}")
def observation_request(req_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    r, a = _request(db, user, req_id)
    return coleta.request_dict(r, a.name)


@router.post("/pedidos/{req_id}/replanejar")
def replan_observation_request(req_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    r, a = _request(db, user, req_id)
    return coleta.request_dict(coleta.replan(db, user, r, a), a.name)


@router.post("/pedidos/{req_id}/conferir")
def check_observation_request(req_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    r, a = _request(db, user, req_id)
    return coleta.check(db, user, r, a)


@router.post("/pedidos/{req_id}/entregas")
def deliver_observation_request(req_id: int, body: DeliveryIn, db: Session = Depends(get_db),
                                user: User = Depends(require("analyst"))):
    r, a = _request(db, user, req_id)
    return coleta.request_dict(coleta.deliver(db, user, r, body.model_dump()), a.name)


@router.post("/pedidos/{req_id}/transicao")
def observation_request_transition(req_id: int, body: RequestTransition, db: Session = Depends(get_db),
                                   user: User = Depends(require("analyst"))):
    r, a = _request(db, user, req_id)
    return coleta.request_dict(coleta.transition(db, user, r, body.status, body.version, body.note), a.name)


# --------------------------------------------------------------------------- exercício
@router.post("/exercicio", status_code=201)
def start_exercise(minutos: int = Query(30, ge=5, le=240), db: Session = Depends(get_db),
                   user: User = Depends(require("analyst"))):
    return exercise.start(db, user, minutos)


@router.post("/exercicio/avancar")
def tick_exercise(t: str | None = None, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    n = exercise.tick(db, _time(t))
    alerts = cop.periodic_alerts(db, _time(t))
    return {"observacoes": n, "alertas": alerts}


@router.delete("/exercicio")
def stop_exercise(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return exercise.stop(db)


# --------------------------------------------------------------------------- fluxo ao vivo
def _poll(user: User, since: datetime) -> dict[str, Any]:
    with SessionLocal() as db:
        return cop.changes(db, user, since)


@router.get("/fluxo")
async def stream(request: Request, desde: str | None = None, uma_vez: bool = False,
                 user: User = Depends(current_user)):
    """Server-sent events com trilhas atualizadas e alertas novos a cada 2 s (use fetch com cabeçalho de token)."""
    since = _time(desde) or cop.now() - timedelta(seconds=5)

    async def events():
        nonlocal since
        while True:
            now = cop.now()
            data = await run_in_threadpool(_poll, user, since)
            since = now
            yield f"event: atualizacao\ndata: {json.dumps({'t': cop.iso(now), **data}, default=str)}\n\n"
            if uma_vez or await request.is_disconnected():
                return
            await asyncio.sleep(2)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/alertas/contagem")
def alert_counts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    ok = cop._visible(db, user)
    rows = db.scalars(select(CopAlert).where(CopAlert.status.in_(["novo", "em_analise"])))
    out: dict[str, int] = {}
    for a in rows:
        if ok(a.markings):
            out[a.severity] = out.get(a.severity, 0) + 1
    return out


# --------------------------------------------------------------------------- passagem de plantão
class BriefScene(SceneIn):
    cor_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class BriefIn(BaseModel):
    area_id: int
    revisao: str = Field(pattern=r"^[0-9a-f]{64}$")
    projeto: int | None = None
    pergunta: Literal["desmatamento", "fogo", "alagamento", "mudanca"]
    cobertura_min: float = Field(90, ge=0, le=100)
    nuvens_max: float = Field(60, ge=0, le=100)
    cenas: list[BriefScene] = Field(min_length=1, max_length=2)
    nota: str = Field(min_length=5, max_length=1500)


class BriefNote(BaseModel):
    nota: str = Field(min_length=5, max_length=1500)
    versao: int = Field(ge=1)


@router.post("/plantao", status_code=201)
def save_brief(body: BriefIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return observation_briefs.save(db, user, _aoi(db, user, body.area_id), body.model_dump())


@router.get("/plantao")
def list_briefs(db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return observation_briefs.recent(db, user)


@router.get("/plantao/{key}")
def get_brief(key: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return observation_briefs.detail(db, user, key)


@router.post("/plantao/{key}/notas")
def add_brief_note(key: int, body: BriefNote, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return observation_briefs.detail(db, user, key, body.nota, body.versao)
