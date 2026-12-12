"""Ações locais com evidências de municípios, monitores e gêmeos do próprio projeto."""

import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from statistics import median
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, model_validator
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..config import get_settings
from ..db import get_db
from ..models import ProjectMember, ResearchRecord, Twin, Watch, WorkItem, utcnow
from ..services import incidents, municipal
from ..services.provenance import iso
from ..services.territory import STATES
from ..services.twins import Strict
from .studio import _commit, _get, _scoped

router = APIRouter()
root = "/api/projects/{project_id}/plans"
Text = Annotated[str, Field(min_length=1, max_length=800, pattern=r"^[^\x00]+$")]
Priority = Literal["normal", "high", "urgent"]
State = Literal["open", "doing", "review", "done"]
Origin = Literal["manual", "municipality", "monitor", "twin", "study"]
STEPS = {"open": {"doing"}, "doing": {"review"}, "review": {"doing", "done"}, "done": {"doing"}}


def today():
    return utcnow().astimezone(ZoneInfo("America/Sao_Paulo")).date()


@router.get("/api/atlas/municipalities")
def municipalities(uf: str, _: User = Depends(require("viewer"))):
    uf = uf.strip().upper()
    if uf not in STATES:
        raise HTTPException(422, "UF inválida.")
    return municipal.territory(uf)


class City(Strict):
    kind: Literal["municipality"]
    code: str = Field(pattern=r"^[0-9]{7}$")


class Change(Strict):
    kind: Literal["monitor"]
    revision: int = Field(gt=0)
    previous: int = Field(gt=0)
    record: Text


class Unit(Strict):
    kind: Literal["twin"]
    id: int = Field(gt=0)
    version: int = Field(gt=0)


class Study(Strict):
    kind: Literal["study"]
    id: int = Field(gt=0)


class Manual(Strict):
    kind: Literal["manual"]


class Schedule(Strict):
    assignee: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00]+$")
    due: date
    priority: Priority


Source = Annotated[City | Change | Unit | Manual | Study, Field(discriminator="kind")]


class Draft(Schedule):
    title: str = Field(min_length=3, max_length=140, pattern=r"^[^\x00]+$")
    note: Text
    source: Source


class Edit(Strict):
    version: int = Field(ge=1)
    note: Text
    action: Literal["move", "schedule", "comment"]
    state: State | None = None
    schedule: Schedule | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.action == "move") != (self.state is not None) or (self.action == "schedule") != (
            self.schedule is not None
        ):
            raise ValueError("Confira a ação e os campos enviados.")
        return self


def authorize(response, user, db, project_id, write=False):
    response.headers["Cache-Control"] = "private, no-store"
    if user.username == "automacao":
        raise HTTPException(403, "Use uma conta pessoal para gerenciar ações.")
    incidents.access(db, project_id, user, write=write)


def people(db, project_id, user):
    stmt = select(ProjectMember.username).where(
        ProjectMember.project_id == project_id, ProjectMember.role == "analyst"
    )
    return sorted(({user.username} | set(db.scalars(stmt))) - {"automacao"})


def set_schedule(db, item, schedule, user):
    if schedule.assignee not in people(db, item.project_id, user) and schedule.assignee != item.assignee:
        raise HTTPException(422, "Escolha um analista deste projeto.")
    if schedule.due != item.due and not today() <= schedule.due <= today() + timedelta(days=3650):
        raise HTTPException(422, "O prazo deve estar entre hoje e os próximos dez anos.")
    item.priority = schedule.priority
    item.assignee = schedule.assignee
    item.due = schedule.due


