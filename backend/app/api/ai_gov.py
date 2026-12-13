"""Rotas da IA governada: registro de execuções, propostas da IA e avaliações de agentes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..edge_models import AIEval, AIRun
from ..services import ai_governance as gov

router = APIRouter(prefix="/api/ia")


@router.get("/execucoes")
def runs(limit: int = Query(100, le=500), tipo: str | None = None, usuario: str | None = None,
         db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    """Quem não é administrador vê só as próprias execuções."""
    if not user.has("admin"):
        usuario = user.username
    return gov.list_runs(db, limit=limit, username=usuario, kind=tipo)


@router.get("/execucoes/{run_id}")
def run(run_id: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    r = db.get(AIRun, run_id)
    if r is None or (not user.has("admin") and r.username != user.username):
        raise HTTPException(404, "Execução não encontrada")
    return gov.run_dict(r, full=True)


@router.get("/propostas")
def proposals(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return gov.list_proposals(db, status)


class ReviewIn(BaseModel):
    nota: str = Field("", max_length=2000)


@router.post("/propostas/{pid}/aprovar")
def approve(pid: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return gov.approve(db, pid, user, body.nota)


@router.post("/propostas/{pid}/rejeitar")
def reject(pid: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return gov.reject(db, pid, user, body.nota)


# --------------------------------------------------------------------------- avaliações de agentes
@router.get("/verificacoes")
def check_types(_: User = Depends(require("analyst"))):
    return {"verificacoes": gov.CHECK_TYPES, "perfis": gov.PROFILES}


class EvalIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    description: str = Field("", max_length=2000)
    agent: str = Field(min_length=1, max_length=120)
    task: str = Field(min_length=3, max_length=4000)
    profile: str = "sem_habilitacao"
    checks: list[dict[str, Any]]


@router.get("/avaliacoes-de-agentes")
def evals(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return [gov.eval_dict(e) for e in db.scalars(select(AIEval).order_by(AIEval.id))]


def _save(db: Session, item: AIEval, body: EvalIn) -> dict[str, Any]:
    spec = body.model_dump()
    gov.validate_eval(spec)
    for k, v in spec.items():
        setattr(item, k, v)
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Já existe uma avaliação com esse nome.") from exc
    return gov.eval_dict(item)


@router.post("/avaliacoes-de-agentes", status_code=201)
def create_eval(body: EvalIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return _save(db, AIEval(created_by=user.username), body)


@router.put("/avaliacoes-de-agentes/{eid}")
def update_eval(eid: int, body: EvalIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    item = db.get(AIEval, eid)
    if item is None:
        raise HTTPException(404, "Avaliação não encontrada")
    return _save(db, item, body)


@router.delete("/avaliacoes-de-agentes/{eid}")
def delete_eval(eid: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    item = db.get(AIEval, eid)
    if item is not None:
        db.delete(item)
        db.commit()
    return {"ok": True}


@router.post("/avaliacoes-de-agentes/{eid}/executar")
def run_eval(eid: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    item = db.get(AIEval, eid)
    if item is None:
        raise HTTPException(404, "Avaliação não encontrada")
    return gov.run_eval(db, item, user)
