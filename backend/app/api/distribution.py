"""Laboratório de continuidade civil em Atlas. Simular, consultar e registrar são operações distintas."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..platform_models import DistributionReview
from ..services import distribution as sim
from ..services import distribution_ai, edition
from ..services.provenance import iso


def _atlas():
    if not edition.current().product_on("atlas"):
        raise HTTPException(404, "Atlas indisponível nesta instalação.")


router = APIRouter(prefix="/api/distribuicao", tags=["continuidade logística"], dependencies=[Depends(_atlas)])


class Exercise(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    parametros: sim.Assumptions


class Question(Exercise):
    pergunta: str = Field(min_length=3, max_length=450)


class Decision(Exercise):
    revisao: str = Field(pattern=r"^[a-f0-9]{64}$")
    plano: sim.Plan
    motivo: str = Field(min_length=5, max_length=700)


@router.get("/exemplo")
def example(_: User = Depends(require("viewer"))):
    return sim.study(sim.Assumptions())


@router.post("/simular")
def study(body: Exercise, _: User = Depends(require("analyst"))):
    return sim.study(body.parametros)


@router.post("/consultar")
def ask(body: Question, _: User = Depends(require("analyst"))):
    return distribution_ai.advise(body.parametros, body.pergunta)


def _review(row: DistributionReview):
    return {"id": row.id, "em": iso(row.created_at), "autor": row.created_by, "plano": row.plan,
            "motivo": row.reason, "estudo": row.snapshot}


@router.post("/decisoes", status_code=201)
def record(body: Decision, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    result = sim.study(body.parametros)
    if result["revisao"] != body.revisao:
        raise HTTPException(409, "A simulação mudou. Confira as premissas e simule novamente.")
    if not any(plan["viavel"] and plan["id"] == body.plano for plan in result["planos"]):
        raise HTTPException(422, "O plano depende de um apoio indisponível.")
    row = DistributionReview(snapshot=result, created_by=user.username, plan=body.plano, reason=body.motivo)
    db.add(row)
    db.commit()
    return _review(row)


@router.get("/decisoes")
def history(db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    r = DistributionReview
    stmt = select(r.id, r.created_at, r.plan).where(r.created_by == user.username).order_by(r.id.desc()).limit(30)
    return [{"id": key, "em": iso(at), "plano": plan} for key, at, plan in db.execute(stmt)]


@router.get("/decisoes/{key}")
def saved(key: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    row = db.get(DistributionReview, key)
    if not row or row.created_by != user.username:
        raise HTTPException(404, "Decisão não encontrada.")
    return _review(row)