def evidence(db, project, source):
    context = source.model_dump()
    if isinstance(source, City):
        city = municipal.profiles().get(source.code)
        if not city:
            raise HTTPException(422, "Município desconhecido.")
        region = municipal.territory(city["uf"])["regions"][city["region"]]
        context.update(city=city, region=region, edition=municipal.EDITION)
    elif isinstance(source, Study):
        item = _get(db, ResearchRecord, source.id, project)
        if item.kind != "study":
            raise HTTPException(404, "Pesquisa indisponível no projeto.")
        context.update(**item.summary, note=item.payload["note"], at=iso(item.created_at))
    elif isinstance(source, Unit):
        twin = _get(db, Twin, source.id, project)
        if twin.context.get("exercise"):
            raise HTTPException(422, "Exercícios fictícios não podem originar ações de projeto.")
        if twin.version != source.version:
            raise HTTPException(409, "A unidade mudou. Reabra a ficha antes de criar a ação.")
        context.update(
            name=twin.name,
            sector=twin.sector,
            capacity=twin.capacity,
            demand=twin.demand,
            active=twin.active,
            updated=iso(twin.updated_at),
        )
    elif isinstance(source, Change):
        rev = _scoped(db, project, source.revision)
        base = _scoped(db, project, source.previous)
        if rev.watch_id != base.watch_id or rev.sequence <= base.sequence:
            raise HTTPException(422, "Selecione versões ordenadas do mesmo monitor.")
        before, after = base.snapshot.get(source.record), rev.snapshot.get(source.record)
        if before == after:
            raise HTTPException(422, "Não houve alteração desse registro na comparação.")
        monitor = db.get(Watch, rev.watch_id)
        context.update(
            monitor=monitor.id,
            name=monitor.name,
            before=before,
            after=after,
            start=iso(base.at),
            end=iso(rev.at),
            first=base.sequence,
            last=rev.sequence,
        )
    return context


def record(item, user, action, note):
    item.history = [
        *item.history,
        dict(
            actor=user.username,
            action=action,
            note=note,
            at=iso(utcnow()),
            state=item.state,
            priority=item.priority,
            due=item.due.isoformat(),
            assignee=item.assignee,
        ),
    ]


def show(item, day, detail=False):
    result = {
        k: getattr(item, k)
        for k in ("id", "title", "version", "kind", "state", "priority", "due", "assignee")
    }
    result["late"] = item.state != "done" and item.due < day
    if detail:
        result.update(history=item.history, source=item.evidence)
    return result


def totals(db, project_id, day):
    query = (
        select(WorkItem.state, func.count(), func.sum(case((WorkItem.due < day, 1), else_=0)))
        .where(WorkItem.project_id == project_id)
        .group_by(WorkItem.state)
    )
    counts = dict.fromkeys(STEPS, 0)
    counts["late"] = 0
    for state, n, late in db.execute(query):
        counts[state] = n
        if state != "done":
            counts["late"] += late
    return counts


def ranking():
    return (
        WorkItem.due,
        case((WorkItem.priority == "urgent", 0), (WorkItem.priority == "high", 1), else_=2),
        WorkItem.id.desc(),
    )


def upcoming(db, project_id):
    day = today()
    q = (
        select(WorkItem)
        .where(WorkItem.project_id == project_id, WorkItem.state != "done")
        .order_by(*ranking())
        .limit(3)
    )
    return {"counts": totals(db, project_id, day), "upcoming": [show(i, day) for i in db.scalars(q)]}


@router.get(root)
def board(
    project_id: int,
    response: Response,
    state: State | Literal["active", "all", "late"] = "active",
    mine: bool = False,
    kind: Origin | None = None,
    priority: Priority | None = None,
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require("viewer")),
):
    authorize(response, user, db, project_id)
    day = today()
    q = select(WorkItem).where(WorkItem.project_id == project_id)
    if state in ("active", "late"):
        q = q.where(WorkItem.state != "done")
        if state == "late":
            q = q.where(WorkItem.due < day)
    elif state != "all":
        q = q.where(WorkItem.state == state)
    if mine:
        q = q.where(WorkItem.assignee == user.username)
    if kind:
        q = q.where(WorkItem.kind == kind)
    if priority:
        q = q.where(WorkItem.priority == priority)
    page = list(db.scalars(q.order_by(WorkItem.state == "done", *ranking()).offset(offset).limit(31)))
    return {
        "items": [show(i, day) for i in page[:30]],
        "more": len(page) > 30,
        "today": day,
        "counts": totals(db, project_id, day),
        "people": people(db, project_id, user) if incidents.can_edit(db, project_id, user) else [],
    }


