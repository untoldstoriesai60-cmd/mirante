"""Consultas para as áreas de trabalho da mesma instância do Mirante."""

from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..models import Event, Indicator, IngestionRun, Observation, Project, SavedView, SourceRecord, utcnow
from ..seed.base_data import UFS
from ..services import copilot, incidents, provenance

router = APIRouter(prefix="/api", dependencies=[Depends(require("viewer"))])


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


@router.get("/atlas/timeline")
def timeline(kind: str = Query("", max_length=40), uf: str = Query("", max_length=2),
             start: date | None = None, end: date | None = None, page: int = Query(1, ge=1, le=1000000),
             db: Session = Depends(get_db)):
    states = {code: name for code, _, name, *_ in UFS}
    if uf and uf not in states:
        raise HTTPException(422, "Selecione uma UF válida.")
    if start and end and start > end:
        raise HTTPException(422, "A data inicial deve vir antes da data final.")
    filters = []
    if kind:
        filters.append(Event.kind == kind)
    if uf:
        filters.append(Event.entity_id == f"uf:{uf}")
    if start:
        filters.append(Event.occurred_at >= datetime.combine(start, time.min, UTC))
    if end:
        filters.append(Event.occurred_at <= datetime.combine(end, time.max, UTC))
    size = 30
    counts = dict(db.execute(select(Event.kind, func.count()).where(*filters).group_by(Event.kind)).all())
    query = (select(Event).where(*filters).order_by(Event.occurred_at.desc(), Event.id)
             .offset((page - 1) * size).limit(size))
    events = db.scalars(query).all()
    origins = provenance.latest(db, "event", {e.id for e in events})
    return {
        "states": states, "counts": counts, "total": sum(counts.values()), "page_size": size,
        "items": [{"id": e.id, "kind": e.kind, "title": e.title, "at": provenance.iso(e.occurred_at),
                   "entity": e.entity_id, "source": e.source, "url": e.url,
                   "run_id": origins.get(e.id, {}).get("run_id")} for e in events],
    }


def _latest(db: Session, indicator: str, entity: str) -> Observation | None:
    return db.scalar(select(Observation).where(Observation.indicator == indicator, Observation.entity_id == entity)
                     .order_by(Observation.date.desc()).limit(1))


@router.get("/analytics/lineage")
def lineage(indicator: str = Query(min_length=1, max_length=80), entity: str = Query("pais:BR", max_length=160),
            db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    point = _latest(db, indicator, entity)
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
                       .where(SavedView.project_id.in_(visible), or_(SavedView.shared, SavedView.owner == user.username))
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
        point = _latest(db, check.indicator, check.entity)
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
