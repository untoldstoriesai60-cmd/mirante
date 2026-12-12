"""Painéis pessoais e de equipe, pipelines de projeto e decisões humanas."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..auth import User, require
from ..config import get_settings
from ..connectors import CONNECTORS
from ..db import get_db
from ..models import PipelineRun, SavedView
from ..services import incidents, operations
from ..services.provenance import iso
from ..services.territory import EventScope

router = APIRouter(prefix="/api/projects/{project_id}")
ViewKind = Literal["dashboard", "pipeline", "territory", "application"]


class Block(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Collect(Block):
    type: Literal["collect"]
    connector: str
    params: dict[str, str] = {}


class Quality(Block):
    type: Literal["quality"]
    minimum: int = Field(ge=1, le=10000000)


class Threshold(Block):
    type: Literal["threshold"]
    indicator: str = Field(min_length=1, max_length=80)
    entity: str = Field("pais:BR", min_length=1, max_length=160)
    op: Literal[">=", "<="]
    value: float


class Approval(Block):
    type: Literal["approval"]
    note: str = Field(min_length=1, max_length=500)


class Claim(Block):
    type: Literal["claim"]
    minimum: float = Field(ge=0, le=100)


class Widget(Block):
    type: Literal["summary", "cases", "runs", "chart", "decisions", "risk"]
    wide: bool = False
    indicator: str = Field("", max_length=80)
    entity: str = Field("pais:BR", min_length=1, max_length=160)


class AppBlock(Block):
    type: Literal["intro", "alerts", "facilities", "events", "cases", "documents", "contracts", "twins"]
    sector: str = Field("", max_length=50)
    title: str = Field("", max_length=100)
    text: str = Field("", max_length=800)
    wide: bool = False
    uf: str = ""
    kind: str = Field("", max_length=40)


class ViewInput(Block):
    kind: ViewKind
    name: str = Field(min_length=1, max_length=100)
    shared: bool = False
    items: list[dict] = Field(min_length=1, max_length=12)
    version: int | None = None


class Decision(Block):
    version: int
    approve: bool
    note: str = Field(min_length=1, max_length=800)


def _commit(db: Session):
    try:
        db.commit()
    except StaleDataError as exc:
        db.rollback()
        raise HTTPException(409, "O registro mudou. Atualize a página.") from exc


def _validate(body: ViewInput):
    if not body.name.strip():
        raise HTTPException(422, "Dê um nome para salvar.")
    if body.kind == "application":
        try:
            blocks = [AppBlock.model_validate(item) for item in body.items]
            for block in blocks:
                EventScope(uf=block.uf)
            return [block.model_dump() for block in blocks]
        except ValidationError as exc:
            raise HTTPException(422, "Confira os componentes do aplicativo.") from exc
    if body.kind == "territory":
        if len(body.items) != 1:
            raise HTTPException(422, "Salve um recorte por vez.")
        try:
            scope = EventScope.model_validate(body.items[0])
        except ValidationError as exc:
            raise HTTPException(422, "Confira o período e a UF do recorte.") from exc
        return [scope.model_dump(mode="json", exclude_none=True)]
    items = []
    blocks = {"collect": Collect, "quality": Quality, "threshold": Threshold, "approval": Approval, "claim": Claim}
    for i, raw in enumerate(body.items):
        try:
            schema = Widget if body.kind == "dashboard" else blocks[raw["type"]]
            block = schema.model_validate(raw)
        except (ValidationError, KeyError, TypeError) as exc:
            raise HTTPException(422, f"Confira os campos do bloco {i + 1}.") from exc
        if isinstance(block, Widget) and block.type == "chart" and not block.indicator:
            raise HTTPException(422, "Escolha o indicador do gráfico.")
        if isinstance(block, Collect):
            connector = CONNECTORS.get(block.connector)
            if not connector or not connector.run or connector.info.status != "ready":
                raise HTTPException(422, "Escolha um conector disponível.")
            if ("endpoint" in block.params or not set(block.params).issubset(connector.info.params)
                    or any(len(v) > 250 for v in block.params.values())):
                raise HTTPException(422, "Parâmetro de conector não permitido.")
        if isinstance(block, Quality) and (not items or items[-1]["type"] != "collect"):
            raise HTTPException(422, "A verificação de lote deve vir logo após uma coleta.")
        if isinstance(block, Approval) and not block.note.strip():
            raise HTTPException(422, "Explique a decisão solicitada.")
        if isinstance(block, Claim) and i != len(body.items) - 1:
            raise HTTPException(422, "A atribuição de caso deve ser o último bloco.")
        items.append(block.model_dump())
    return items


def _can_edit(view: SavedView, user: User, writable: bool) -> bool:
    if not view.shared:
        return view.owner == user.username
    return writable and (user.has("admin") or view.owner == user.username)


def _describe(v: SavedView, user: User, writable: bool):
    return {"id": v.id, "version": v.version, "name": v.name, "kind": v.kind, "owner": v.owner, "items": v.items,
            "shared": v.shared, "can_edit": _can_edit(v, user, writable)}


def _get(db: Session, project_id: int, view_id: int, user: User):
    incidents.access(db, project_id, user)
    view = db.get(SavedView, view_id)
    if (not view or view.project_id != project_id or
            (not view.shared and view.owner != user.username)):
        raise HTTPException(404, "Configuração não encontrada.")
    return view


@router.get("/views")
def views(project_id: int, kind: ViewKind, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    incidents.access(db, project_id, user)
    writable = incidents.can_edit(db, project_id, user)
    query = select(SavedView).where(SavedView.project_id == project_id, SavedView.kind == kind,
                                    or_(SavedView.shared, SavedView.owner == user.username))
    return [_describe(v, user, writable) for v in db.scalars(query.order_by(SavedView.id.desc()))]


def _write(db: Session, project_id: int, user: User, body: ViewInput, view: SavedView):
    shared = body.kind == "pipeline" or body.shared
    incidents.access(db, project_id, user, write=shared)
    view.name = body.name.strip()
    view.items = _validate(body)
    if body.kind == "application":
        from ..services.twins import manifest

        for block in view.items:
            if block["type"] == "twins":
                manifest(db, project_id, block["sector"])
    view.shared = shared
    db.add(view)
    _commit(db)
    return _describe(view, user, incidents.can_edit(db, project_id, user))


@router.post("/views", status_code=201)
def create_view(project_id: int, body: ViewInput, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    view = SavedView(project_id=project_id, kind=body.kind, owner=user.username)
    return _write(db, project_id, user, body, view)


@router.put("/views/{view_id}")
def edit_view(project_id: int, view_id: int, body: ViewInput, db: Session = Depends(get_db),
              user: User = Depends(require("viewer"))):
    view = _get(db, project_id, view_id, user)
    if not _can_edit(view, user, incidents.can_edit(db, project_id, user)):
        raise HTTPException(403, "Sem permissão de edição.")
    if view.kind != body.kind or view.version != body.version:
        raise HTTPException(409, "A configuração mudou. Abra novamente.")
    return _write(db, project_id, user, body, view)


@router.delete("/views/{view_id}")
def remove_view(project_id: int, view_id: int, version: int, db: Session = Depends(get_db),
                user: User = Depends(require("viewer"))):
    view = _get(db, project_id, view_id, user)
    if not _can_edit(view, user, incidents.can_edit(db, project_id, user)):
        raise HTTPException(403, "Sem permissão de exclusão.")
    if view.version != version:
        raise HTTPException(409, "A configuração mudou. Abra novamente.")
    db.delete(view)
    _commit(db)
    return {"ok": True}


def _can_decide(run: PipelineRun, user: User, writable: bool):
    independent = not get_settings().auth_enabled or run.actor != user.username
    return run.status == "pending" and writable and independent and user.username != "automacao"


def _run(run: PipelineRun, user: User, writable: bool):
    return {"id": run.id, "name": run.name, "actor": run.actor, "status": run.status, "version": run.version,
            "started_at": iso(run.started_at), "steps": run.steps, "history": run.history,
            "batch_id": run.batch_id, "proposal": run.proposal, "can_decide": _can_decide(run, user, writable)}


@router.get("/pipelines/runs")
def history(project_id: int, pending: bool = False, before: int | None = None, db: Session = Depends(get_db),
            user: User = Depends(require("viewer"))):
    incidents.access(db, project_id, user)
    writable = incidents.can_edit(db, project_id, user)
    query = select(PipelineRun).where(PipelineRun.project_id == project_id)
    if pending:
        query = query.where(PipelineRun.status == "pending")
    if before:
        query = query.where(PipelineRun.id < before)
    return [_run(run, user, writable) for run in db.scalars(query.order_by(PipelineRun.id.desc()).limit(30))]


@router.post("/pipelines/{view_id}/run", status_code=202)
def start(project_id: int, view_id: int, version: int = Query(ge=1), db: Session = Depends(get_db),
          user: User = Depends(require("analyst"))):
    incidents.access(db, project_id, user, write=True)
    view = _get(db, project_id, view_id, user)
    if view.kind != "pipeline" or view.version != version:
        raise HTTPException(409, "Confira a versão do pipeline.")
    run = PipelineRun(project_id=project_id, actor=user.username, name=view.name, steps=view.items,
                      history=[], status="running")
    operations.advance(db, run)
    db.add(run)
    _commit(db)
    return _run(run, user, True)


@router.post("/pipelines/runs/{run_id}/decision")
def decide(project_id: int, run_id: int, body: Decision, db: Session = Depends(get_db),
           user: User = Depends(require("analyst"))):
    incidents.access(db, project_id, user, write=True)
    run = db.get(PipelineRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(404, "Execução não encontrada.")
    if run.status != "pending" or run.version != body.version:
        raise HTTPException(409, "Esta decisão mudou. Confira o histórico.")
    if not _can_decide(run, user, True):
        raise HTTPException(403, "É preciso outro analista do projeto para revisar.")
    if not body.note.strip():
        raise HTTPException(422, "Justifique a decisão.")
    try:
        operations.decide(db, run, user, body.approve, body.note.strip())
        _commit(db)
    except StaleDataError as exc:
        db.rollback()
        raise HTTPException(409, "A proposta mudou durante a revisão.") from exc
    return _run(run, user, True)