@router.get(root + "/results")
def results(
    project_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require("viewer")),
):
    """Contagens do projeto, sem pessoas nem campos livres. Janelas civis consecutivas."""
    authorize(response, user, db, project_id)
    zone = ZoneInfo("America/Sao_Paulo")
    tomorrow = today() + timedelta(days=1)
    periods = []
    for days in (0, 30):
        end = tomorrow - timedelta(days=days)
        start = end - timedelta(days=30)
        lo, hi = (datetime.combine(d, time.min, zone).astimezone(UTC) for d in (start, end))
        new = db.scalar(
            select(func.count())
            .select_from(WorkItem)
            .where(WorkItem.project_id == project_id, WorkItem.created_at >= lo, WorkItem.created_at < hi)
        )
        closed = select(WorkItem.created_at, WorkItem.completed_at, WorkItem.due, WorkItem.kind).where(
            WorkItem.project_id == project_id,
            WorkItem.state == "done",
            WorkItem.completed_at >= lo,
            WorkItem.completed_at < hi,
        )
        durations = []
        on_time = linked = 0
        for created, finished, due, kind in db.execute(closed):
            durations.append((finished - created).total_seconds() / 3600)
            if not finished.tzinfo:
                finished = finished.replace(tzinfo=UTC)
            on_time += int(finished.astimezone(zone).date() <= due)
            linked += int(kind != "manual")
        periods.append(
            dict(
                start=start,
                end=end - timedelta(days=1),
                created=new,
                completed=len(durations),
                on_time=on_time,
                linked=linked,
                median_hours=round(median(durations), 2) if durations else None,
            )
        )
    return {"format": "mirante.resultados/v1", "timezone": zone.key, "periods": periods}


@router.get(root + "/{key}")
def detail(
    project_id: int,
    key: int,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require("viewer")),
):
    authorize(response, user, db, project_id)
    return show(_get(db, WorkItem, key, project_id), today(), True)


@router.post(root + "/preview")
def preview(
    project_id: int,
    source: Source,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require("analyst")),
):
    authorize(response, user, db, project_id, True)
    return evidence(db, project_id, source)


@router.post(root, status_code=201)
def create(
    project_id: int,
    body: Draft,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require("analyst")),
):
    authorize(response, user, db, project_id, True)
    context = evidence(db, project_id, body.source)
    item = WorkItem(
        project_id=project_id,
        title=body.title,
        state="open",
        history=[],
        kind=body.source.kind,
        evidence=context,
    )
    if isinstance(body.source, (Change, Study)):
        item.dedup = hashlib.sha256(json.dumps(body.source.model_dump(), sort_keys=True).encode()).hexdigest()
        duplicate = db.scalar(
            select(WorkItem.id).where(WorkItem.project_id == project_id, WorkItem.dedup == item.dedup)
        )
        if duplicate:
            raise HTTPException(409, f"Esta evidência já gerou a ação #{duplicate}.")
    set_schedule(db, item, body, user)
    record(item, user, "create", body.note)
    db.add(item)
    _commit(db)
    return show(item, today(), True)


@router.post(root + "/{key}")
def edit(
    project_id: int,
    key: int,
    body: Edit,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require("analyst")),
):
    authorize(response, user, db, project_id, True)
    item = _get(db, WorkItem, key, project_id)
    if item.version != body.version:
        raise HTTPException(409, "A ação mudou. Confira a versão atual antes de continuar.")
    if len(item.history) >= 500:
        raise HTTPException(409, "Limite de histórico atingido. Abra uma nova ação.")
    if body.state:
        if body.state not in STEPS[item.state]:
            raise HTTPException(409, "Mudança de etapa inválida.")
        if body.state == "done" and get_settings().auth_enabled:
            submitter = next(row["actor"] for row in reversed(item.history) if row["action"] == "move")
            if submitter == user.username:
                raise HTTPException(403, "A conclusão exige um segundo analista do projeto.")
        item.state = body.state
        item.completed_at = utcnow() if body.state == "done" else None
    if body.schedule:
        if item.state == "done":
            raise HTTPException(409, "Reabra a ação antes de mudar o planejamento.")
        set_schedule(db, item, body.schedule, user)
    record(item, user, body.action, body.note)
    _commit(db)
    return show(item, today(), True)
