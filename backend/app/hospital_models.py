"""Tabelas do produto Saúde: estrutura do hospital, censo, regulação, altas, centro cirúrgico, escala e integração.

O prontuário do hospital continua sendo o registro oficial. Estas tabelas guardam o que a operação precisa para
coordenar leitos e equipes. Identificadores de pacientes entram pseudonimizados e o nome fica cifrado.
"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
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


class Hospital(Base):
    __tablename__ = "hosp_hospitals"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)  # CNES ou código local
    name: Mapped[str] = mapped_column(String(200))
    municipio: Mapped[str] = mapped_column(String(7), default="")
    # integrado: o censo vem do prontuário (HL7/FHIR); manual: o Mirante registra as movimentações.
    mode: Mapped[str] = mapped_column(String(12), default="integrado")
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class HospitalUnit(Base):
    __tablename__ = "hosp_units"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # hospital:codigo
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(16))  # ps | enfermaria | pediatria | maternidade | semi | uti | rpa
    care_level: Mapped[str] = mapped_column(String(20), default="intermediario")
    specialty: Mapped[str] = mapped_column(String(40), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class HospitalBed(Base):
    __tablename__ = "hosp_beds"
    __table_args__ = (Index("ix_hosp_bed_unit", "unit_id", "status"),)
    id: Mapped[str] = mapped_column(String(120), primary_key=True)  # hospital:unidade:leito
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"), index=True)
    unit_id: Mapped[str] = mapped_column(ForeignKey("hosp_units.id"))
    room: Mapped[str] = mapped_column(String(40), default="")
    code: Mapped[str] = mapped_column(String(40))
    # livre | ocupado | higienizacao | bloqueado | reservado
    status: Mapped[str] = mapped_column(String(14), default="livre")
    status_since: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    isolation: Mapped[bool] = mapped_column(Boolean, default=False)
    sus: Mapped[bool] = mapped_column(Boolean, default=True)
    encounter_id: Mapped[int | None] = mapped_column(Integer)
    reserved_encounter: Mapped[int | None] = mapped_column(Integer)
    reserved_request: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(200), default="")
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class Encounter(Base):
    """Atendimento (pronto-socorro ou internação) visto pela operação. Não substitui o prontuário."""

    __tablename__ = "hosp_encounters"
    __table_args__ = (UniqueConstraint("hospital", "visit", name="uq_hosp_encounter_visit"),
                      Index("ix_hosp_encounter_status", "hospital", "status"),
                      Index("ix_hosp_encounter_patient", "patient_key"))
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"))
    visit: Mapped[str] = mapped_column(String(40))  # número do atendimento no prontuário
    patient_key: Mapped[str] = mapped_column(String(40))  # pseudônimo (HMAC) do identificador do paciente
    name_sealed: Mapped[str] = mapped_column(Text, default="")  # nome cifrado
    initials: Mapped[str] = mapped_column(String(12), default="")
    sex: Mapped[str] = mapped_column(String(1), default="U")
    age: Mapped[int | None] = mapped_column(Integer)
    # pronto_socorro | aguardando_leito | internado | alta | cancelado
    status: Mapped[str] = mapped_column(String(18), default="pronto_socorro")
    origin: Mapped[str] = mapped_column(String(14), default="ps")  # ps | eletiva | regulacao | rpa | transferencia
    needed_kind: Mapped[str] = mapped_column(String(16), default="")
    specialty: Mapped[str] = mapped_column(String(40), default="")
    care_level: Mapped[str] = mapped_column(String(20), default="")
    isolation: Mapped[bool] = mapped_column(Boolean, default=False)
    unit_id: Mapped[str | None] = mapped_column(String(80))
    bed_id: Mapped[str | None] = mapped_column(String(120))
    arrived_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    admitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    discharged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_discharge: Mapped[date | None] = mapped_column(Date)
    ready_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # domicilio | domicilio_apoio | retaguarda | longa_permanencia | transferencia | obito
    destination: Mapped[str] = mapped_column(String(20), default="")
    lounge: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(8), default="hl7")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class DischargeTask(Base):
    """Pendência que segura a alta, com dono e equipe, compartilhada entre os serviços."""

    __tablename__ = "hosp_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    encounter_id: Mapped[int] = mapped_column(ForeignKey("hosp_encounters.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    team: Mapped[str] = mapped_column(String(16))
    description: Mapped[str] = mapped_column(String(300), default="")
    owner: Mapped[str] = mapped_column(String(120), default="")
    due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10), default="aberta")  # aberta | concluida | cancelada
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    done_by: Mapped[str | None] = mapped_column(String(120))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BedRequest(Base):
    """Pedido de vaga vindo da central de regulação ou de outro serviço."""

    __tablename__ = "hosp_bed_requests"
    __table_args__ = (Index("ix_hosp_request_status", "hospital", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"))
    origin: Mapped[str] = mapped_column(String(160))
    protocol: Mapped[str] = mapped_column(String(60), default="")
    initials: Mapped[str] = mapped_column(String(12), default="")
    age: Mapped[int | None] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(1), default="U")
    needed_kind: Mapped[str] = mapped_column(String(16))
    isolation: Mapped[bool] = mapped_column(Boolean, default=False)
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1 (mais urgente) a 4
    summary: Mapped[str] = mapped_column(String(500), default="")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    # pendente | aceito | recusado | cancelado | internado
    status: Mapped[str] = mapped_column(String(10), default="pendente")
    bed_id: Mapped[str | None] = mapped_column(String(120))
    encounter_id: Mapped[int | None] = mapped_column(Integer)
    decided_by: Mapped[str | None] = mapped_column(String(120))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(300), default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class SurgerySession(Base):
    __tablename__ = "hosp_or_sessions"
    __table_args__ = (Index("ix_hosp_session_day", "hospital", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"))
    room: Mapped[str] = mapped_column(String(40))
    day: Mapped[date] = mapped_column(Date)
    start: Mapped[str] = mapped_column(String(5), default="07:00")
    minutes: Mapped[int] = mapped_column(Integer, default=360)
    specialty: Mapped[str] = mapped_column(String(40))
    surgeon: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(10), default="ativa")  # ativa | cancelada
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)


class SurgeryCase(Base):
    """Paciente na fila de cirurgia eletiva."""

    __tablename__ = "hosp_or_cases"
    __table_args__ = (Index("ix_hosp_case_status", "hospital", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"))
    patient_key: Mapped[str] = mapped_column(String(40))
    name_sealed: Mapped[str] = mapped_column(Text, default="")
    initials: Mapped[str] = mapped_column(String(12), default="")
    age: Mapped[int | None] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(1), default="U")
    specialty: Mapped[str] = mapped_column(String(40))
    procedure: Mapped[str] = mapped_column(String(200))
    code: Mapped[str] = mapped_column(String(20), default="")  # SIGTAP ou TUSS, quando houver
    priority: Mapped[int] = mapped_column(Integer, default=3)
    listed_at: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int] = mapped_column(Integer, default=90)
    preop: Mapped[str] = mapped_column(String(10), default="pendente")  # pendente | apto | inapto
    last_contact: Mapped[date | None] = mapped_column(Date)
    needs_icu: Mapped[bool] = mapped_column(Boolean, default=False)
    destination_kind: Mapped[str] = mapped_column(String(16), default="enfermaria")
    # aguardando | agendado | realizado | retirado
    status: Mapped[str] = mapped_column(String(10), default="aguardando")
    session_id: Mapped[int | None] = mapped_column(ForeignKey("hosp_or_sessions.id"))
    position: Mapped[int | None] = mapped_column(Integer)
    removed_reason: Mapped[str] = mapped_column(String(200), default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class StaffShift(Base):
    """Plantão de um profissional de enfermagem numa unidade."""

    __tablename__ = "hosp_shifts"
    __table_args__ = (Index("ix_hosp_shift_day", "hospital", "day", "shift"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(ForeignKey("hosp_hospitals.code"))
    unit_id: Mapped[str] = mapped_column(ForeignKey("hosp_units.id"))
    home_unit_id: Mapped[str] = mapped_column(String(80))
    day: Mapped[date] = mapped_column(Date)
    shift: Mapped[str] = mapped_column(String(1))  # D (7h-19h) | N (19h-7h)
    role: Mapped[str] = mapped_column(String(10))  # enfermeiro | tecnico
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="escalado")  # escalado | falta
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version}


class HospitalEvent(Base):
    """Mensagem recebida do prontuário (HL7 v2 ou FHIR), com o resultado da aplicação."""

    __tablename__ = "hosp_events"
    __table_args__ = (Index("ix_hosp_event_at", "hospital", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    hospital: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(12))
    source: Mapped[str] = mapped_column(String(8), default="hl7")
    message_id: Mapped[str] = mapped_column(String(80), default="")
    digest: Mapped[str] = mapped_column(String(64), default="")
    encounter_id: Mapped[int | None] = mapped_column(Integer)
    unit_id: Mapped[str | None] = mapped_column(String(80))
    bed_id: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), default="aplicado")  # aplicado | ignorado | erro
    detail: Mapped[str] = mapped_column(String(500), default="")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)


class HospitalAction(Base):
    """Decisão tomada no Mirante. Quando o prontuário é a fonte, fica pendente até a integração confirmar."""

    __tablename__ = "hosp_actions"
    __table_args__ = (Index("ix_hosp_action_status", "hospital", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    hospital: Mapped[str] = mapped_column(String(32))
    username: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(24))
    encounter_id: Mapped[int | None] = mapped_column(Integer)
    bed_id: Mapped[str | None] = mapped_column(String(120))
    request_id: Mapped[int | None] = mapped_column(Integer)
    case_id: Mapped[int | None] = mapped_column(Integer)
    shift_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Onde a decisão precisa ser lançada: prontuario | agenda_cirurgica | escala | "" (só no Mirante).
    target: Mapped[str] = mapped_column(String(20), default="")
    # registrado | pendente | confirmado | divergente | dispensado
    status: Mapped[str] = mapped_column(String(10), default="registrado")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(300), default="")


class HealthKey(Base):
    """Chave gerada quando MIRANTE_SAUDE_CHAVE não foi configurada (só para avaliação)."""

    __tablename__ = "hosp_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    secret: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class NetworkBulletin(Base):
    """Boletim agregado de um hospital da rede, sem dados de pacientes."""

    __tablename__ = "hosp_bulletins"
    __table_args__ = (Index("ix_hosp_bulletin_hospital", "hospital", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    hospital: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    municipio: Mapped[str] = mapped_column(String(7), default="")
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    received_by: Mapped[str] = mapped_column(String(120))
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    nedocs: Mapped[float | None] = mapped_column(Float)
