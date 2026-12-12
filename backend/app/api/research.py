"""Pesquisa de preços e testes reproduzíveis. Registros isolados por projeto."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, current_user
from ..db import get_db
from ..models import ResearchRecord
from ..services import incidents, prices
from ..services import price_assistant as assistant
from ..services.provenance import iso
from ..services.territory import STATES
from ..services.twins import Strict
from .studio import _commit, _get
from .workspaces import Suite, evaluate

router = APIRouter(prefix="/api/projects/{project_id}/research")
Kind = Literal["lot", "study", "trial", "retrieval"]


def authorize(
    project_id: int, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "private, no-store"
    if user.username == "automacao":
        raise HTTPException(403, "Use uma conta pessoal para esta consulta.")
    incidents.access(db, project_id, user)
    return user


def edit(project_id: int, user: User = Depends(authorize), db: Session = Depends(get_db)):
    incidents.access(db, project_id, user, write=True)
    return user


def record(db, project, key, kind):
    item = _get(db, ResearchRecord, key, project)
    if item.kind != kind:
        raise HTTPException(404, "Registro indisponível.")
    return item


def describe(item):
    return dict(id=item.id, kind=item.kind, author=item.author, at=iso(item.created_at), **item.summary)


def save(db, project, user, kind, payload, summary, dedup=None):
    if dedup:
        previous = db.scalar(
            select(ResearchRecord).where(
                ResearchRecord.project_id == project,
                ResearchRecord.kind == kind,
                ResearchRecord.dedup == dedup,
            )
        )
        if previous:
            return {**describe(previous), "existing": True}
    item = ResearchRecord(
        project_id=project, kind=kind, author=user.username, summary=summary, payload=payload, dedup=dedup
    )
    db.add(item)
    _commit(db)
    return describe(item)


def label(data):
    return {k: data[k] for k in ("code", "uf", "start", "end", "description", "fingerprint")}


def batch(db, project, source):
    if source in prices.samples():
        return prices.samples()[source]
    if source.startswith("l") and source[1:].isdigit() and len(source) <= 17:
        return record(db, project, int(source[1:]), "lot").payload
    raise HTTPException(404, "Lote não encontrado.")


@router.get("")
def catalog(project_id: int, user: User = Depends(authorize), db: Session = Depends(get_db)):
    return dict(
        states=STATES,
        samples=[dict(key=k, **label(v)) for k, v in prices.samples().items()],
        reasons=prices.REASONS,
        intents=assistant.TITLES,
        examples=assistant.EXAMPLES,
        challenge=assistant.CHALLENGE,
    )


@router.get("/history/{kind}")
def history(
    project_id: int,
    kind: Kind,
    before: int | None = None,
    study: int | None = None,
    user: User = Depends(authorize),
    db: Session = Depends(get_db),
):
    stmt = select(ResearchRecord).where(ResearchRecord.project_id == project_id, ResearchRecord.kind == kind)
    if study is not None:
        if kind != "trial":
            raise HTTPException(422, "Apenas execuções de IA podem ser filtradas por memória.")
        record(db, project_id, study, "study")
        stmt = stmt.where(ResearchRecord.summary["study"].as_integer() == study)
    if before is not None:
        stmt = stmt.where(ResearchRecord.id < before)
    records = db.scalars(stmt.order_by(ResearchRecord.id.desc()).limit(51)).all()
    return dict(items=[describe(r) for r in records[:50]], more=len(records) > 50)


@router.get("/history/{kind}/{key}")
def detail(
    project_id: int, kind: Kind, key: int, user: User = Depends(authorize), db: Session = Depends(get_db)
):
    item = record(db, project_id, key, kind)
    return {**describe(item), "payload": item.payload}


@router.get("/lots/{source}")
def source_data(project_id: int, source: str, user: User = Depends(authorize), db: Session = Depends(get_db)):
    return batch(db, project_id, source)


@router.post("/lots")
def collect(project_id: int, body: prices.Query, user: User = Depends(edit), db: Session = Depends(get_db)):
    data = prices.online(body)
    return save(db, project_id, user, "lot", data, label(data), data["fingerprint"])


@router.post("/preview")
def preview(
    project_id: int, body: prices.Filters, user: User = Depends(authorize), db: Session = Depends(get_db)
):
    return prices.analyze(batch(db, project_id, body.source), body)


class Study(Strict):
    filters: prices.Filters
    note: str = Field(min_length=10, max_length=800, pattern=r"^[^\x00]+$")


@router.post("/studies")
def snapshot(project_id: int, body: Study, user: User = Depends(edit), db: Session = Depends(get_db)):
    lot = batch(db, project_id, body.filters.source)
    result = prices.analyze(lot, body.filters)
    if result["summary"] is None:
        raise HTTPException(422, "Para salvar uma referência, selecione ao menos três compras distintas.")
    summary = dict(
        **label(lot), pack=body.filters.pack, median=result["summary"]["median"], count=result["count"]
    )
    payload = dict(batch=lot, analysis=result, **body.model_dump())
    fingerprint = prices.digest(payload)
    return save(db, project_id, user, "study", payload, {**summary, "digest": fingerprint}, fingerprint)


@router.post("/studies/{key}/ask")
def ask(
    project_id: int,
    key: int,
    body: assistant.Ask,
    user: User = Depends(authorize),
    db: Session = Depends(get_db),
):
    item = record(db, project_id, key, "study")
    if body.engine != "rules":
        incidents.access(db, project_id, user, write=True)
    return assistant.answer(item.payload, body.question, body.engine)


@router.post("/studies/{key}/test")
def test_assistant(
    project_id: int,
    key: int,
    body: assistant.TestSuite,
    user: User = Depends(edit),
    db: Session = Depends(get_db),
):
    item = record(db, project_id, key, "study")
    result = assistant.evaluate(item.payload, body)
    summary = dict(
        study=key,
        code=item.summary["code"],
        digest=item.summary["digest"],
        score=result["score"],
        total=len(body.cases),
        model=result["model"],
        suite=result["suite"],
    )
    return save(db, project_id, user, "trial", result, summary)


@router.post("/retrieval")
def retrieval(project_id: int, body: Suite, user: User = Depends(edit), db: Session = Depends(get_db)):
    cases = body.model_dump()["checks"]
    if any("\x00" in field for c in cases for field in c.values()):
        raise HTTPException(422, "Verifique os campos dos testes.")
    result = jsonable_encoder(evaluate(body, db))
    payload = dict(cases=cases, **result)
    summary = dict(
        suite=prices.digest(cases),
        title=cases[0]["question"][:100],
        total=len(cases),
        score=sum(r["status"] == "matched" for r in result["results"]),
    )
    return save(db, project_id, user, "retrieval", payload, summary)
