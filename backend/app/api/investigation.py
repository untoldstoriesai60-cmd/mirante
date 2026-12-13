"""Identificadores, resolução de entidades, Search Around, caminhos e dossiê."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..models import Entity
from ..platform_models import ResolutionCandidate
from ..services import identity, investigation, security

router = APIRouter(prefix="/api", tags=["investigação"])


@router.get("/identidade/esquemas")
def schemes(_: User = Depends(require("viewer"))):
    return identity.SCHEMES


@router.get("/identidade/buscar")
def find(esquema: str, valor: str, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    eid = identity.lookup(db, esquema, valor)
    if eid is None or not security.visible_ids(db, security.clearance(db, user), [eid]):
        raise HTTPException(404, "Nenhum objeto com esse identificador")
    return {"entity_id": eid, "canonical": identity.canonical_of(db, eid)}


class IdentifierIn(BaseModel):
    scheme: str
    value: str = Field(min_length=1, max_length=80)


@router.post("/entidades/{entity_id}/identificadores", status_code=201)
def add_identifier(entity_id: str, body: IdentifierIn, db: Session = Depends(get_db),
                   user: User = Depends(require("analyst"))):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    security.guard_entity(db, user, e, "editar")
    try:
        ident = identity.attach(db, entity_id, body.scheme, body.value, f"manual:{user.username}")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.commit()
    conflict = ident is not None and ident.entity_id != entity_id
    return {"entity_id": ident.entity_id if ident else entity_id, "conflict": conflict}


@router.get("/resolucao/candidatos")
def candidates(status: str = "pending", tipo: str | None = None, limit: int = Query(100, le=500),
               db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    stmt = select(ResolutionCandidate).where(ResolutionCandidate.status == status) \
        .order_by(ResolutionCandidate.score.desc(), ResolutionCandidate.id).limit(limit * 2)
    clr = security.clearance(db, user)
    out = []
    for c in db.scalars(stmt):
        if security.visible_ids(db, clr, [c.left_id, c.right_id]) != {c.left_id, c.right_id}:
            continue
        d = identity.candidate_dict(db, c)
        if tipo and d["left"]["type"] != tipo:
            continue
        present = security.presenter(db, user)
        for side in ("left", "right"):
            ent = db.get(Entity, d[side]["id"])
            if ent is not None:
                d[side] = present(ent, d[side])
        present.flush()
        out.append(d)
        if len(out) >= limit:
            break
    return out


class ScanIn(BaseModel):
    type: str
    threshold: float = Field(0.9, ge=0.5, le=1.0)


@router.post("/resolucao/varrer")
def scan(body: ScanIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return identity.scan(db, body.type, body.threshold)


class DecisionIn(BaseModel):
    accept: bool
    note: str = Field(max_length=1000)
    version: int
    canonical: str | None = None


def _candidate(db: Session, cid: int, user: User) -> ResolutionCandidate:
    c = db.get(ResolutionCandidate, cid)
    if c is None:
        raise HTTPException(404, "Candidato não encontrado")
    for eid in (c.left_id, c.right_id):
        security.guard_entity(db, user, db.get(Entity, eid), "resolver")
    return c


@router.post("/resolucao/{cid}/decidir")
def decide(cid: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    c = _candidate(db, cid, user)
    identity.decide(db, c, user.username, body.accept, body.note, body.version, body.canonical)
    return identity.candidate_dict(db, c)


class UndoIn(BaseModel):
    note: str = Field(max_length=1000)
    version: int


@router.post("/resolucao/{cid}/desfazer")
def undo(cid: int, body: UndoIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    c = _candidate(db, cid, user)
    identity.undo(db, c, user.username, body.note, body.version)
    return identity.candidate_dict(db, c)


class AroundIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=200)
    kinds: list[str] | None = None
    types: list[str] | None = None
    at: date | None = None
    limit: int = Field(300, ge=1, le=2000)
    expand: bool = True


@router.post("/search-around")
def around(body: AroundIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))) -> dict[str, Any]:
    return investigation.search_around(db, user, body.ids, kinds=body.kinds, types=body.types, at=body.at,
                                       limit=body.limit, expand=body.expand)


@router.get("/investigacao/caminho")
def shortest(a: str, b: str, max_depth: int = Query(6, ge=1, le=8), db: Session = Depends(get_db),
             user: User = Depends(require("viewer"))):
    return {"path": investigation.path(db, user, a, b, max_depth)}


@router.get("/dossie/{entity_id}")
def dossier(entity_id: str, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    try:
        return investigation.dossier(db, user, entity_id)
    except KeyError as exc:
        raise HTTPException(404, "Entidade não encontrada") from exc
