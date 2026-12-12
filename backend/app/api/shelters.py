"""Sala de situação para exercícios de proteção civil."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..config import get_settings
from ..db import get_db
from ..models import ShelterPlan, utcnow
from ..services import shelters
from ..services.incidents import access
from ..services.provenance import iso
from ..services.twins import Strict
from .defense import member
from .studio import _commit, _get

router = APIRouter(prefix="/api/projects/{project_id}/shelter-plans")


class Save(Strict):
    plan: shelters.Plan
    parent: int | None = Field(None, strict=True, gt=0)


class Confirm(Strict):
    version: int = Field(strict=True, gt=0)
    checked_gaps: StrictBool


class Review(Confirm):
    decision: Literal["accepted", "capacity", "stock", "reports"]


def summary(item):
    return dict(
        id=item.id,
        version=item.version,
        author=item.author,
        created=iso(item.created_at),
        digest=item.digest,
        parent=item.parent_id,
        review=item.review,
        receipt=item.receipt,
        metrics={k: v for k, v in item.result.items() if k != "frames"},
        count=len(item.plan["entries"]),
        fingerprint=item.plan["fingerprint"],
    )


@router.get("/scenario")
def scenario(project_id: int, user: User = Depends(member), db: Session = Depends(get_db)):
    access(db, project_id, user)
    return shelters.exercise()


@router.get("")
def history(
    project_id: int,
    before: int | None = Query(default=None, gt=0),
    user: User = Depends(member),
    db: Session = Depends(get_db),
):
    access(db, project_id, user)
    stmt = select(ShelterPlan).where(ShelterPlan.project_id == project_id)
    if before:
        stmt = stmt.where(ShelterPlan.id < before)
    plans = db.scalars(stmt.order_by(ShelterPlan.id.desc()).limit(21)).all()
    return dict(
        items=[summary(p) for p in plans[:20]], more=len(plans) > 20, independent=get_settings().auth_enabled
    )


@router.get("/{key}")
def detail(project_id: int, key: int, user: User = Depends(member), db: Session = Depends(get_db)):
    access(db, project_id, user)
    item = _get(db, ShelterPlan, key, project_id)
    return dict(**summary(item), plan=item.plan, result=item.result)


@router.post("", status_code=201)
def save(project_id: int, body: Save, user: User = Depends(member), db: Session = Depends(get_db)):
    access(db, project_id, user, write=True)
    if not body.plan.entries:
        raise HTTPException(422, "Inclua ao menos uma decisão simulada.")
    if body.parent is not None:
        parent = _get(db, ShelterPlan, body.parent, project_id)
        if parent.plan["fingerprint"] != body.plan.fingerprint:
            raise HTTPException(409, "O plano original pertence a outra edição.")
    data = body.plan.model_dump()
    checksum = shelters.digest(data)
    previous = db.scalar(
        select(ShelterPlan.id).where(ShelterPlan.project_id == project_id, ShelterPlan.digest == checksum)
    )
    if previous:
        raise HTTPException(409, f"Plano #{previous} já contém estas decisões.")
    item = ShelterPlan(
        project_id=project_id,
        parent_id=body.parent,
        plan=data,
        digest=checksum,
        result=shelters.simulate(body.plan),
        author=user.username,
    )
    db.add(item)
    _commit(db)
    return summary(item)


def check(item, body):
    if item.version != body.version:
        raise HTTPException(409, "Plano desatualizado. Reabra o registro.")
    if item.result["absent"] and not body.checked_gaps:
        raise HTTPException(422, "Confira os horários sem informação antes de confirmar.")


@router.post("/{key}/review")
def review(
    project_id: int, key: int, body: Review, user: User = Depends(member), db: Session = Depends(get_db)
):
    access(db, project_id, user, write=True)
    item = _get(db, ShelterPlan, key, project_id)
    check(item, body)
    if item.review:
        raise HTTPException(409, "Este plano já foi revisado.")
    independent = get_settings().auth_enabled
    if independent and user.username == item.author:
        raise HTTPException(403, "A revisão exige outra conta de analista.")
    item.review = dict(
        by=user.username,
        at=iso(utcnow()),
        decision=body.decision,
        independent=independent,
        checked_gaps=body.checked_gaps,
    )
    _commit(db)
    return summary(item)


@router.post("/{key}/receive")
def receive(
    project_id: int, key: int, body: Confirm, user: User = Depends(member), db: Session = Depends(get_db)
):
    access(db, project_id, user, write=True)
    item = _get(db, ShelterPlan, key, project_id)
    check(item, body)
    if item.receipt or not item.review or item.review["decision"] != "accepted":
        raise HTTPException(409, "O plano precisa estar revisado, aceito e sem recebimento.")
    independent = get_settings().auth_enabled
    if independent and (not item.review["independent"] or item.review["by"] == user.username):
        raise HTTPException(
            403, "O recebimento exige revisão independente e uma conta diferente da revisora."
        )
    item.receipt = dict(
        by=user.username, at=iso(utcnow()), independent=independent, checked_gaps=body.checked_gaps
    )
    _commit(db)
    return summary(item)
