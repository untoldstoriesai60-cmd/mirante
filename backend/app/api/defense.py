"""Treinamento de apoio civil. Aceita apenas contagens fictícias de kits de higiene."""

import hashlib
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, current_user
from ..config import get_settings
from ..db import get_db
from ..models import ReliefExercise, utcnow
from ..services.incidents import access
from ..services.provenance import iso
from ..services.twins import Strict
from .studio import _commit, _get


def member(response: Response, user: User = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    if user.username == "automacao":
        raise HTTPException(403, "A oficina requer uma conta pessoal.")
    return user


router = APIRouter(prefix="/api/projects/{project_id}/relief-exercises")
Count = Annotated[int, Field(strict=True, ge=0, le=100000)]
Week = Annotated[list[Count], Field(min_length=7, max_length=7)]


class Premises(Strict):
    format: Literal["mirante.kits/v1"]
    opening: Count
    demand: Week
    receipts: Week
    extra: Count
    day: int = Field(strict=True, ge=1, le=7)


class Review(Strict):
    version: int = Field(strict=True, gt=0)
    finding: Literal["reproduced", "check_demand", "check_receipts", "check_balance"]


def calculate(data: Premises):
    """As entregas chegam antes da distribuição. O saldo passa para o dia seguinte."""
    days = []
    base = adjusted = data.opening
    for day, (demand, receipt) in enumerate(zip(data.demand, data.receipts, strict=True), 1):
        base += receipt
        adjusted += receipt + (data.extra if data.day == day else 0)
        days.append(
            {
                "day": day,
                "balance": max(0, adjusted - demand),
                "shortage": max(0, demand - adjusted),
                "baseline": max(0, demand - base),
            }
        )
        base = max(0, base - demand)
        adjusted = max(0, adjusted - demand)
    return {
        "days": days,
        "baseline": sum(d["baseline"] for d in days),
        "shortage": sum(d["shortage"] for d in days),
        "balance": adjusted,
    }


def describe(item):
    return {
        "id": item.id,
        "version": item.version,
        "fingerprint": item.fingerprint,
        "author": item.author,
        "created_at": iso(item.created_at),
        "assumptions": item.assumptions,
        "result": item.result,
        "review": item.review,
    }


@router.get("")
def history(
    project_id: int,
    before: int | None = Query(default=None, gt=0),
    user: User = Depends(member),
    db: Session = Depends(get_db),
):
    access(db, project_id, user)
    query = select(ReliefExercise).where(ReliefExercise.project_id == project_id)
    if before is not None:
        query = query.where(ReliefExercise.id < before)
    records = db.scalars(query.order_by(ReliefExercise.id.desc()).limit(21)).all()
    return {
        "items": [describe(item) for item in records[:20]],
        "more": len(records) > 20,
        "independent": get_settings().auth_enabled,
    }


@router.post("", status_code=201)
def save(project_id: int, body: Premises, user: User = Depends(member), db: Session = Depends(get_db)):
    access(db, project_id, user, write=True)
    data = body.model_dump()
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    previous = db.scalar(
        select(ReliefExercise.id).where(
            ReliefExercise.project_id == project_id,
            ReliefExercise.fingerprint == digest,
        )
    )
    if previous is not None:
        raise HTTPException(409, f"Rodada {previous} já registrada com estas premissas.")
    item = ReliefExercise(
        project_id=project_id,
        fingerprint=digest,
        assumptions=data,
        result=calculate(body),
        author=user.username,
    )
    db.add(item)
    _commit(db)
    return describe(item)


@router.post("/{key}/review")
def review(
    project_id: int,
    key: int,
    body: Review,
    user: User = Depends(member),
    db: Session = Depends(get_db),
):
    access(db, project_id, user, write=True)
    item = _get(db, ReliefExercise, key, project_id)
    if item.review or body.version != item.version:
        raise HTTPException(409, "Rodada já revisada ou desatualizada. Atualize o histórico.")
    if get_settings().auth_enabled and item.author == user.username:
        raise HTTPException(403, "A revisão requer outra conta com permissão de escrita.")
    item.review = {
        "finding": body.finding,
        "reviewer": user.username,
        "at": iso(utcnow()),
        "independent": item.author != user.username and get_settings().auth_enabled,
    }
    _commit(db)
    return describe(item)
