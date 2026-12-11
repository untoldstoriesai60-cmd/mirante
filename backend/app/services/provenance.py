"""Versões imutáveis das linhas normalizadas e vínculo com o lote de origem."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import SourceRecord


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


def record(db: Session, kind: str, key: str, original_id: str, fact_date: str | None,
           snapshot: dict, previous_value: float | None = None) -> None:
    run = db.info.get("ingestion_run")
    if run is None:
        return
    db.add(SourceRecord(kind=kind, record_key=key, original_id=original_id, source=run.connector,
                        url=db.info["source_url"], run_id=run.id, fact_date=fact_date,
                        snapshot=snapshot, previous_value=previous_value))


def describe(item: SourceRecord) -> dict:
    return {"id": item.id, "original_id": item.original_id, "source": item.source, "url": item.url,
            "fact_date": item.fact_date, "collected_at": iso(item.collected_at), "run_id": item.run_id}


def latest(db: Session, kind: str, keys: set[str]) -> dict[str, dict]:
    result = {}
    # Limita a quantidade de parâmetros por consulta, inclusive no SQLite.
    ordered = sorted(keys)
    for start in range(0, len(ordered), 500):
        ids = select(func.max(SourceRecord.id)).where(
            SourceRecord.kind == kind, SourceRecord.record_key.in_(ordered[start:start + 500])
        ).group_by(SourceRecord.record_key)
        for item in db.scalars(select(SourceRecord).where(SourceRecord.id.in_(ids))):
            result[item.record_key] = describe(item)
    return result
