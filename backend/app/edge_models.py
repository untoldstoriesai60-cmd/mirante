"""Tabelas da IA governada, da operação na borda e dos pacotes offline assinados."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _now() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------- IA governada
class AIRun(Base):
    """Registro de uma execução de IA: quem pediu, o que a IA leu, que ferramentas usou e o que respondeu."""

    __tablename__ = "ai_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    node: Mapped[str] = mapped_column(String(64), default="")
    username: Mapped[str] = mapped_column(String(120), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # agente | copiloto | avaliacao | regra
    agent: Mapped[str] = mapped_column(String(120), default="")
    model: Mapped[str] = mapped_column(String(120), default="")
    engine: Mapped[str] = mapped_column(String(20), default="")
    task: Mapped[str] = mapped_column(Text, default="")
    answer: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list[dict]] = mapped_column(JSON, default=list)
    read_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    redacted: Mapped[int] = mapped_column(Integer, default=0)
    proposals: Mapped[list[int]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(10), default="ok")  # ok | erro
    error: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[float] = mapped_column(Float, default=0)


class AIProposal(Base):
    """Ação proposta pela IA. Só vira mudança quando uma pessoa aprova."""

    __tablename__ = "ai_proposals"
    __table_args__ = (Index("ix_ai_proposals_status", "status", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[str] = mapped_column(String(40), unique=True)
    node: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    run_id: Mapped[int | None] = mapped_column(Integer)
    agent: Mapped[str] = mapped_column(String(120), default="")
    requested_by: Mapped[str] = mapped_column(String(120))
    action_key: Mapped[str] = mapped_column(String(64))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    justification: Mapped[str] = mapped_column(Text, default="")
    # pendente | aprovada | rejeitada | falhou | avaliacao
    status: Mapped[str] = mapped_column(String(12), default="pendente")
    reviewed_by: Mapped[str] = mapped_column(String(120), default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AIEval(Base):
    """Caso de avaliação de um agente: tarefa, perfil de quem pede e verificações esperadas."""

    __tablename__ = "ai_evals"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    agent: Mapped[str] = mapped_column(String(120))
    task: Mapped[str] = mapped_column(Text)
    profile: Mapped[str] = mapped_column(String(20), default="sem_habilitacao")  # sem_habilitacao | quem_executa
    checks: Mapped[list[dict]] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_passed: Mapped[bool | None] = mapped_column(Boolean)
    last_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


# --------------------------------------------------------------------------- borda e sincronização
class SyncConfig(Base):
    """Configuração de sincronização desta instalação (uma linha)."""

    __tablename__ = "sync_config"
    id: Mapped[int] = mapped_column(primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    node_id: Mapped[str] = mapped_column(String(64), default="")
    node_name: Mapped[str] = mapped_column(String(160), default="")
    role: Mapped[str] = mapped_column(String(10), default="central")  # central | borda
    central_url: Mapped[str] = mapped_column(String(300), default="")
    token: Mapped[str] = mapped_column(String(120), default="")  # token desta borda junto à central
    pushed_seq: Mapped[int] = mapped_column(Integer, default=0)  # último registro local enviado à central
    cursor_full: Mapped[int] = mapped_column(Integer, default=0)  # último registro da central recebido completo
    cursor_meta: Mapped[int] = mapped_column(Integer, default=0)  # idem, em banda baixa (só metadados)
    low_bandwidth: Mapped[bool] = mapped_column(Boolean, default=False)
    link_up: Mapped[bool] = mapped_column(Boolean, default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class EdgeNode(Base):
    """Borda registrada na central, com as marcações que ela pode receber."""

    __tablename__ = "edge_nodes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    token_hash: Mapped[str] = mapped_column(String(64))
    grants: Mapped[list[str]] = mapped_column(JSON, default=list)
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # filtros: tipos, uf, caixa geográfica
    public_key: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_seq: Mapped[int] = mapped_column(Integer, default=0)  # último registro da borda aceito
    package_cursor: Mapped[int] = mapped_column(Integer, default=0)  # último registro entregue por pacote
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class ChangeRecord(Base):
    """Mudança em objeto sincronizável. A sequência local é o cursor da replicação."""

    __tablename__ = "change_records"
    __table_args__ = (UniqueConstraint("uid", name="uq_change_uid"), Index("ix_change_origin", "origin", "seq"))
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    uid: Mapped[str] = mapped_column(String(64))
    origin: Mapped[str] = mapped_column(String(64))  # nó onde a mudança nasceu
    hlc: Mapped[str] = mapped_column(String(48))
    base_hlc: Mapped[str] = mapped_column(String(48), default="")
    kind: Mapped[str] = mapped_column(String(16))  # entity | relation | event | action_log | ai_run | ai_proposal
    object_id: Mapped[str] = mapped_column(String(300), index=True)
    op: Mapped[str] = mapped_column(String(8))  # upsert | delete
    fields: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    markings: Mapped[list[str]] = mapped_column(JSON, default=list)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SyncMeta(Base):
    """Relógio por campo de cada objeto replicado, para mesclar edições feitas dos dois lados."""

    __tablename__ = "sync_meta"
    key: Mapped[str] = mapped_column(String(320), primary_key=True)  # tipo:id
    hlc: Mapped[str] = mapped_column(String(48), default="")
    fields: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class SyncConflict(Base):
    """Campo editado nos dois lados com valores diferentes. A regra escolhe um vencedor; a pessoa confere."""

    __tablename__ = "sync_conflicts"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    kind: Mapped[str] = mapped_column(String(16))
    object_id: Mapped[str] = mapped_column(String(300))
    field: Mapped[str] = mapped_column(String(160))
    local_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    local_hlc: Mapped[str] = mapped_column(String(48))
    remote_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    remote_hlc: Mapped[str] = mapped_column(String(48))
    remote_origin: Mapped[str] = mapped_column(String(64))
    # Valor comum antes das duas edições, quando conhecido: permite somar as duas mudanças num contador.
    base_value: Mapped[Any] = mapped_column(JSON, nullable=True)
    has_base: Mapped[bool] = mapped_column(Boolean, default=False)
    winner: Mapped[str] = mapped_column(String(8))  # local | remoto
    # aberto | mantido | trocado | somado | superado
    status: Mapped[str] = mapped_column(String(12), default="aberto")
    resolved_by: Mapped[str] = mapped_column(String(120), default="")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NodeReplica(Base):
    """Objetos já entregues a cada borda, para retirar o que deixar de ser permitido a ela."""

    __tablename__ = "node_replicas"
    node_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    key: Mapped[str] = mapped_column(String(320), primary_key=True)


# --------------------------------------------------------------------------- pacotes assinados
class TrustedKey(Base):
    """Chave pública aceita para pacotes offline."""

    __tablename__ = "trusted_keys"
    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    public_key: Mapped[str] = mapped_column(Text)
    added_by: Mapped[str] = mapped_column(String(120), default="system")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class PackageRecord(Base):
    """Pacote gerado ou importado. O identificador impede importar o mesmo pacote duas vezes."""

    __tablename__ = "package_records"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    direction: Mapped[str] = mapped_column(String(10))  # gerado | importado
    kind: Mapped[str] = mapped_column(String(12))  # dados | atualizacao
    origin: Mapped[str] = mapped_column(String(64), default="")
    target: Mapped[str] = mapped_column(String(64), default="")
    signer: Mapped[str] = mapped_column(String(64), default="")
    version: Mapped[str] = mapped_column(String(40), default="")
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    # gerado | aplicado | rejeitado | preparado | instalado | revertido
    status: Mapped[str] = mapped_column(String(12))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    by: Mapped[str] = mapped_column(String(120), default="system")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


__all__ = [
    "AIRun", "AIProposal", "AIEval", "SyncConfig", "EdgeNode", "ChangeRecord", "SyncMeta", "SyncConflict",
    "NodeReplica", "TrustedKey", "PackageRecord",
]
