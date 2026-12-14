"""Tabelas da camada de plataforma: segurança, identidade, lake, ontologia por dados, fontes, geo e defesa."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------- segurança
class Marking(Base):
    """Classificação (hierárquica) ou controle (conjuntivo) aplicado a dados."""

    __tablename__ = "markings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(16))  # classificacao | controle
    level: Mapped[int] = mapped_column(Integer, default=0)
    color: Mapped[str] = mapped_column(String(16), default="#475569")
    requires_checkpoint: Mapped[bool] = mapped_column(Boolean, default=False)


class MarkingGrant(Base):
    __tablename__ = "marking_grants"
    username: Mapped[str] = mapped_column(String(120), primary_key=True)
    marking: Mapped[str] = mapped_column(ForeignKey("markings.key"), primary_key=True)
    granted_by: Mapped[str] = mapped_column(String(120))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    justification: Mapped[str] = mapped_column(Text, default="")


class Checkpoint(Base):
    """Justificativa de finalidade antes de acessar dados com controle sensível."""

    __tablename__ = "checkpoints"
    __table_args__ = (Index("ix_checkpoint_user", "username", "expires_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120))
    marking: Mapped[str] = mapped_column(ForeignKey("markings.key"))
    purpose: Mapped[str] = mapped_column(String(40))
    legal_basis: Mapped[str] = mapped_column(String(40))
    justification: Mapped[str] = mapped_column(Text)
    reference: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class PersonalDataAccess(Base):
    __tablename__ = "personal_data_access"
    __table_args__ = (Index("ix_pda_entity", "entity_id", "at"), Index("ix_pda_user", "username", "at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    username: Mapped[str] = mapped_column(String(120))
    entity_id: Mapped[str] = mapped_column(String(160))
    checkpoint_id: Mapped[int | None] = mapped_column(ForeignKey("checkpoints.id"))
    action: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(Text, default="")


class RetentionPolicy(Base):
    __tablename__ = "retention_policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    target: Mapped[str] = mapped_column(String(24))  # entidade | acesso | trilha
    type_key: Mapped[str | None] = mapped_column(String(64))
    marking: Mapped[str | None] = mapped_column(String(40))
    days: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(16))  # anonimizar | excluir
    created_by: Mapped[str] = mapped_column(String(120))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


# --------------------------------------------------------------------------- identidade
class Identifier(Base):
    __tablename__ = "identifiers"
    __table_args__ = (UniqueConstraint("scheme", "value", name="uq_identifier"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scheme: Mapped[str] = mapped_column(String(24))
    value: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ResolutionCandidate(Base):
    """Proposta de que dois objetos representam a mesma coisa. A decisão é reversível."""

    __tablename__ = "resolution_candidates"
    __table_args__ = (UniqueConstraint("left_id", "right_id", name="uq_resolution_pair"),
                      Index("ix_resolution_status", "status", "score"))
    id: Mapped[int] = mapped_column(primary_key=True)
    left_id: Mapped[str] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    right_id: Mapped[str] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(24))
    features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    decided_by: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str] = mapped_column(Text, default="")
    history: Mapped[list] = mapped_column(JSON, default=list)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


# --------------------------------------------------------------------------- lake
class Dataset(Base):
    __tablename__ = "lake_datasets"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    description: Mapped[str] = mapped_column(Text, default="")
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    schema: Mapped[list[dict]] = mapped_column(JSON, default=list)
    checks: Mapped[list[dict]] = mapped_column(JSON, default=list)
    primary_key: Mapped[str | None] = mapped_column(String(120))
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DatasetTransaction(Base):
    __tablename__ = "lake_transactions"
    __table_args__ = (Index("ix_lake_tx", "dataset", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset: Mapped[str] = mapped_column(ForeignKey("lake_datasets.name", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))  # SNAPSHOT | APPEND | UPDATE | DELETE
    files: Mapped[list[str]] = mapped_column(JSON, default=list)
    removed: Mapped[list[str]] = mapped_column(JSON, default=list)
    rows: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="open")
    origin: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    checks: Mapped[list[dict]] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    message: Mapped[str] = mapped_column(Text, default="")


class Transform(Base):
    __tablename__ = "lake_transforms"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    description: Mapped[str] = mapped_column(Text, default="")
    sql: Mapped[str] = mapped_column(Text)
    inputs: Mapped[list[str]] = mapped_column(JSON, default=list)
    output: Mapped[str] = mapped_column(String(80))
    mode: Mapped[str] = mapped_column(String(12), default="snapshot")
    last_inputs: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ColumnLineage(Base):
    __tablename__ = "lake_column_lineage"
    __table_args__ = (Index("ix_lineage_out", "output_dataset", "output_column"),
                      Index("ix_lineage_in", "input_dataset", "input_column"))
    id: Mapped[int] = mapped_column(primary_key=True)
    transform: Mapped[str] = mapped_column(String(80))
    output_dataset: Mapped[str] = mapped_column(String(80))
    output_column: Mapped[str] = mapped_column(String(120))
    input_dataset: Mapped[str] = mapped_column(String(80))
    input_column: Mapped[str] = mapped_column(String(120))


# --------------------------------------------------------------------------- ontologia por dados
class ObjectBinding(Base):
    """Liga um dataset do lake a um tipo de objeto. A materialização é idempotente."""

    __tablename__ = "object_bindings"
    id: Mapped[int] = mapped_column(primary_key=True)
    type_key: Mapped[str] = mapped_column(ForeignKey("entity_types.key"))
    dataset: Mapped[str] = mapped_column(ForeignKey("lake_datasets.name"))
    id_prefix: Mapped[str] = mapped_column(String(40))
    pk_column: Mapped[str] = mapped_column(String(120))
    title_column: Mapped[str] = mapped_column(String(120))
    property_map: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    identifier_map: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    lat_column: Mapped[str | None] = mapped_column(String(120))
    lon_column: Mapped[str | None] = mapped_column(String(120))
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    last_tx: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(120), default="system")


class LinkBinding(Base):
    __tablename__ = "link_bindings"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(64))
    dataset: Mapped[str] = mapped_column(ForeignKey("lake_datasets.name"))
    source_prefix: Mapped[str] = mapped_column(String(40))
    source_column: Mapped[str] = mapped_column(String(120))
    target_prefix: Mapped[str] = mapped_column(String(40))
    target_column: Mapped[str] = mapped_column(String(120))
    valid_from_column: Mapped[str | None] = mapped_column(String(120))
    valid_to_column: Mapped[str | None] = mapped_column(String(120))
    property_map: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    last_tx: Mapped[int | None] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(120), default="system")


class ActionType(Base):
    __tablename__ = "action_types"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    target_type: Mapped[str | None] = mapped_column(String(64))
    parameters: Mapped[list[dict]] = mapped_column(JSON, default=list)
    criteria: Mapped[list[dict]] = mapped_column(JSON, default=list)
    rules: Mapped[list[dict]] = mapped_column(JSON, default=list)
    writeback: Mapped[str | None] = mapped_column(String(80))
    requires_justification: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ActionLog(Base):
    __tablename__ = "action_log"
    __table_args__ = (Index("ix_action_log_key", "action_key", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    action_key: Mapped[str] = mapped_column(String(64))
    action_version: Mapped[int] = mapped_column(Integer)
    username: Mapped[str] = mapped_column(String(120))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    edited: Mapped[list[str]] = mapped_column(JSON, default=list)
    writeback: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    justification: Mapped[str] = mapped_column(Text, default="")


# --------------------------------------------------------------------------- fontes do cliente
class Source(Base):
    __tablename__ = "client_sources"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # sql | rest | pasta | envio
    description: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dataset: Mapped[str] = mapped_column(String(80))
    mode: Mapped[str] = mapped_column(String(10), default="append")
    cursor: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    schedule_minutes: Mapped[int | None] = mapped_column(Integer)
    token_hash: Mapped[str | None] = mapped_column(String(64))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str] = mapped_column(String(12), default="nunca")
    last_message: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(120), default="system")


# --------------------------------------------------------------------------- geo e defesa
class AreaOfInterest(Base):
    __tablename__ = "areas_of_interest"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(24), default="aoi")  # aoi | geocerca | exclusao
    geometry: Mapped[dict[str, Any]] = mapped_column(JSON)
    bbox: Mapped[list[float]] = mapped_column(JSON)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Track(Base):
    """Trilha geotemporal. Propriedades estáticas e vivas ficam separadas, como no Geotime."""

    __tablename__ = "tracks"
    __table_args__ = (Index("ix_track_kind_seen", "kind", "last_t"),)
    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))  # aeronave | embarcacao | satelite | unidade | veiculo
    label: Mapped[str] = mapped_column(String(160))
    source: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(160))
    static: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    live: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    last_t: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    alt: Mapped[float | None] = mapped_column(Float)
    speed: Mapped[float | None] = mapped_column(Float)
    heading: Mapped[float | None] = mapped_column(Float)
    geohash: Mapped[str | None] = mapped_column(String(12), index=True)


class TrackPoint(Base):
    __tablename__ = "track_points"
    __table_args__ = (Index("ix_track_points", "track_id", "t"), Index("ix_track_points_t", "t"))
    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[str] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    t: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    alt: Mapped[float | None] = mapped_column(Float)
    speed: Mapped[float | None] = mapped_column(Float)
    heading: Mapped[float | None] = mapped_column(Float)
    live: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class CopAlert(Base):
    """Item da caixa de alertas do quadro operacional."""

    __tablename__ = "cop_alerts"
    __table_args__ = (UniqueConstraint("dedup", name="uq_cop_alert_dedup"), Index("ix_cop_alert_at", "status", "at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    track_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    aoi_id: Mapped[int | None] = mapped_column(Integer)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    status: Mapped[str] = mapped_column(String(12), default="novo")
    assignee: Mapped[str | None] = mapped_column(String(120))
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    dedup: Mapped[str] = mapped_column(String(160))
    history: Mapped[list] = mapped_column(JSON, default=list)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class Route(Base):
    __tablename__ = "routes"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(160))
    mode: Mapped[str] = mapped_column(String(12))  # aereo | maritimo | terrestre | fluvial
    waypoints: Mapped[list[dict]] = mapped_column(JSON)
    speed_kmh: Mapped[float] = mapped_column(Float)
    departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    buffer_km: Mapped[float] = mapped_column(Float, default=10)
    status: Mapped[str] = mapped_column(String(14), default="rascunho")
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    analysis: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String(120))
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class ObservationRequest(Base):
    """Pedido de observação de uma área: pergunta, plano de passagens úteis e cenas entregues pelos catálogos."""

    __tablename__ = "observation_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas_of_interest.id"), index=True)
    question: Mapped[str] = mapped_column(String(24))
    priority: Mapped[str] = mapped_column(String(10), default="rotina")  # rotina | urgente
    window_hours: Mapped[int] = mapped_column(default=72)
    min_coverage: Mapped[float] = mapped_column(Float, default=90)
    max_cloud: Mapped[float] = mapped_column(Float, default=60)
    status: Mapped[str] = mapped_column(String(12), default="planejado")
    note: Mapped[str] = mapped_column(String(1000), default="")
    plan: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    deliveries: Mapped[list[dict]] = mapped_column(JSON, default=list)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class DistributionReview(Base):
    """Escolha humana no exercício, sem efeito sobre encomendas ou estoque reais."""

    __tablename__ = "distribution_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    created_by: Mapped[str] = mapped_column(String(120), index=True)
    plan: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(700))
    snapshot: Mapped[dict] = mapped_column(JSON)


class ObservationBrief(Base):
    """Cenas verificadas para passagem de plantão. As notas não alteram as evidências."""

    __tablename__ = "observation_briefs"
    id: Mapped[int] = mapped_column(primary_key=True)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas_of_interest.id"), index=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), index=True)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    area_name: Mapped[str] = mapped_column(String(160))
    question: Mapped[str] = mapped_column(String(24))
    markings: Mapped[list[str]] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)
    notes: Mapped[list] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


__all__ = [
    "ObservationBrief", "DistributionReview",
    "Marking", "MarkingGrant", "Checkpoint", "PersonalDataAccess", "RetentionPolicy", "Identifier",
    "ResolutionCandidate", "Dataset", "DatasetTransaction", "Transform", "ColumnLineage", "ObjectBinding",
    "LinkBinding", "ActionType", "ActionLog", "Source", "AreaOfInterest", "Track", "TrackPoint", "CopAlert",
    "ObservationRequest",
    "Route",
]
