"""Projetos, triagem e acesso às versões dos dados públicos."""

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..auth import User, require
from ..db import get_db
from ..models import Incident, Observation, Project, ProjectMember, SourceRecord, utcnow
from ..seed.base_data import UFS
from ..services import incidents, ingest, provenance

router = APIRouter(prefix="/api", dependencies=[Depends(require("viewer"))])


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    uf: str | None = None
    reference_date: date | None = None
    demo: bool = False


class Membership(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    role: Literal["viewer", "analyst"]


class Action(BaseModel):
    action: Literal["claim", "comment", "dismiss", "close"]
    note: str = Field(default="", max_length=2000)
    version: int = Field(ge=1)


def project_info(db: Session, project: Project, user: User) -> dict:
    result = {"id": project.id, "name": project.name, "uf": project.uf, "demo": project.demo,
              "reference_date": project.reference_date, "can_edit": incidents.can_edit(db, project.id, user)}
    if not project.demo:
        day = project.reference_date or utcnow().date()
        result["covered_days"] = db.scalar(select(func.count()).select_from(Observation).where(
            Observation.indicator == "inpe.focos", Observation.entity_id == "pais:BR",
            Observation.date.between(day - timedelta(days=6), day)))
    if user.has("admin"):
        result["members"] = [{"username": m.username, "role": m.role} for m in db.scalars(
            select(ProjectMember).where(ProjectMember.project_id == project.id).order_by(ProjectMember.username))]
    return result


@router.get("/projects")
def list_projects(db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return {"admin": user.has("admin"), "username": user.username,
            "projects": [project_info(db, p, user) for p in db.scalars(
                incidents.visible_projects(user).order_by(Project.id))],
            "sources": {k: ingest.freshness(db, k) for k in ingest.FRESHNESS}}


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if not body.name.strip() or body.uf and body.uf not in {row[0] for row in UFS}:
        raise HTTPException(422, "Confira o nome e a UF do projeto.")
    if body.reference_date and body.reference_date >= utcnow().date():
        raise HTTPException(422, "Escolha uma data anterior a hoje para a análise histórica.")
    project = Project(name=body.name.strip(), uf="PA" if body.demo else body.uf or None, demo=body.demo,
                      reference_date=incidents.DEMO_DATE if body.demo else body.reference_date)
    db.add(project)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Já existe um projeto com este nome.") from exc
    if project.demo:
        incidents.demo(db, project)
    else:
        incidents.synchronize(db, project)
    db.commit()
    return project_info(db, project, user)


@router.put("/projects/{project_id}/members")
def set_member(project_id: int, body: Membership, db: Session = Depends(get_db),
               user: User = Depends(require("admin"))):
    incidents.access(db, project_id, user)
    if not body.username.strip():
        raise HTTPException(422, "Informe o usuário do Keycloak.")
    db.merge(ProjectMember(project_id=project_id, username=body.username.strip(), role=body.role))
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "A lista de membros foi alterada. Atualize a página.") from exc
    return {"ok": True}


@router.delete("/projects/{project_id}/members/{username}")
def remove_member(project_id: int, username: str, db: Session = Depends(get_db),
                  user: User = Depends(require("admin"))):
    incidents.access(db, project_id, user)
    member = db.get(ProjectMember, (project_id, username))
    if member:
        db.delete(member)
        db.commit()
    return {"ok": True}


@router.post("/projects/{project_id}/collect", status_code=202)
def collect(project_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    project = incidents.access(db, project_id, user, write=True)
    if project.demo:
        raise HTTPException(400, "A simulação usa dados de exemplo.")
    params = {"dias": 7}
    if project.reference_date:
        params["data_fim"] = project.reference_date.isoformat()
    runs = ingest.enqueue(db, {"aneel_usinas": {}, "inpe_queimadas": params}, user.username)
    return {"runs": [run.id for run in runs]}


@router.get("/projects/{project_id}/cases")
def cases(project_id: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    incidents.access(db, project_id, user)
    query = select(Incident).where(Incident.project_id == project_id).order_by(Incident.updated_at.desc())
    return [incidents.summary(item) for item in db.scalars(query)]


def detail(db: Session, item: Incident, user: User) -> dict:
    editable = incidents.can_edit(db, item.project_id, user)
    return {**incidents.summary(item), "evidence": item.evidence, "history": incidents.history(db, item),
            "can_edit": editable,
            "can_finish": editable and (user.has("admin") or item.assignee in (None, user.username))}


@router.get("/cases/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return detail(db, incidents.find(db, case_id, user), user)


@router.post("/cases/{case_id}/actions")
def act(case_id: int, body: Action, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    item = incidents.find(db, case_id, user, write=True)
    incidents.change(db, item, user, body.action, body.note, body.version)
    try:
        db.commit()
    except StaleDataError as exc:
        db.rollback()
        raise HTTPException(409, "O caso mudou. Atualize a página.") from exc
    return detail(db, item, user)


@router.get("/cases/{case_id}/export")
def export_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))) -> Response:
    item = incidents.find(db, case_id, user)
    return JSONResponse(detail(db, item, user), headers={
        "Content-Disposition": f'attachment; filename="mirante-caso-{case_id}.json"', "Cache-Control": "no-store",
    })


@router.get("/provenance")
def versions(kind: Literal["entity", "event", "observation"], key: str, before: int | None = None,
             limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(SourceRecord).where(SourceRecord.kind == kind, SourceRecord.record_key == key)
    if before is not None:
        query = query.where(SourceRecord.id < before)
    return [{**provenance.describe(item), "snapshot": item.snapshot, "previous_value": item.previous_value}
            for item in db.scalars(query.order_by(SourceRecord.id.desc()).limit(limit))]
