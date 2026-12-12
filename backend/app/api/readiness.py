"""Salas de continuidade. O navegador recebe apenas cortes liberados."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..auth import User, current_user
from ..config import get_settings
from ..db import get_db
from ..models import ReadinessRoom as Room
from ..models import utcnow
from ..services import incidents
from ..services import readiness as r
from ..services.provenance import iso
from ..services.twins import Strict
from .studio import _commit, _get

router = APIRouter(prefix="/api/projects/{project_id}/readiness")
Id = Annotated[int, Field(strict=True, gt=0)]
Text = Annotated[str, Field(min_length=1, max_length=500, pattern=r"^[^\x00]+$")]


def member(response: Response, user: User = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    if user.username == "automacao":
        raise HTTPException(403, "A sala requer uma conta pessoal.")
    return user


class Start(Strict):
    title: str = Field(min_length=3, max_length=100, pattern=r"^[^\x00]+$")
    mode: Literal["project", "health", "industry"]
    units: list[Id] = Field(default_factory=list, max_length=12)


class Moment(Strict):
    frame: Id


class Command(Moment):
    action: Literal["advance", "pause", "resume", "close"]
    version: Id


class Note(Moment):
    ref: str = Field(max_length=12)
    text: Text


class Report(r.Claims):
    frame: Id


class Review(Moment):
    report: Id
    decision: Literal["accepted", "returned"]
    text: Text


def summary(room):
    return dict(
        id=room.id,
        mode=room.mode,
        title=room.title,
        owner=room.owner,
        version=room.version,
        status=room.status,
        at=iso(room.updated_at),
    )


def entry(room, user, kind, **extra):
    return dict(
        id=room.version,
        kind=kind,
        frame=len(room.frames),
        author=user.username,
        at=iso(room.updated_at),
        **extra,
    )


def response(room, user, writable):
    project = room.mode == "project"
    return dict(
        **summary(room),
        owner_controls=room.owner == user.username and writable,
        writable=writable,
        independent=get_settings().auth_enabled,
        me=user.username,
        limit=32 if project else len(r.EXERCISES[room.mode]["stages"]),
        frames=room.frames,
        events=room.journal,
        graphs=[r.graph(frame, room.journal) for frame in room.frames],
        types=r.TYPES,
    )


@router.get("")
def index(
    project_id: int,
    before: int | None = Query(default=None, gt=0),
    user: User = Depends(member),
    db: Session = Depends(get_db),
):
    incidents.access(db, project_id, user)
    stmt = select(Room).where(Room.project_id == project_id)
    if before:
        stmt = stmt.where(Room.id < before)
    rooms = db.scalars(stmt.order_by(Room.id.desc()).limit(31)).all()
    return dict(
        items=[summary(item) for item in rooms[:30]],
        more=len(rooms) > 30,
        scenarios={key: value["name"] for key, value in r.EXERCISES.items()},
    )


@router.post("", status_code=201)
def start(project_id: int, body: Start, user: User = Depends(member), db: Session = Depends(get_db)):
    incidents.access(db, project_id, user, write=True)
    if body.mode != "project" and body.units:
        raise HTTPException(422, "O exercício não aceita unidades do projeto.")
    frame = r.snapshot(db, project_id, body.mode, 0, body.units)
    room = Room(
        title=body.title,
        project_id=project_id,
        owner=user.username,
        mode=body.mode,
        frames=[frame],
        status="active",
        version=1,
        updated_at=utcnow(),
    )
    room.journal = [entry(room, user, "open")]
    db.add(room)
    _commit(db)
    return summary(room)


@router.get("/{key}")
def detail(
    project_id: int,
    key: int,
    known: int = Query(0, ge=0),
    user: User = Depends(member),
    db: Session = Depends(get_db),
):
    incidents.access(db, project_id, user)
    item = _get(db, Room, key, project_id)
    writable = incidents.can_edit(db, project_id, user)
    if known == item.version:
        return dict(
            unchanged=True,
            version=item.version,
            writable=writable,
            me=user.username,
            owner_controls=item.owner == user.username and writable,
            independent=get_settings().auth_enabled,
        )
    # Carrega versão e conteúdo no mesmo SELECT mesmo se o instrutor avançou entre consultas.
    db.refresh(item, attribute_names=["frames", "journal", "version", "status", "updated_at"])
    return response(item, user, writable)


def current(db, project_id, key, user, frame, control=None):
    incidents.access(db, project_id, user, write=True)
    if control is None:
        item = _get(db, Room, key, project_id)
        db.refresh(item, attribute_names=["frames", "version", "status"])
    else:
        # Reserva uma sequência dentro da transação. Escritas concorrentes leem o diário
        # já confirmado. Qualquer rejeição desfaz a reserva ao fechar a sessão.
        item = db.scalar(
            update(Room)
            .where(Room.id == key, Room.project_id == project_id)
            .values(version=Room.version + 1, updated_at=utcnow())
            .returning(Room)
        )
        if not item:
            raise HTTPException(404, "Sala indisponível.")
    if frame != len(item.frames) or item.status == "closed":
        raise HTTPException(409, "O corte mudou ou a sala encerrou. Confira o novo quadro.")
    if not control and item.status != "active":
        raise HTTPException(409, "Sala pausada pela coordenação.")
    if not control and len(item.journal) >= 400:
        raise HTTPException(409, "Limite do diário atingido. Encerre esta sala e abra outra.")
    return item


def append(db, item, user, kind, **payload):
    event = entry(item, user, kind, **payload)
    item.journal = [*item.journal, event]
    _commit(db)
    return event


@router.post("/{key}/control")
def control(
    project_id: int, key: int, body: Command, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame, True)
    if item.owner != user.username:
        raise HTTPException(403, "Só quem abriu a sala pode conduzir a sessão.")
    if body.version != item.version - 1:
        raise HTTPException(409, "Novas contribuições recebidas. Leia o diário antes de continuar.")
    if body.action == "advance":
        if item.status != "active" or len(item.frames) >= 32:
            raise HTTPException(409, "Não é possível liberar outro corte agora.")
        previous = item.frames[-1]["rows"]
        ids = [x["twin"] for x in previous] if item.mode == "project" else []
        frame = r.snapshot(db, project_id, item.mode, len(item.frames), ids)
        if previous and ids and [x["version"] for x in previous] == [x["version"] for x in frame["rows"]]:
            raise HTTPException(409, "As unidades não mudaram desde o último corte.")
        item.frames = [*item.frames, frame]
    elif body.action == "close":
        item.status = "closed"
    elif body.action == "pause" and item.status == "active":
        item.status = "paused"
    elif body.action == "resume" and item.status == "paused":
        item.status = "active"
    else:
        raise HTTPException(409, "Transição indisponível.")
    return append(db, item, user, body.action)


@router.post("/{key}/notes")
def note(project_id: int, key: int, body: Note, user: User = Depends(member), db: Session = Depends(get_db)):
    item = current(db, project_id, key, user, body.frame, False)
    if not any(row["ref"] == body.ref for row in item.frames[-1]["rows"]):
        raise HTTPException(422, "Indique uma medição do corte atual.")
    return append(db, item, user, "note", ref=body.ref, text=body.text)


@router.post("/{key}/ack")
def acknowledge(
    project_id: int, key: int, body: Moment, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame, False)
    if any(
        e["kind"] == "ack" and e["frame"] == body.frame and e["author"] == user.username for e in item.journal
    ):
        raise HTTPException(409, "A leitura já foi confirmada.")
    return append(db, item, user, "ack")


@router.post("/{key}/suggest")
def suggest(
    project_id: int, key: int, body: Moment, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame)
    frame = item.frames[-1]
    db.rollback()  # Não reter conexão durante a inferência.
    return r.propose(frame)


@router.post("/{key}/evaluate")
def evaluate(
    project_id: int, key: int, body: Report, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame)
    return r.grade(item.frames[-1], body)


@router.post("/{key}/reports", status_code=201)
def submit(
    project_id: int, key: int, body: Report, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame, False)
    if not body.rows:
        raise HTTPException(422, "Informe ao menos uma conclusão.")
    if sum(e["kind"] == "report" for e in item.journal) >= 64:
        raise HTTPException(409, "Limite de relatórios atingido.")
    return append(
        db, item, user, "report", rows=body.model_dump()["rows"], evaluation=r.grade(item.frames[-1], body)
    )


@router.post("/{key}/reviews")
def review(
    project_id: int, key: int, body: Review, user: User = Depends(member), db: Session = Depends(get_db)
):
    item = current(db, project_id, key, user, body.frame, False)
    report = next(
        (
            e
            for e in item.journal
            if e["id"] == body.report and e["kind"] == "report" and e["frame"] == body.frame
        ),
        None,
    )
    if not report:
        raise HTTPException(404, "Relatório indisponível no corte.")
    if any(e.get("report") == body.report for e in item.journal):
        raise HTTPException(409, "Já há um parecer para este relatório.")
    if get_settings().auth_enabled and report["author"] == user.username:
        raise HTTPException(403, "Peça a outra conta do projeto para revisar.")
    if body.decision == "accepted" and report["evaluation"]["score"] != 100:
        raise HTTPException(409, "As divergências impedem o aceite. Registre outra versão.")
    return append(
        db,
        item,
        user,
        "review",
        report=body.report,
        decision=body.decision,
        text=body.text,
        independent=get_settings().auth_enabled,
    )
