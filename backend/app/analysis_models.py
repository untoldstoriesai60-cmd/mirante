"""Explorações e listas de objetos salvas, e modelos de processo com o registro de mudanças de estado."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .models import utcnow


class Exploration(Base):
    """Exploração (filtros e gráficos), comparação entre dois conjuntos ou lista fixa de objetos."""

    __tablename__ = "explorations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="exploracao")  # exploracao | comparacao | lista
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    owner: Mapped[str] = mapped_column(String(120), index=True)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    type_key: Mapped[str] = mapped_column(String(64), index=True)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    object_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProcessModel(Base):
    """Definição de um processo: estados, transições esperadas, prazos e de onde vêm as mudanças de estado."""

    __tablename__ = "process_models"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    type_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state_property: Mapped[str | None] = mapped_column(String(64), nullable=True)
    states: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    transitions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    excluded: Mapped[list[str]] = mapped_column(JSON, default=list)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProcessEvent(Base):
    """Um caso entrou num estado em certo instante (registro de mudanças, no formato do Machinery)."""

    __tablename__ = "process_events"
    __table_args__ = (Index("ix_process_events_case", "model_id", "case_id", "at"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("process_models.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str] = mapped_column(String(160))
    state: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor: Mapped[str] = mapped_column(String(120), default="")
    action: Mapped[str] = mapped_column(String(120), default="")
    origin: Mapped[str] = mapped_column(String(16), default="importado")  # importado | ontologia | api | simulado
