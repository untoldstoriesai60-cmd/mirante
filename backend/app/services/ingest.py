"""Fila FIFO no próprio banco, com concessão renovável e publicação atômica dos dados."""

import logging
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..connectors import CONNECTORS
from ..connectors.base import IngestContext, make_http_client
from ..db import SessionLocal
from ..models import IngestionRun, QueueState, utcnow
from . import analytics
from .provenance import iso

log = logging.getLogger(__name__)
ACTIVE = ("queued", "running")
LEASE = timedelta(seconds=90)
FRESHNESS = {"inpe_queimadas": timedelta(hours=6), "aneel_usinas": timedelta(days=8)}


def checks(run: IngestionRun, counts: dict[str, int]) -> list[dict]:
    """Verificações sobre o lote publicado, sem depender do estado atual das entidades."""
    if run.status != "success":
        return []
    total = sum(counts.values())
    results = [{"name": "Registros com origem", "ok": total > 0, "detail": str(total)}]
    if run.connector == "inpe_queimadas":
        expected = max(1, min(int(run.params.get("dias", 2)), 10))
        days = len(set(run.stats.get("dias") or []))
        results.append({"name": "Arquivos diários do INPE", "ok": days >= expected,
                        "detail": f"{days} de {expected}"})
    if run.connector == "pncp_editais":
        seen = counts.get("event", 0)
        expected = run.stats["avisos"]
        results.append({"name": "Pregões com origem registrada", "ok": seen == expected,
                        "detail": f"{seen} de {expected} · {run.stats['em_prazo']} no prazo na coleta"})
    if run.connector == "pncp_contratos":
        stats = run.stats
        covered = stats["despesas"] + stats["receitas_excluidas"]
        results.extend([
            {"name": "Publicações classificadas", "ok": covered == stats["lidos"],
             "detail": f"{covered} de {stats['lidos']} em {stats['paginas']} página(s)"},
            {"name": "Despesas com município identificado", "ok": stats["sem_municipio"] == 0,
             "detail": f"{stats['despesas'] - stats['sem_municipio']} de {stats['despesas']}"},
        ])
    if run.connector == "aneel_usinas":
        plants = run.stats.get("usinas") or 0
        results.append({"name": "Usinas encontradas", "ok": plants > 0, "detail": str(plants)})
    return results


def freshness(db: Session, key: str) -> dict:
    query = select(IngestionRun).where(IngestionRun.connector == key, IngestionRun.status == "success",
                                       IngestionRun.finished_at.is_not(None)).order_by(IngestionRun.id.desc())
    for run in db.scalars(query.execution_options(yield_per=25)):
        if key == "inpe_queimadas" and (run.params.get("data_fim") or not run.stats.get("dias")):
            continue
        finished = run.finished_at.astimezone(UTC) if run.finished_at.tzinfo else run.finished_at.replace(tzinfo=UTC)
        stale = finished < utcnow() - FRESHNESS[key] if key in FRESHNESS else None
        if key == "inpe_queimadas":
            yesterday = utcnow().date() - timedelta(days=1)
            stale = stale or max(run.stats["dias"]) < yesterday.isoformat()
        if key == "aneel_usinas" and not run.stats.get("usinas"):
            continue
        return {"last_success": iso(finished), "stale": stale, "run_id": run.id}
    return {"last_success": None, "stale": True, "run_id": None}


def enqueue(db: Session, requests: dict[str, dict[str, Any]], user: str, *, commit: bool = True) -> list[IngestionRun]:
    for key in requests:
        if key not in CONNECTORS:
            raise KeyError(key)
        if CONNECTORS[key].run is None:
            raise ValueError(f"Conector '{key}' ainda não implementado")
    # Serializa a verificação e a criação de lotes, inclusive entre processos.
    db.execute(update(QueueState).where(QueueState.id == 1).values(id=1))
    active = list(db.scalars(select(IngestionRun).where(IngestionRun.status.in_(ACTIVE))))
    runs = []
    for key, params in requests.items():
        run = next((r for r in active if r.connector == key and r.params == params), None)
        if run is None:
            run = IngestionRun(connector=key, params=params, triggered_by=user, status="queued")
            db.add(run)
        runs.append(run)
    if commit:
        db.commit()
    else:
        db.flush()
    return runs


