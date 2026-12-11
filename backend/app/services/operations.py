"""Execução sequencial de blocos. Cada avanço e a criação da próxima coleta são atômicos."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..auth import User
from ..db import SessionLocal
from ..models import Incident, IngestionRun, Observation, PipelineRun, SourceRecord, utcnow
from . import incidents, ingest
from .provenance import iso, latest


def _log(run: PipelineRun, detail: str, **metadata) -> None:
    run.history = [*run.history, {"at": iso(utcnow()), "step": len(run.history), "detail": detail, **metadata}]


def _last_point(db: Session, step: dict):
    return db.scalar(select(Observation).where(Observation.indicator == step["indicator"],
                     Observation.entity_id == step["entity"]).order_by(Observation.date.desc()).limit(1))


def advance(db: Session, run: PipelineRun) -> None:
    """Para na próxima coleta assíncrona ou decisão humana. Histórico contém um item por bloco concluído."""
    while len(run.history) < len(run.steps):
        step = run.steps[len(run.history)]
        kind = step["type"]
        if kind == "collect":
            if run.batch_id is None:
                connector = ingest.CONNECTORS.get(step["connector"])
                if not connector or not connector.run or connector.info.status != "ready":
                    _log(run, "O conector não está mais disponível.")
                    run.status = "error"
                    return
                batches = ingest.enqueue(db, {step["connector"]: step["params"]}, run.actor, commit=False)
                run.batch_id = batches[0].id
                run.status = "running"
                return
            batch = db.get(IngestionRun, run.batch_id)
            if batch.status in ingest.ACTIVE:
                return
            run.batch_id = None
            if batch.status != "success":
                _log(run, "A coleta falhou. Consulte a execução.", batch_id=batch.id)
                run.status = "error"
                return
            _log(run, f"Coleta concluída · {batch.connector}", batch_id=batch.id)
        elif kind == "quality":
            batch_id = run.history[-1]["batch_id"]
            count = db.scalar(select(func.count()).select_from(SourceRecord).where(SourceRecord.run_id == batch_id))
            _log(run, f"{count} registros com origem · mínimo {step['minimum']}", batch_id=batch_id)
            if count < step["minimum"]:
                run.status = "blocked"
                return
        elif kind == "threshold":
            obs = _last_point(db, step)
            if obs is None:
                _log(run, f"Sem dados para {step['indicator']} em {step['entity']}.")
                run.status = "blocked"
                return
            passes = obs.value >= step["value"] if step["op"] == ">=" else obs.value <= step["value"]
            key = f"{obs.indicator}|{obs.entity_id}|{obs.date}"
            source = latest(db, "observation", {key}).get(key, {})
            measured = str(obs.value).removesuffix(".0").replace(".", ",")
            _log(run, f"{obs.date:%d/%m/%Y} · valor observado {measured}",
                 indicator=obs.indicator, entity=obs.entity_id, value=obs.value, date=str(obs.date),
                 batch_id=source.get("run_id"))
            if not passes:
                run.status = "blocked"
                return
        elif kind == "claim":
            cases = db.scalars(select(Incident).where(Incident.project_id == run.project_id,
                               Incident.status == "open", Incident.assignee.is_(None)))
            top = max((c for c in cases if c.evidence["score"] >= step["minimum"]),
                      key=lambda c: (c.evidence["score"], -c.id), default=None)
            if top is None:
                _log(run, "Nenhum caso aberto sem responsável atingiu o limiar.")
                run.status = "blocked"
                return
            run.proposal = {"note": "Assumir o caso elegível de maior pontuação?",
                            "case": incidents.summary(top)}
            run.status = "pending"
            return
        elif kind == "approval":
            run.proposal = {"note": step["note"]}
            run.status = "pending"
            return
        else:
            raise ValueError("Bloco de pipeline desconhecido")
    run.status = "success"


def decide(db: Session, run: PipelineRun, user: User, approve: bool, note: str) -> None:
    proposal = run.proposal
    if not proposal or run.status != "pending":
        raise HTTPException(409, "Esta decisão já foi processada.")
    if approve:
        for event in run.history:
            if "indicator" in event:
                obs = _last_point(db, event)
                if obs is None or str(obs.date) != event["date"] or obs.value != event["value"]:
                    raise HTTPException(409, "Um indicador mudou. Recuse a proposta e execute o pipeline novamente.")
    if approve and "case" in proposal:
        case = proposal["case"]
        item = incidents.find(db, case["id"], user, write=True)
        if item.project_id != run.project_id:
            raise HTTPException(409, "Caso fora do projeto.")
        incidents.change(db, item, user, "claim", f"Pipeline #{run.id} · {note}", case["version"])
    _log(run, "Aprovado" if approve else "Recusado", actor=user.username, note=note, proposal=proposal)
    run.proposal = None
    if not approve:
        run.status = "rejected"
    else:
        advance(db, run)


def resume_ready() -> None:
    """Reconcilia após reinício. Uma disputa pela mesma versão desfaz também o enfileiramento."""
    with SessionLocal() as db:
        ids = db.scalars(select(PipelineRun.id).join(IngestionRun, PipelineRun.batch_id == IngestionRun.id)
                         .where(PipelineRun.status == "running", IngestionRun.status.in_(("success", "error")))
                         .order_by(PipelineRun.id).limit(50)).all()
    for run_id in ids:
        with SessionLocal() as db:
            run = db.get(PipelineRun, run_id)
            if run.status != "running":
                continue
            try:
                advance(db, run)
                db.commit()
            except StaleDataError:
                db.rollback()
