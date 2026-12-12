"""Aplicações setoriais, biblioteca de modelos e ações sobre gêmeos digitais."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..models import Entity, Extension, Facility, SavedView, Twin, TwinRecord
from ..services import incidents
from ..services import twins as t
from ..services.provenance import iso
from .studio import _commit, _get

router = APIRouter(prefix="/api/projects/{project_id}")


@router.get("/solutions")
def library(project_id: int, user: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    incidents.access(db, project_id, user)
    extra = db.scalars(select(Extension).where(Extension.project_id == project_id).order_by(Extension.id))
    return [{"manifest": m, "owner": None} for m in t.builtins().values()] + [
        {"manifest": e.manifest, "owner": e.owner} for e in extra
    ]


@router.post("/solutions/validate")
def validate_package(
    project_id: int, body: t.Manifest, user: User = Depends(require("analyst")), db: Session = Depends(get_db)
):
    incidents.access(db, project_id, user, write=True)
    return body


@router.post("/solutions", status_code=201)
def install(
    project_id: int, body: t.Manifest, user: User = Depends(require("analyst")), db: Session = Depends(get_db)
):
    incidents.access(db, project_id, user, write=True)
    if body.key in t.builtins():
        raise HTTPException(409, "Escolha uma chave diferente das soluções oficiais.")
    db.add(
        Extension(
            project_id=project_id,
            key=body.key,
            manifest=body.model_dump(exclude_defaults=True),
            owner=user.username,
        )
    )
    _commit(db)
    return body


@router.post("/solutions/{key}/app", status_code=201)
def create_app(
    project_id: int, key: str, user: User = Depends(require("analyst")), db: Session = Depends(get_db)
):
    incidents.access(db, project_id, user, write=True)
    m = t.manifest(db, project_id, key)
    view = SavedView(
        project_id=project_id,
        name=m.name,
        kind="application",
        shared=False,
        owner=user.username,
        items=[
            {"type": "intro", "text": m.guide, "wide": True},
            {"type": "twins", "sector": m.key, "title": m.object, "wide": True},
            *[i.model_dump() for i in m.items],
        ],
    )
    db.add(view)
    _commit(db)
    return {"id": view.id}


@router.get("/twins")
def twins(
    project_id: int, sector: str = "", user: User = Depends(require("viewer")), db: Session = Depends(get_db)
):
    incidents.access(db, project_id, user)
    q = select(Twin).where(Twin.project_id == project_id)
    if sector:
        q = q.where(Twin.sector == sector)
    return [t.state(row) for row in db.scalars(q.order_by(Twin.id.desc()))]


@router.post("/twins", status_code=201)
def create_twin(
    project_id: int, body: t.NewTwin, user: User = Depends(require("analyst")), db: Session = Depends(get_db)
):
    incidents.access(db, project_id, user, write=True)
    m = t.manifest(db, project_id, body.sector)
    if m.exercise and (body.entity or body.facility):
        raise HTTPException(422, "Use dados fictícios sem vincular cadastros ao exercício.")
    context = {"unit": m.unit, "uf": body.uf}
    if m.exercise:
        context["exercise"] = True
    if body.entity:
        entity = db.get(Entity, body.entity)
        if not entity:
            raise HTTPException(404, "Entidade não encontrada.")
        context.update(entity=entity.id, origin=entity.name, source=entity.source)
    if body.facility:
        facility = _get(db, Facility, body.facility, project_id)
        context.update(
            facility=facility.id,
            origin=facility.profile["name"],
            uf=facility.profile["uf"],
            source="Cadastro do projeto",
        )
    item = Twin(
        project_id=project_id,
        name=body.name,
        sector=m.key,
        capacity=body.capacity,
        demand=body.demand,
        context=context,
    )
    db.add(item)
    # O identificador do novo gêmeo é necessário no primeiro registro da mesma transação.
    from sqlalchemy.exc import IntegrityError

    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Já existe um gêmeo com este nome na solução.") from exc
    t.log_record(db, item, "created", user.username, body.note, {"before": [], "after": [t.state(item)]})
    _commit(db)
    return t.state(item)


@router.get("/twins/{key}/records")
def records(
    project_id: int,
    key: int,
    before: int | None = None,
    user: User = Depends(require("viewer")),
    db: Session = Depends(get_db),
):
    incidents.access(db, project_id, user)
    _get(db, Twin, key, project_id)
    q = select(TwinRecord).where(TwinRecord.twin_id == key)
    if before:
        q = q.where(TwinRecord.id < before)
    return [
        {"id": r.id, "kind": r.kind, "at": iso(r.at), "actor": r.actor, "note": r.note, **r.detail}
        for r in db.scalars(q.order_by(TwinRecord.id.desc()).limit(30))
    ]


@router.post("/twins/{key}/actions")
def act(
    project_id: int,
    key: int,
    body: t.Command,
    commit: bool = False,
    user: User = Depends(require("analyst")),
    db: Session = Depends(get_db),
):
    incidents.access(db, project_id, user, write=True)
    item = _get(db, Twin, key, project_id)
    if body.action not in t.manifest(db, project_id, item.sector).actions:
        raise HTTPException(403, "Ação desativada para esta solução.")
    other = _get(db, Twin, body.target, project_id) if body.target else None
    result = t.effect(item, body, other)
    if commit:
        for idx, obj in enumerate([item, other] if other else [item]):
            next_state = result["after"][idx]
            obj.capacity, obj.demand, obj.active = (
                next_state["capacity"],
                next_state["demand"],
                next_state["active"],
            )
            t.log_record(db, obj, body.action, user.username, body.note, result)
        _commit(db)
    return {"committed": commit, **result}


@router.post("/twins/{key}/simulate")
def simulate(
    project_id: int,
    key: int,
    body: t.Scenario,
    save: bool = Query(False),
    user: User = Depends(require("viewer")),
    db: Session = Depends(get_db),
):
    incidents.access(db, project_id, user, write=save)
    item = _get(db, Twin, key, project_id)
    result = t.simulate(item, body)
    if save:
        if not body.name:
            raise HTTPException(422, "Dê um nome à simulação.")
        t.log_record(db, item, "scenario", user.username, body.name, {"scenario": result})
        _commit(db)
    return result
