"""Execução de conectores com registro de execução (auditável) e tratamento de erros."""

import logging
import time
from typing import Any

from sqlalchemy.orm import Session

from ..connectors import CONNECTORS
from ..connectors.base import IngestContext, make_http_client
from ..db import SessionLocal
from ..models import IngestionRun, utcnow
from . import analytics

log = logging.getLogger(__name__)


def start_run(db: Session, connector: str, params: dict[str, Any], user: str) -> IngestionRun:
    if connector not in CONNECTORS:
        raise KeyError(connector)
    if CONNECTORS[connector].run is None:
        raise ValueError(f"Conector '{connector}' ainda não implementado ({CONNECTORS[connector].info.status})")
    run = IngestionRun(connector=connector, params=params, triggered_by=user, status="queued")
    db.add(run)
    db.commit()
    return run


def execute_run(run_id: int) -> None:
    """Executa em sessão própria (chamado em background)."""
    db = SessionLocal()
    run = db.get(IngestionRun, run_id)
    if run is None:
        db.close()
        return
    run.status = "running"
    db.commit()
    conn = CONNECTORS[run.connector]
    t0 = time.perf_counter()
    try:
        with make_http_client() as http:
            ctx = IngestContext(db=db, http=http)
            stats = conn.run(ctx, run.params or {})
            db.commit()
        analytics.invalidate_snapshot()
        run.status = "success"
        run.stats = {**stats, "duracao_s": round(time.perf_counter() - t0, 2)}
        run.message = "; ".join(ctx.log)
    except Exception as exc:
        db.rollback()
        run = db.get(IngestionRun, run_id)
        run.status = "error"
        run.message = f"{type(exc).__name__}: {exc}"[:2000]
        log.exception("Falha no conector %s", run.connector)
    run.finished_at = utcnow()
    db.commit()
    db.close()


def execute_pipeline(run_ids: list[int]) -> None:
    for rid in run_ids:
        execute_run(rid)
