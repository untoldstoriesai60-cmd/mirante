"""Tarefas periódicas do quadro operacional, executadas pelo worker de coletas."""

from __future__ import annotations

import logging
import time

from sqlalchemy import select

from ..config import get_settings
from ..models import IngestionRun
from . import coleta, cop, edition, environment, exercise

log = logging.getLogger(__name__)
_next: dict[str, float] = {}


def _due(name: str, every: float) -> bool:
    now = time.monotonic()
    if now >= _next.get(name, 0):
        _next[name] = now + every
        return True
    return False


def step() -> None:
    from ..db import SessionLocal
    from .ingest import ACTIVE, enqueue

    s = get_settings()
    if not edition.current().module_on("cop"):
        return
    with SessionLocal() as db:
        if _due("exercicio", 5):
            exercise.tick(db)
        if _due("alertas", 60):
            cop.periodic_alerts(db)
        if _due("ambiental", 600):
            environment.cross_events(db)
            db.commit()
        if s.observation_check_minutes and _due("pedidos", s.observation_check_minutes * 60):
            try:
                coleta.check_open(db)
            except Exception:  # noqa: BLE001 - a rotina não pode derrubar o worker
                log.exception("Falha ao conferir pedidos de observação")
                db.rollback()
        if _due("limpeza", 3600):
            cop.prune(db, s.cop_keep_days)
        if s.cop_refresh_seconds and _due("ao_vivo", s.cop_refresh_seconds):
            busy = set(db.scalars(select(IngestionRun.connector).where(IngestionRun.status.in_(ACTIVE))))
            wanted = {k: {} for k in s.cop_live_connectors if k not in busy}
            if wanted:
                try:
                    enqueue(db, wanted, "quadro-operacional")
                except (KeyError, ValueError):
                    log.warning("Conector ao vivo inválido em MIRANTE_COP_LIVE_CONNECTORS")