def start_run(db: Session, connector: str, params: dict[str, Any], user: str) -> IngestionRun:
    return enqueue(db, {connector: params}, user)[0]


def claim(run_id: int | None = None) -> tuple[int, str] | None:
    with SessionLocal() as db:
        pending = select(IngestionRun.id).where(IngestionRun.status.in_(ACTIVE)).order_by(IngestionRun.id).limit(1)
        if db.scalar(pending) is None:
            return None
        owner = uuid.uuid4().hex
        result = db.execute(update(QueueState).where(
            QueueState.id == 1, or_(QueueState.owner.is_(None), QueueState.expires_at < utcnow())
        ).values(owner=owner, expires_at=utcnow() + LEASE))
        if not result.rowcount:
            return None
        current = db.scalar(pending)
        if current is None or (run_id is not None and current != run_id):
            return None
        run = db.get(IngestionRun, current)
        if run.status == "running":
            run.message = "Retomada após interrupção"
        run.status = "running"
        db.commit()
        return current, owner


def _renew(owner: str, stop: threading.Event) -> None:
    while not stop.wait(25):
        try:
            with SessionLocal() as db:
                result = db.execute(update(QueueState).where(QueueState.owner == owner)
                                    .values(expires_at=utcnow() + LEASE))
                if not result.rowcount:
                    return
                db.commit()
        except Exception:
            # O próprio lote pode reter a trava de escrita do SQLite.
            log.warning("Não foi possível renovar a concessão da fila", exc_info=True)


def execute_run(run_id: int | None = None) -> bool:
    job = claim(run_id)
    if not job:
        return False
    current, owner = job
    stop = threading.Event()
    threading.Thread(target=_renew, args=(owner, stop), daemon=True).start()
    try:
        with SessionLocal() as db:
            run = db.get(IngestionRun, current)
            started = time.perf_counter()
            try:
                conn = CONNECTORS[run.connector]
                db.info.update(ingestion_run=run, source_url=conn.info.homepage)
                with make_http_client() as http:
                    ctx = IngestContext(db=db, http=http)
                    stats = conn.run(ctx, run.params or {})
                db.flush()
                if run.connector in FRESHNESS:
                    from .incidents import synchronize
                    synchronize(db)
                run.status = "success"
                run.stats = {**stats, "duracao_s": round(time.perf_counter() - started, 2)}
                run.message = "; ".join(filter(None, [run.message, *ctx.log]))
            except Exception as exc:
                db.rollback()
                run = db.get(IngestionRun, current)
                run.status = "error"
                run.message = f"{type(exc).__name__}: {exc}"[:2000]
                log.exception("Falha no conector %s", run.connector)
            # Um processo que perdeu a concessão não pode publicar os resultados.
            result = db.execute(update(QueueState).where(QueueState.owner == owner)
                                .values(owner=None, expires_at=None))
            if not result.rowcount:
                db.rollback()
                return False
            run.finished_at = utcnow()
            db.commit()
            analytics.invalidate_snapshot()
            return True
    finally:
        stop.set()


@contextmanager
def worker(enabled: bool):
    stop = threading.Event()

    def consume():
        from . import cop_jobs, sources
        from .operations import resume_ready
        from .watch import sweep

        next_check = next_sources = 0.0

        while not stop.is_set():
            try:
                resume_ready()
            except Exception:
                log.exception("Falha na retomada dos pipelines")
            try:
                cop_jobs.step()
            except Exception:
                log.exception("Falha nas tarefas do quadro operacional")
            if time.monotonic() >= next_sources:
                next_sources = time.monotonic() + 60
                try:
                    sources.run_due()
                except Exception:
                    log.exception("Falha nas fontes agendadas")
            try:
                finished = execute_run()
                if finished or time.monotonic() >= next_check:
                    sweep(force=finished)
                    next_check = time.monotonic() + 30
                if finished:
                    continue
            except Exception:
                log.exception("Falha no worker de coletas")
            stop.wait(2)

    thread = threading.Thread(target=consume, name="mirante-ingest", daemon=True)
    if enabled:
        thread.start()
    try:
        yield thread
    finally:
        stop.set()
        if enabled:
            thread.join(timeout=2)
