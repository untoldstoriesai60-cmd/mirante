"""Consultas para as áreas de trabalho da mesma instância do Mirante."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..connectors.pncp import yesterday
from ..db import get_db
from ..models import (
    Event,
    Incident,
    Indicator,
    IngestionRun,
    Observation,
    Project,
    SavedView,
    SourceRecord,
    utcnow,
)
from ..services import copilot, edition, incidents, provenance
from ..services.territory import STATES, EventScope

router = APIRouter(prefix="/api", dependencies=[Depends(require("viewer"))])


@router.get("/instalacao")
def installation():
    """Edição, segmento, produtos e módulos desta instalação."""
    return edition.current().describe()


@router.get("/platform/overview")
def overview(request: Request, db: Session = Depends(get_db)):
    now = utcnow()
    totals = dict(db.execute(select(IngestionRun.status, func.count()).group_by(IngestionRun.status)).all())
    recent = dict(db.execute(select(IngestionRun.status, func.count())
                             .where(IngestionRun.finished_at >= now - timedelta(hours=24))
                             .group_by(IngestionRun.status)).all())
    worker = request.app.state.ingest_worker
    return {
        "checked_at": provenance.iso(now),
        "version": request.app.version,
        "worker": "online" if worker.is_alive() else "disabled" if worker.ident is None else "stopped",
        "queued": totals.get("queued", 0), "running": totals.get("running", 0),
        "success_24h": recent.get("success", 0), "errors_24h": recent.get("error", 0),
        "events": db.scalar(select(func.count()).select_from(Event)),
        "indicators": db.scalar(select(func.count()).select_from(Indicator)),
    }


GEO_LIMIT = 10000


class TimelineQuery(EventScope):
    page: int = Field(1, ge=1, le=1000000)
    project: int | None = Field(None, ge=1)


def _events(filters):
    return select(Event).where(*filters).order_by(Event.occurred_at.desc(), Event.id)


def _summary(e: Event):
    result = {"kind": e.kind, "title": e.title, "at": provenance.iso(e.occurred_at),
              "entity": e.entity_id, "source": e.source, "url": e.url}
    if e.kind == "bid":
        result.update({k: e.properties.get(k) for k in ("situacao", "abertura", "encerramento", "municipio", "valor_estimado")})
    if e.kind == "procurement":
        result.update({k: e.properties[k] for k in ("registros", "valor_global")})
    return result


@router.get("/atlas/states")
def states():
    return {"states": STATES}


@router.get("/atlas/timeline")
def timeline(scope: Annotated[TimelineQuery, Query()], db: Session = Depends(get_db),
             user: User = Depends(require("viewer"))):
    if scope.project:
        incidents.access(db, scope.project, user)
    filters, period = scope.resolve()
    size = 30
    counts = dict(db.execute(select(Event.kind, func.count()).where(*filters).group_by(Event.kind)).all())
    total = sum(counts.values())
    by_state = {}
    if total > GEO_LIMIT:
        measure = func.sum(Event.properties["registros"].as_integer()) if scope.kind == "procurement" else func.count()
        region = select(Event.entity_id, measure).where(*filters, Event.entity_id.like("uf:%")).group_by(Event.entity_id)
        by_state = {entity[3:]: value for entity, value in db.execute(region)}
    events = db.scalars(_events(filters).offset((scope.page - 1) * size).limit(size)).all()
    origins = provenance.latest(db, "event", {e.id for e in events})
    cases = defaultdict(list)
    fires = {e.id for e in events if e.kind == "fire"}
    if scope.project and fires:
        query = select(Incident).where(Incident.project_id == scope.project).order_by(Incident.id)
        for case in db.scalars(query.execution_options(yield_per=50)):
            for key in fires.intersection(f["id"] for f in case.evidence["evidencias"]["focos"]):
                cases[key].append({"id": case.id, "name": case.asset_name, "status": case.status})
    return {
        "states": STATES, "counts": counts, "total": total, "geo_limit": GEO_LIMIT, "by_state": by_state,
        "page_size": size, "period": period,
        "items": [{"id": e.id, **_summary(e), "cases": cases[e.id],
                   "run_id": origins.get(e.id, {}).get("run_id")} for e in events],
    }


@router.get("/atlas/events.geojson")
def geojson(scope: Annotated[EventScope, Query()], db: Session = Depends(get_db)):
    filters, period = scope.resolve()
    if db.scalar(select(func.count()).select_from(Event).where(*filters)) > GEO_LIMIT:
        raise HTTPException(422, "Mais de 10 mil eventos. Reduza o período ou filtre por UF e tipo.")
    events = db.scalars(_events(filters).limit(GEO_LIMIT + 1)).all()
    if len(events) > GEO_LIMIT:
        raise HTTPException(422, "A seleção mudou durante a consulta. Atualize os filtros.")
    origins = provenance.latest(db, "event", {e.id for e in events})
    features = []
    for e in events:
        point = None
        if e.lat is not None and e.lon is not None and -90 <= e.lat <= 90 and -180 <= e.lon <= 180:
            point = {"type": "Point", "coordinates": [e.lon, e.lat]}
        features.append({"type": "Feature", "id": e.id, "geometry": point,
                         "properties": {**_summary(e), "run_id": origins.get(e.id, {}).get("run_id")}})
    return {"type": "FeatureCollection", "period": period, "features": features}


@router.get("/analytics/contracts")
def contracts(day: date | None = None, db: Session = Depends(get_db)):
    dates = db.scalars(select(Observation.date).where(Observation.indicator == "pncp.contratos",
                       Observation.entity_id == "pais:BR").order_by(Observation.date.desc())).all()
    day = day or (dates[0] if dates else None)
    result = {"dates": dates, "day": day, "latest_allowed": yesterday()}
    if day not in dates:
        return {**result, "states": []}
    key = f"pncp.contratos|pais:BR|{day}"
    origin = provenance.latest(db, "observation", {key}).get(key)
    totals = dict(db.execute(select(Observation.indicator, Observation.value).where(
        Observation.indicator.in_(("pncp.contratos", "pncp.valor_global")),
        Observation.entity_id == "pais:BR", Observation.date == day)).all())
    events = db.scalars(select(Event).where(Event.id.in_([f"pncp:{day}:{uf}" for uf in STATES])).order_by(Event.id))
    states = [{"uf": e.entity_id[3:], "nome": STATES[e.entity_id[3:]], **e.properties} for e in events]
    return {**result, "states": states, "origin": origin, "registros": totals["pncp.contratos"],
            "valor_global": totals["pncp.valor_global"]}


def _point(db: Session, indicator: str, entity: str, day: date | None = None) -> Observation | None:
    query = select(Observation).where(Observation.indicator == indicator, Observation.entity_id == entity)
    if day:
        query = query.where(Observation.date == day)
    return db.scalar(query.order_by(Observation.date.desc()).limit(1))


@router.get("/analytics/lineage")
def lineage(indicator: str = Query(min_length=1, max_length=80), entity: str = Query("pais:BR", max_length=160),
            day: date | None = None, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    point = _point(db, indicator, entity, day)
    revisions = []
    if point:
        key = f"{indicator}|{entity}|{point.date}"
        versions = db.scalars(select(SourceRecord).where(SourceRecord.kind == "observation",
                              SourceRecord.record_key == key).order_by(SourceRecord.id.desc()).limit(10))
        revisions = [{**provenance.describe(v), "value": v.snapshot.get("value"),
                      "previous_value": v.previous_value} for v in versions]

    # O catálogo de indicadores é global. O vínculo de uso pode revelar um projeto ou painel privado.
    visible = incidents.visible_projects(user).with_only_columns(Project.id, maintain_column_froms=True)
    views = db.execute(select(SavedView, Project.name).join(Project, Project.id == SavedView.project_id)
                       .where(SavedView.kind.in_(("dashboard", "pipeline")), SavedView.project_id.in_(visible),
                              or_(SavedView.shared, SavedView.owner == user.username))
                       .order_by(Project.name, SavedView.name, SavedView.id))
    uses = []
    for view, project in views:
        blocks = [i for i, item in enumerate(view.items, 1)
                  if item["type"] in {"chart", "threshold"} and item["indicator"] == indicator and item["entity"] == entity]
        if blocks:
            uses.append({"id": view.id, "kind": view.kind, "name": view.name, "project": project,
                         "project_id": view.project_id, "blocks": blocks, "shared": view.shared})
    return {"point": {"date": point.date, "value": point.value} if point else None,
            "revisions": revisions, "uses": uses}


class Check(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    indicator: str = Field(min_length=1, max_length=80)
    entity: str = Field("pais:BR", min_length=1, max_length=160)


class Suite(BaseModel):
    checks: list[Check] = Field(min_length=1, max_length=5)


@router.post("/ai/evaluate")
def evaluate(body: Suite, db: Session = Depends(get_db)):
    """Mede a recuperação de evidências. A pergunta não recebe o gabarito nem invoca o modelo."""
    results = []
    for check in body.checks:
        if not check.question.strip():
            raise HTTPException(422, "Informe a pergunta de cada teste.")
        point = _point(db, check.indicator, check.entity)
        if not point:
            results.append({"status": "no_data", "evidence": [], "rank": None})
            continue
        _, refs = copilot.build_context(db, check.question)
        expected = f"{check.indicator}|{check.entity}|{point.date}"
        rank = next((n for n, ref in enumerate(refs, 1)
                     if ref["type"] == "observation" and ref["id"] == expected), None)
        results.append({"status": "matched" if rank else "missed", "rank": rank,
                        "expected": {"date": point.date, "value": point.value},
                        "evidence": [ref for ref in refs if ref["type"] == "observation"]})
    return {"checked_at": provenance.iso(utcnow()), "results": results}
