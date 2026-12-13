"""Marcações, habilitações, checkpoints, registro de acesso a dados pessoais e retenção."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import User, current_user, require
from ..db import get_db
from ..models import Entity
from ..platform_models import Checkpoint, Marking, MarkingGrant, PersonalDataAccess, RetentionPolicy
from ..services import security

router = APIRouter(prefix="/api/governanca", tags=["governança"])


def _marking(m: Marking) -> dict[str, Any]:
    return {"key": m.key, "label": m.label, "description": m.description, "category": m.category,
            "level": m.level, "color": m.color, "requires_checkpoint": m.requires_checkpoint}


@router.get("/marcacoes")
def markings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    clr = security.clearance(db, user)
    cat = security.catalog(db)
    counts = dict(db.execute(select(Entity.marking_key, func.count()).group_by(Entity.marking_key)).all())
    out = []
    for m in sorted(cat.values(), key=lambda x: (x.category, x.level, x.key)):
        d = _marking(m)
        d["granted"] = clr.can_see([m.key], cat)
        d["objects"] = sum(n for k, n in counts.items() if k and m.key in k.split("|"))
        out.append(d)
    return {"markings": out, "purposes": security.purposes(), "legal_bases": security.legal_bases(),
            "me": {"username": user.username, "level": clr.level, "controls": sorted(clr.controls),
                   "unrestricted": clr.unrestricted}}


class GrantIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    marking: str
    justification: str = Field(min_length=10, max_length=1000)


@router.get("/habilitacoes")
def grants(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    return [{"username": g.username, "marking": g.marking, "granted_by": g.granted_by,
             "granted_at": security._iso(g.granted_at), "justification": g.justification}
            for g in db.scalars(select(MarkingGrant).order_by(MarkingGrant.username, MarkingGrant.marking))]


@router.post("/habilitacoes", status_code=201)
def grant(body: GrantIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if db.get(Marking, body.marking.upper()) is None:
        raise HTTPException(404, "Marcação inexistente")
    key = (body.username, body.marking.upper())
    if db.get(MarkingGrant, key) is None:
        db.add(MarkingGrant(username=key[0], marking=key[1], granted_by=user.username,
                            justification=body.justification))
        db.commit()
    return {"ok": True}


@router.delete("/habilitacoes/{username}/{marking}")
def revoke(username: str, marking: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    g = db.get(MarkingGrant, (username, marking.upper()))
    if g:
        db.delete(g)
        db.commit()
    return {"ok": True}


class CheckpointIn(BaseModel):
    marking: str
    purpose: str
    legal_basis: str
    justification: str = Field(max_length=2000)
    reference: str = Field("", max_length=120)
    hours: int = Field(4, ge=1, le=12)


@router.post("/checkpoints", status_code=201)
def open_checkpoint(body: CheckpointIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    c = security.open_checkpoint(db, user, body.marking.upper(), body.purpose, body.legal_basis, body.justification,
                                 body.hours, body.reference)
    return security.checkpoint_dict(c)


@router.get("/checkpoints")
def list_checkpoints(mine: bool = True, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    stmt = select(Checkpoint).order_by(Checkpoint.id.desc()).limit(200)
    if mine or not user.has("admin"):
        stmt = stmt.where(Checkpoint.username == user.username)
    active = {c.id for c in security.active_checkpoints(db, user.username).values()}
    return [{**security.checkpoint_dict(c), "active": c.id in active} for c in db.scalars(stmt)]


@router.post("/checkpoints/{checkpoint_id}/encerrar")
def close_checkpoint(checkpoint_id: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    c = db.get(Checkpoint, checkpoint_id)
    if c is None or (c.username != user.username and not user.has("admin")):
        raise HTTPException(404, "Checkpoint não encontrado")
    c.revoked = True
    db.commit()
    return {"ok": True}


@router.get("/acessos")
def accesses(entity_id: str | None = None, username: str | None = None, limit: int = Query(200, le=2000),
             db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    stmt = select(PersonalDataAccess).order_by(PersonalDataAccess.id.desc()).limit(limit)
    if entity_id:
        stmt = stmt.where(PersonalDataAccess.entity_id == entity_id)
    if username:
        stmt = stmt.where(PersonalDataAccess.username == username)
    rows = list(db.scalars(stmt))
    cps = {c.id: c for c in db.scalars(select(Checkpoint).where(
        Checkpoint.id.in_({r.checkpoint_id for r in rows if r.checkpoint_id})))}
    return [{"id": r.id, "at": security._iso(r.at), "username": r.username, "entity_id": r.entity_id,
             "action": r.action, "detail": r.detail,
             "purpose": security.PURPOSES.get(cps[r.checkpoint_id].purpose) if r.checkpoint_id in cps else None,
             "justification": cps[r.checkpoint_id].justification if r.checkpoint_id in cps else None}
            for r in rows]


@router.get("/titular/{entity_id}")
def subject(entity_id: str, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    security.guard_entity(db, user, e, "relatorio_titular")
    return security.subject_report(db, e)


class RetentionIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    target: str = Field(pattern="^(entidade|acesso|trilha)$")
    type_key: str | None = None
    marking: str | None = None
    days: int = Field(ge=1, le=36500)
    action: str = Field(pattern="^(anonimizar|excluir)$")


def _policy(p: RetentionPolicy) -> dict[str, Any]:
    return {"id": p.id, "name": p.name, "target": p.target, "type_key": p.type_key, "marking": p.marking,
            "days": p.days, "action": p.action, "created_by": p.created_by,
            "last_run_at": security._iso(p.last_run_at), "last_result": p.last_result}


@router.get("/retencao")
def policies(db: Session = Depends(get_db), _: User = Depends(require("viewer"))):
    return [_policy(p) for p in db.scalars(select(RetentionPolicy).order_by(RetentionPolicy.id))]


@router.post("/retencao", status_code=201)
def create_policy(body: RetentionIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    if body.target != "entidade" and body.action != "excluir":
        raise HTTPException(422, "Registros de acesso e pontos de trilha só podem ser excluídos.")
    p = RetentionPolicy(**body.model_dump(), created_by=user.username)
    db.add(p)
    db.commit()
    return _policy(p)


@router.post("/retencao/{policy_id}/aplicar")
def run_policy(policy_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    p = db.get(RetentionPolicy, policy_id)
    if p is None:
        raise HTTPException(404, "Política não encontrada")
    return security.apply_retention(db, p)


class EntityMarkingsIn(BaseModel):
    markings: list[str]
    justification: str = Field(min_length=10, max_length=1000)


@router.put("/entidades/{entity_id}/marcacoes")
def set_entity_markings(entity_id: str, body: EntityMarkingsIn, db: Session = Depends(get_db),
                        user: User = Depends(require("analyst"))):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    cat = security.catalog(db)
    wanted = {m.upper() for m in body.markings}
    if unknown := wanted - set(cat):
        raise HTTPException(422, f"Marcações desconhecidas: {', '.join(sorted(unknown))}")
    clr = security.clearance(db, user)
    if not clr.can_see(e.markings or [], cat) or not clr.can_see(wanted, cat):
        raise HTTPException(403, "Você só pode aplicar marcações que possui.")
    # Remover uma marcação exige administrador, como a permissão de ampliar acesso.
    if set(e.markings or []) - wanted and not user.has("admin"):
        raise HTTPException(403, "Somente administradores removem marcações.")
    security.replace_markings(e, wanted)
    db.commit()
    return {"id": e.id, "markings": e.markings}
