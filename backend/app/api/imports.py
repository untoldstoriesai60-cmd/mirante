"""Importação explícita de séries públicas com prévia e confirmação do conteúdo."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import User, require
from ..config import get_settings
from ..db import get_db
from ..models import Entity, Indicator, IngestionRun, utcnow
from ..services import analytics, imports
from ..services.store import ensure_indicator, upsert_observations

router = APIRouter(prefix="/api/imports", dependencies=[Depends(require("analyst"))])


class Input(BaseModel):
    kind: Literal["csv", "xlsx", "api", "database"]
    source: str = Field("", max_length=120)
    content: str = Field("", max_length=2800000)


class Publication(Input):
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    key: str = Field(pattern="^[a-z][a-z0-9_]{0,60}$")
    label: str = Field(min_length=1, max_length=150)
    unit: str = Field("", max_length=40)
    date_column: str
    value_column: str
    entity_column: str = ""


@router.get("/sources")
def sources():
    return {"api": sorted(imports.apis()), "database": sorted(get_settings().import_databases)}


def _read(body: Input):
    try:
        return imports.read(body.kind, body.source, body.content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        # Erros de drivers, formatos externos ou XML podem incluir caminhos e endereços internos.
        raise HTTPException(422, "Não foi possível ler esta fonte.") from exc


@router.post("/preview")
def preview(body: Input):
    header, rows, digest = _read(body)
    return {"columns": header, "sample": rows[:5], "count": len(rows), "digest": digest}


@router.post("/publish", status_code=201)
def publish(body: Publication, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    header, rows, digest = _read(body)
    if digest != body.digest:
        raise HTTPException(409, "Os dados mudaram. Gere outra prévia.")
    label = body.label.strip()
    if not label:
        raise HTTPException(422, "Informe o nome do indicador.")
    key = f"local.{body.key}"
    previous = db.get(Indicator, key)
    if previous and (previous.label != label or previous.unit != body.unit):
        raise HTTPException(409, "Identificador já usado com outro nome ou unidade.")
    try:
        values = imports.observations(header, rows, body, set(db.scalars(select(Entity.id))))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    params = {"indicator": key, "sha256": digest, "date": body.date_column,
              "value": body.value_column, "entity": body.entity_column or "pais:BR"}
    if body.kind in ("api", "database"):
        params["source"] = body.source
    run = IngestionRun(connector=f"import_{body.kind}", status="success", triggered_by=user.username, params=params)
    db.add(run)
    try:
        db.flush()
        db.info.update(ingestion_run=run, source_url=f"/data?run={run.id}")
        ensure_indicator(db, key, label, unit=body.unit, source="Importação local", frequency="variável")
        run.stats = {"observacoes": upsert_observations(db, key, values)}
        run.finished_at = utcnow()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Outra publicação alterou a série. Atualize a prévia.") from exc
    analytics.invalidate_snapshot()
    return {"id": run.id, "indicator": key, "entity": values[0][0], "rows": len(values)}
