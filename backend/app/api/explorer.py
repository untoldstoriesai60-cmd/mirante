"""Explorador de objetos: consulta com filtros e gráficos, exportação e explorações ou listas salvas."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..services import explorer, security

router = APIRouter(prefix="/api/explorador", tags=["explorador"])


class QueryIn(BaseModel):
    tipo: str
    filtros: list[dict[str, Any]] = Field(default_factory=list)
    graficos: list[dict[str, Any]] | None = None
    ordenar: str = "name"
    limite: int = Field(50, ge=1, le=500)
    deslocamento: int = Field(0, ge=0)
    vinculos: bool = True


class SavedIn(BaseModel):
    tipo_salvo: Literal["exploracao", "comparacao", "lista"] = "exploracao"
    nome: str = Field(min_length=2, max_length=160)
    descricao: str = Field("", max_length=2000)
    compartilhado: bool = False
    tipo: str
    spec: dict[str, Any] = Field(default_factory=dict)
    ids: list[str] = Field(default_factory=list)


@router.get("/tipos")
def types(db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return explorer.types(db, user)


@router.post("/consulta")
def query(body: QueryIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    return explorer.query(db, user, body.model_dump())


@router.post("/exportar")
def export(body: QueryIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    data = explorer.export_csv(db, user, body.model_dump())
    return Response("﻿" + data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{body.tipo}.csv"'})


@router.get("/salvos")
def list_saved(tipo_salvo: str | None = None, db: Session = Depends(get_db),
               user: User = Depends(require("viewer"))):
    return explorer.list_saved(db, user, tipo_salvo)


@router.get("/salvos/{sid}")
def get_saved(sid: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    item = explorer.get_saved(db, user, sid)
    ids = None
    if item.kind == "lista":
        visible = security.visible_ids(db, security.clearance(db, user), item.object_ids or [])
        ids = [i for i in item.object_ids or [] if i in visible]
    return explorer.saved_dict(item, visible_ids=ids)


@router.post("/salvos", status_code=201)
def create_saved(body: SavedIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return explorer.saved_dict(explorer.save(db, user, body.model_dump()))


@router.put("/salvos/{sid}")
def update_saved(sid: int, body: SavedIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    item = explorer.get_saved(db, user, sid)
    return explorer.saved_dict(explorer.save(db, user, body.model_dump(), item))


@router.delete("/salvos/{sid}", status_code=204)
def delete_saved(sid: int, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    item = explorer.get_saved(db, user, sid)
    if item.owner != user.username and not user.has("admin"):
        raise HTTPException(403, "Só quem criou pode apagar.")
    db.delete(item)
    db.commit()
