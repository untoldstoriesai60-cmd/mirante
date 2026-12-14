"""Mineração de processos: modelos, registro de estados, análise, casos e cenário de demonstração."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analysis_models import ProcessModel
from ..auth import User, require
from ..db import get_db
from ..services import process_mining as pm

router = APIRouter(prefix="/api/processos", tags=["processos"])


class StateIn(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    label: str = ""
    sla_horas: float | None = None
    inicial: bool = False
    final: bool = False
    descricao: str = ""


class TransitionIn(BaseModel):
    de: str
    para: str
    rotulo: str = ""


class ModelIn(BaseModel):
    key: str
    nome: str = Field(min_length=3, max_length=160)
    descricao: str = ""
    tipo: str | None = None
    propriedade_estado: str | None = None
    estados: list[StateIn] = Field(default_factory=list)
    transicoes: list[TransitionIn] = Field(default_factory=list)


class AnalysisIn(BaseModel):
    modo: Literal["definicao", "mineracao"] = "definicao"
    percentual: float = Field(100, ge=1, le=100)
    incluir_desvios: bool = False
    desde: str | None = None
    ate: str | None = None


class CasesIn(AnalysisIn):
    selecao: dict[str, Any] = Field(default_factory=dict)
    limite: int = Field(200, ge=1, le=500)


class EventIn(BaseModel):
    caso: str = Field(min_length=1, max_length=160)
    estado: str = Field(min_length=1, max_length=120)
    quando: str
    ator: str = ""
    acao: str = ""
    excluido: bool = False


class EventsIn(BaseModel):
    eventos: list[EventIn] = Field(min_length=1, max_length=10_000)


class CsvIn(BaseModel):
    conteudo: str = Field(min_length=1, max_length=20_000_000)


class AcceptIn(BaseModel):
    estados: list[str] = Field(default_factory=list)
    transicoes: list[list[str]] = Field(default_factory=list)


class ExcludeIn(BaseModel):
    elementos: list[str] = Field(min_length=1)
    excluir: bool = True


@router.get("")
def list_models(db: Session = Depends(get_db), _: User = Depends(require("viewer"))):
    return [pm.model_dict(db, m) for m in db.scalars(select(ProcessModel).order_by(ProcessModel.name))]


@router.post("", status_code=201)
def create(body: ModelIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    data = body.model_dump()
    return pm.model_dict(db, pm.create_model(db, user, data))


@router.post("/demo/contratacoes")
def demo(db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return pm.demo(db, user)


@router.delete("/demo/contratacoes")
def reset_demo(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return pm.reset_demo(db)


@router.get("/{key}")
def get(key: str, db: Session = Depends(get_db), _: User = Depends(require("viewer"))):
    return pm.model_dict(db, pm.get_model(db, key))


@router.put("/{key}")
def update(key: str, body: ModelIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    if body.key != key:
        raise HTTPException(422, "A chave do processo não muda.")
    return pm.model_dict(db, pm.update_model(db, pm.get_model(db, key), body.model_dump()))


@router.delete("/{key}", status_code=204)
def remove(key: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    pm.delete_model(db, pm.get_model(db, key))


@router.post("/{key}/analise")
def analyze(key: str, body: AnalysisIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return pm.analyze(db, user, pm.get_model(db, key), body.model_dump())


@router.post("/{key}/casos")
def cases(key: str, body: CasesIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return pm.cases(db, user, pm.get_model(db, key), body.model_dump())


@router.get("/{key}/casos/{case_id:path}")
def timeline(key: str, case_id: str, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return pm.case_timeline(db, user, pm.get_model(db, key), case_id)


@router.post("/{key}/eventos")
def ingest(key: str, body: EventsIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return pm.ingest(db, pm.get_model(db, key), [e.model_dump() for e in body.eventos], "api")


@router.post("/{key}/importar")
def import_csv(key: str, body: CsvIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return pm.import_csv(db, pm.get_model(db, key), body.conteudo)


@router.post("/{key}/aceitar")
def accept(key: str, body: AcceptIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return pm.model_dict(db, pm.accept(db, pm.get_model(db, key), body.estados, body.transicoes))


@router.post("/{key}/excluir")
def exclude(key: str, body: ExcludeIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return pm.model_dict(db, pm.exclude(db, pm.get_model(db, key), body.elementos, body.excluir))
