"""Operação hospitalar: estrutura, censo vindo do prontuário, alocação de leitos, regulação, altas e conciliação.

Desenho (docs/pesquisa-hospitais.md):
- O prontuário (MV, Tasy, AGHU...) é o registro oficial. Internação, transferência e alta chegam por HL7 v2 ou FHIR.
- O Mirante é dono do que a operação coordena: reservas de leito, higienização, previsão e prontidão para alta,
  pendências de alta por equipe, pedidos da regulação, fila cirúrgica, escala.
- Decisões que precisam ir para o prontuário ficam pendentes até a integração mostrar que foram lançadas.
- Hospital sem integração usa o modo manual: o Mirante registra as movimentações com os mesmos eventos ADT.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..hospital_models import (
    BedRequest,
    DischargeTask,
    Encounter,
    HealthKey,
    Hospital,
    HospitalAction,
    HospitalBed,
    HospitalEvent,
    HospitalUnit,
)
from . import hl7
from .hl7 import LOCAL_TZ

UNIT_KINDS = {
    "ps": "Pronto-socorro",
    "enfermaria": "Enfermaria",
    "pediatria": "Pediatria",
    "maternidade": "Maternidade",
    "semi": "Semi-intensiva",
    "uti": "UTI",
    "rpa": "Recuperação pós-anestésica",
}
INPATIENT_KINDS = ("enfermaria", "pediatria", "maternidade", "semi", "uti")
CRITICAL_KINDS = ("semi", "uti")
# Parecer Normativo Cofen nº 1/2024, itens 2.8 e 3.0: horas de enfermagem por paciente nas 24 horas e percentual
# mínimo de enfermeiros no total da equipe.
CARE_LEVELS = {
    "minimo": ("Cuidado mínimo", 4, 0.33),
    "intermediario": ("Cuidado intermediário", 6, 0.33),
    "alta_dependencia": ("Alta dependência", 10, 0.36),
    "semi_intensivo": ("Semi-intensivo", 10, 0.42),
    "intensivo": ("Intensivo", 18, 0.52),
}
DEFAULT_CARE = {"enfermaria": "intermediario", "pediatria": "intermediario", "maternidade": "intermediario",
                "semi": "semi_intensivo", "uti": "intensivo", "ps": "intermediario", "rpa": "semi_intensivo"}
DESTINATIONS = {
    "domicilio": "Domicílio, sem novas necessidades",
    "domicilio_apoio": "Domicílio com apoio (atenção domiciliar, home care)",
    "retaguarda": "Leito de retaguarda ou cuidados prolongados",
    "longa_permanencia": "Instituição de longa permanência",
    "transferencia": "Transferência para outro hospital",
    "obito": "Óbito",
}
TASK_KINDS = {
    "exame": "Exame ou resultado",
    "parecer": "Parecer de especialista",
    "procedimento": "Procedimento",
    "medicacao": "Medicação de alta",
    "servico_social": "Avaliação social",
    "transporte": "Transporte",
    "familia": "Família ou acompanhante",
    "vaga_externa": "Vaga em retaguarda ou longa permanência",
    "equipamento": "Equipamento ou atenção domiciliar",
    "documentacao": "Relatório e documentos de alta",
    "outro": "Outra pendência",
}
TEAMS = {
    "medica": "Equipe médica",
    "enfermagem": "Enfermagem",
    "multiprofissional": "Fisioterapia, nutrição e outras",
    "servico_social": "Serviço social",
    "farmacia": "Farmácia",
    "transporte": "Transporte",
    "nir": "Núcleo Interno de Regulação",
    "externo": "Rede externa (município, assistência social, operadora)",
}
TARGETS = {
    "prontuario": "Prontuário",
    "agenda_cirurgica": "Agenda cirúrgica",
    "lista_espera": "Lista de espera",
    "escala": "Sistema de escala",
    "central_regulacao": "Central de regulação",
}
# Pendências que podem ser resolvidas na sala de alta, com o leito já liberado.
LOUNGE_TASKS = {"transporte", "medicacao", "documentacao", "familia"}
BED_STATUSES = {"livre": "Livre", "ocupado": "Ocupado", "higienizacao": "Em higienização", "bloqueado": "Bloqueado",
                "reservado": "Reservado"}


class HospitalError(Exception):
    """Erro de regra de negócio ao aplicar um evento ou uma decisão."""


# --------------------------------------------------------------------------- tempo
def now() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def today() -> date:
    return now().astimezone(LOCAL_TZ).date()


def hours_since(value: datetime | None, ref: datetime | None = None) -> float | None:
    value = aware(value)
    if value is None:
        return None
    return max(0.0, ((ref or now()) - value).total_seconds() / 3600)


def iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return aware(value).isoformat()
    return value.isoformat()


# --------------------------------------------------------------------------- chave, pseudônimo e cifra
def _master(db: Session) -> bytes:
    configured = get_settings().saude_chave.get_secret_value()
    if configured:
        return hashlib.sha256(configured.encode()).digest()
    row = db.scalar(select(HealthKey).order_by(HealthKey.id))
    if row is None:
        row = HealthKey(secret=secrets.token_hex(32))
        db.add(row)
        db.flush()
    return hashlib.sha256(row.secret.encode()).digest()


def key_source() -> str:
    return "configurada" if get_settings().saude_chave.get_secret_value() else "gerada no banco"


def _derive(db: Session, label: bytes) -> bytes:
    return hmac.new(_master(db), label, hashlib.sha256).digest()


def pseudonym(db: Session, hospital: str, id_type: str, value: str) -> str:
    """HMAC do identificador, por hospital: o mesmo paciente tem chaves diferentes em hospitais diferentes."""
    msg = f"{hospital}|{id_type.upper()}|{value.strip().upper()}".encode()
    return hmac.new(_derive(db, b"pseudonimo"), msg, hashlib.sha256).hexdigest()[:24]


def _fernet(db: Session) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(_derive(db, b"cifra")))


def seal(db: Session, text: str) -> str:
    return _fernet(db).encrypt(text.encode()).decode() if text else ""


def unseal(db: Session, token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet(db).decrypt(token.encode()).decode()
    except InvalidToken:
        return "[chave diferente: nome ilegível]"


def initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p[:1].isalpha() and p.lower() not in {"da", "de", "do", "das",
                                                                                                "dos", "e"}]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][0].upper() + "."
    return f"{parts[0][0].upper()}. {parts[-1][0].upper()}."


# --------------------------------------------------------------------------- estrutura
def unit_key(hospital: str, code: str) -> str:
    return f"{hospital}:{code}"


def bed_key(hospital: str, unit: str, bed: str) -> str:
    return f"{hospital}:{unit}:{bed}"


def get_hospital(db: Session, code: str | None) -> Hospital:
    if code:
        hosp = db.get(Hospital, code)
        if hosp is None:
            raise HTTPException(404, "Hospital não encontrado.")
        return hosp
    hosp = db.scalar(select(Hospital).order_by(Hospital.simulated, Hospital.code))
    if hosp is None:
        raise HTTPException(404, "Nenhum hospital cadastrado. Cadastre a estrutura ou crie o hospital de demonstração.")
    return hosp


def units(db: Session, hospital: str) -> list[HospitalUnit]:
    db.flush()  # a sessão não faz autoflush; consultas precisam ver as mudanças da transação
    return list(db.scalars(select(HospitalUnit).where(HospitalUnit.hospital == hospital, HospitalUnit.active)
                           .order_by(HospitalUnit.code)))


def beds(db: Session, hospital: str) -> list[HospitalBed]:
    db.flush()
    return list(db.scalars(select(HospitalBed).where(HospitalBed.hospital == hospital)
                           .order_by(HospitalBed.unit_id, HospitalBed.room, HospitalBed.code)))


def active_encounters(db: Session, hospital: str) -> list[Encounter]:
    db.flush()
    return list(db.scalars(select(Encounter).where(
        Encounter.hospital == hospital,
        Encounter.status.in_(("pronto_socorro", "aguardando_leito", "internado", "pre_internacao")))))


def save_structure(db: Session, hospital: dict[str, Any], unit_rows: list[dict[str, Any]],
                   bed_rows: list[dict[str, Any]]) -> Hospital:
    code = hospital["codigo"]
    hosp = db.get(Hospital, code) or Hospital(code=code, name=hospital["nome"])
    hosp.name = hospital["nome"]
    hosp.municipio = hospital.get("municipio", "") or ""
    hosp.mode = hospital.get("modo", hosp.mode or "integrado")
    hosp.params = {**(hosp.params or {}), **(hospital.get("parametros") or {})}
    hosp.simulated = bool(hospital.get("simulado", hosp.simulated or False))
    db.add(hosp)
    db.flush()
    for row in unit_rows:
        if row["tipo"] not in UNIT_KINDS:
            raise HTTPException(422, f"Tipo de unidade desconhecido: {row['tipo']}")
        key = unit_key(code, row["codigo"])
        unit = db.get(HospitalUnit, key) or HospitalUnit(id=key, hospital=code, code=row["codigo"])
        unit.name = row["nome"]
        unit.kind = row["tipo"]
        unit.care_level = row.get("nivel_cuidado") or DEFAULT_CARE[row["tipo"]]
        if unit.care_level not in CARE_LEVELS:
            raise HTTPException(422, f"Nível de cuidado desconhecido: {unit.care_level}")
        unit.specialty = row.get("especialidade", "") or ""
        unit.active = bool(row.get("ativa", True))
        db.add(unit)
    db.flush()
    for row in bed_rows:
        ukey = unit_key(code, row["unidade"])
        if db.get(HospitalUnit, ukey) is None:
            raise HTTPException(422, f"Unidade {row['unidade']} não cadastrada.")
        key = bed_key(code, row["unidade"], row["codigo"])
        bed = db.get(HospitalBed, key) or HospitalBed(id=key, hospital=code, unit_id=ukey, code=row["codigo"],
                                                      status="livre", status_since=now())
        bed.room = row.get("quarto", "") or ""
        bed.isolation = bool(row.get("isolamento", False))
        bed.sus = bool(row.get("sus", True))
        db.add(bed)
    db.flush()
    return hosp


# --------------------------------------------------------------------------- registro de ações
def record(db: Session, hosp: Hospital, username: str, kind: str, *, target: str = "", encounter: int | None = None,
           bed: str | None = None, request: int | None = None, case: int | None = None, shift: int | None = None,
           **detail: Any) -> HospitalAction:
    """Registra a decisão. Com destino externo, ela espera a confirmação.

    No hospital integrado, prontuário, agenda cirúrgica, lista de espera e escala são outros sistemas: a decisão fica
    pendente até a integração (ou a equipe que lança) confirmar. No modo manual o Mirante é o registro desses dados;
    só a resposta à central de regulação continua externa.
    """
    pending = bool(target) and (hosp.mode == "integrado" or target == "central_regulacao")
    item = HospitalAction(hospital=hosp.code, username=username, kind=kind, target=target if pending else "",
                          encounter_id=encounter, bed_id=bed, request_id=request, case_id=case, shift_id=shift,
                          detail=detail, status="pendente" if pending else "registrado")
    db.add(item)
    return item


def refresh_divergences(db: Session, hospital: str) -> int:
    db.flush()
    limit = now() - timedelta(hours=get_settings().saude_conciliacao_horas)
    rows = db.scalars(select(HospitalAction).where(HospitalAction.hospital == hospital,
                                                   HospitalAction.status == "pendente",
                                                   HospitalAction.target == "prontuario"))
    count = 0
    for item in rows:
        if aware(item.at) < limit:
            item.status = "divergente"
            item.note = f"Sem confirmação do prontuário em {get_settings().saude_conciliacao_horas} h."
            count += 1
    db.flush()
    return count


def _reconcile(db: Session, ev: HospitalEvent, enc: Encounter | None) -> None:
    db.flush()
    if enc is None or ev.kind not in ("A01", "A02"):
        return
    pending = db.scalars(select(HospitalAction).where(
        HospitalAction.hospital == ev.hospital, HospitalAction.encounter_id == enc.id,
        HospitalAction.status.in_(("pendente", "divergente")), HospitalAction.target == "prontuario"))
    for item in pending:
        if item.bed_id == ev.bed_id:
            item.status, item.note = "confirmado", f"Confirmado pelo evento {ev.kind} do prontuário."
        else:
            item.status = "divergente"
            item.note = f"O prontuário registrou outro leito ({(ev.bed_id or '').split(':', 1)[-1]})."
        item.confirmed_at, item.event_id = ev.at, ev.id


# --------------------------------------------------------------------------- aplicação de eventos ADT
@dataclass
class Applied:
    event: HospitalEvent
    encounter: Encounter | None


def _bed_for(db: Session, hosp: Hospital, unit: str, bed: str) -> HospitalBed | None:
    if not unit or not bed:
        return None
    return db.get(HospitalBed, bed_key(hosp.code, unit, bed))


def _require_bed(db: Session, hosp: Hospital, unit: str, bed: str) -> HospitalBed:
    if not unit:
        raise HospitalError("Local ausente (PV1-3).")
    if db.get(HospitalUnit, unit_key(hosp.code, unit)) is None:
        raise HospitalError(f"Unidade desconhecida: {unit}. Atualize a estrutura do hospital.")
    found = _bed_for(db, hosp, unit, bed)
    if found is None:
        raise HospitalError(f"Leito desconhecido: {unit} {bed or '(sem leito)'}. Atualize a estrutura do hospital.")
    return found


def _set_bed(bed: HospitalBed, status: str, at: datetime, encounter: int | None = None) -> None:
    bed.status = status
    bed.status_since = at
    bed.encounter_id = encounter
    if status in ("ocupado", "bloqueado", "higienizacao", "livre"):
        bed.reserved_encounter = None
        bed.reserved_request = None


def _release(db: Session, enc: Encounter, at: datetime, status: str = "higienizacao") -> None:
    if not enc.bed_id:
        return
    bed = db.get(HospitalBed, enc.bed_id)
    if bed is not None and bed.encounter_id == enc.id:
        _set_bed(bed, status, at)


def _occupy(db: Session, hosp: Hospital, enc: Encounter, bed: HospitalBed, at: datetime) -> str:
    note = ""
    if bed.status == "ocupado" and bed.encounter_id not in (None, enc.id):
        raise HospitalError(f"Leito {bed.code} ocupado por outro atendimento.")
    if bed.status == "reservado" and bed.reserved_encounter not in (None, enc.id):
        note = "Reserva de outro paciente desfeita pelo prontuário."
    if bed.reserved_request:
        req = db.get(BedRequest, bed.reserved_request)
        if req is not None and req.status == "aceito":
            req.status, req.encounter_id = "internado", enc.id
            enc.origin = "regulacao"
    if enc.bed_id and enc.bed_id != bed.id:
        _release(db, enc, at)
    unit = db.get(HospitalUnit, bed.unit_id)
    _set_bed(bed, "ocupado", at, enc.id)
    enc.unit_id, enc.bed_id = bed.unit_id, bed.id
    if unit is not None and unit.kind in INPATIENT_KINDS:
        enc.status = "internado"
        enc.needed_kind = ""
        level = unit.care_level
        if enc.age is not None and enc.age < 6 and level == "minimo":
            level = "intermediario"  # Parecer Cofen 1/2024: criança menor de 6 anos, no mínimo intermediário
        if not enc.care_level or unit.kind in CRITICAL_KINDS:
            enc.care_level = level
    return note


def _new_encounter(db: Session, hosp: Hospital, adt: hl7.Adt, simulated: bool) -> Encounter:
    pid_type, pid = (adt.id_type or "ATD", adt.patient_id) if adt.patient_id else ("ATD", adt.visit)
    enc = Encounter(hospital=hosp.code, visit=adt.visit, patient_key=pseudonym(db, hosp.code, pid_type, pid),
                    arrived_at=adt.at, source=adt.source, simulated=simulated, status="pronto_socorro")
    db.add(enc)
    db.flush()
    return enc


def _demographics(db: Session, enc: Encounter, adt: hl7.Adt) -> None:
    if adt.name:
        enc.name_sealed = seal(db, adt.name)
        enc.initials = initials(adt.name)
    if adt.sex and adt.sex != "U":
        enc.sex = adt.sex
    age = hl7.age_at(adt.birth, adt.at)
    if age is not None:
        enc.age = age
    if adt.specialty:
        enc.specialty = adt.specialty[:40]
    if adt.expected_discharge:
        enc.expected_discharge = adt.expected_discharge


def apply_adt(db: Session, adt: hl7.Adt, simulated: bool = False) -> Applied:
    """Aplica um evento ADT. Mensagem repetida (mesmo conteúdo) não é aplicada de novo."""
    db.flush()
    if adt.digest:
        seen = db.scalar(select(HospitalEvent).where(HospitalEvent.hospital == adt.hospital,
                                                     HospitalEvent.digest == adt.digest))
        if seen is not None:
            return Applied(seen, db.get(Encounter, seen.encounter_id) if seen.encounter_id else None)
    ev = HospitalEvent(at=adt.at, hospital=adt.hospital[:32], kind=adt.event, source=adt.source,
                       message_id=adt.message_id[:80], digest=adt.digest, simulated=simulated)
    enc: Encounter | None = None
    try:
        hosp = db.get(Hospital, adt.hospital)
        if hosp is None:
            raise HospitalError(f"Hospital desconhecido: {adt.hospital!r}. Cadastre a estrutura antes de integrar.")
        enc, note = _apply(db, hosp, adt, simulated)
        ev.detail = note
    except HospitalError as exc:
        ev.status, ev.detail = "erro", str(exc)[:500]
    if ev.status != "erro" and enc is None and adt.event != "A20":
        ev.status = "ignorado"
        ev.detail = ev.detail or "Atendimento desconhecido: nada a atualizar."
    if enc is not None:
        db.flush()
        ev.encounter_id, ev.unit_id, ev.bed_id = enc.id, enc.unit_id, enc.bed_id
    elif adt.event == "A20" and ev.status == "aplicado":
        ev.bed_id = bed_key(adt.hospital, adt.unit, adt.bed)
        ev.unit_id = unit_key(adt.hospital, adt.unit)
    db.add(ev)
    db.flush()
    if ev.status == "aplicado":
        _reconcile(db, ev, enc)
    return Applied(ev, enc)


def _apply(db: Session, hosp: Hospital, adt: hl7.Adt, simulated: bool) -> tuple[Encounter | None, str]:
    at = aware(adt.at) or now()
    if adt.event == "A20":
        bed = _require_bed(db, hosp, adt.unit, adt.bed)
        if not adt.bed_status:
            raise HospitalError("Situação do leito ausente ou desconhecida (NPU-2).")
        if bed.status == "ocupado" and adt.bed_status != "ocupado":
            raise HospitalError(f"Leito {bed.code} está ocupado no censo; registre a alta ou a transferência antes.")
        if adt.bed_status == "ocupado" and bed.status != "ocupado":
            raise HospitalError("Leito só fica ocupado por internação ou transferência (A01 ou A02).")
        if bed.status != adt.bed_status:
            keep = (bed.reserved_encounter, bed.reserved_request) if adt.bed_status == "livre" else (None, None)
            _set_bed(bed, adt.bed_status, at, None)
            if bed.status == "livre" and any(keep):
                bed.status = "reservado"
                bed.reserved_encounter, bed.reserved_request = keep
        return None, ""

    enc = db.scalar(select(Encounter).where(Encounter.hospital == hosp.code, Encounter.visit == adt.visit))
    creates = {"A01", "A02", "A04", "A05", "A14"}
    if enc is None:
        if adt.event not in creates:
            return None, ""
        enc = _new_encounter(db, hosp, adt, simulated)
    _demographics(db, enc, adt)
    note = ""
    ev = adt.event
    if ev == "A04":
        if enc.status in ("pronto_socorro", "cancelado"):
            enc.status = "pronto_socorro"
            enc.origin = "ps"
            enc.arrived_at = at
            unit = db.get(HospitalUnit, unit_key(hosp.code, adt.unit)) if adt.unit else None
            if unit is not None:
                enc.unit_id = unit.id
                bed = _bed_for(db, hosp, adt.unit, adt.bed)
                if bed is not None:
                    note = _occupy(db, hosp, enc, bed, at)
    elif ev == "A05":
        enc.status = "pre_internacao"
        enc.origin = "eletiva"
        enc.requested_at = aware(adt.admitted_at) or at
        unit = db.get(HospitalUnit, unit_key(hosp.code, adt.unit)) if adt.unit else None
        enc.needed_kind = unit.kind if unit is not None else enc.needed_kind
    elif ev == "A14":
        if enc.status == "internado":
            raise HospitalError("Atendimento já internado; use transferência (A02).")
        unit = db.get(HospitalUnit, unit_key(hosp.code, adt.unit)) if adt.unit else None
        current = db.get(HospitalUnit, enc.unit_id) if enc.unit_id else None
        was_waiting = enc.status == "aguardando_leito"
        enc.status = "aguardando_leito"
        if not was_waiting or enc.requested_at is None:
            enc.requested_at = at
        if unit is not None and unit.kind in INPATIENT_KINDS:
            enc.needed_kind = unit.kind
            if unit.specialty and not enc.specialty:
                enc.specialty = unit.specialty
        if current is not None and current.kind == "rpa":
            enc.origin = "rpa"
    elif ev == "A27":
        enc.status = "pronto_socorro" if enc.status == "aguardando_leito" else enc.status
        enc.requested_at, enc.needed_kind = None, ""
        _drop_reservations(db, enc)
    elif ev in ("A01", "A02"):
        if enc.status == "alta":
            raise HospitalError("Atendimento com alta registrada; cancele a alta (A13) antes.")
        bed = _require_bed(db, hosp, adt.unit, adt.bed)
        note = _occupy(db, hosp, enc, bed, at)
        _drop_reservations(db, enc, keep=bed.id)
        if enc.admitted_at is None and enc.status == "internado":
            enc.admitted_at = aware(adt.admitted_at) or at
    elif ev == "A03":
        _release(db, enc, at)
        enc.status = "alta"
        enc.discharged_at = aware(adt.discharged_at) or at
        enc.destination = adt.disposition or enc.destination
        enc.lounge = False
        _drop_reservations(db, enc)
        for task in db.scalars(select(DischargeTask).where(DischargeTask.encounter_id == enc.id,
                                                           DischargeTask.status == "aberta")):
            task.status, task.done_by, task.done_at = "cancelada", "alta registrada", at
    elif ev == "A11":
        if enc.status == "internado":
            _release(db, enc, at, "livre")
        enc.status = "aguardando_leito" if enc.requested_at else "cancelado"
        enc.unit_id = enc.bed_id = None
        enc.admitted_at = None
    elif ev == "A12":
        prior = _require_bed(db, hosp, adt.prior_unit, adt.prior_bed)
        if prior.status not in ("livre", "higienizacao", "reservado") and prior.encounter_id != enc.id:
            raise HospitalError(f"Leito anterior {prior.code} já não está disponível.")
        current = db.get(HospitalBed, enc.bed_id) if enc.bed_id else None
        if current is not None and current.encounter_id == enc.id:
            _set_bed(current, "livre", at)
        enc.bed_id = None
        note = _occupy(db, hosp, enc, prior, at)
    elif ev == "A13":
        if enc.status != "alta":
            raise HospitalError("Atendimento sem alta registrada.")
        target = _bed_for(db, hosp, adt.unit, adt.bed) or (db.get(HospitalBed, enc.bed_id) if enc.bed_id else None)
        if target is None:
            raise HospitalError("Informe o leito para cancelar a alta.")
        if target.status not in ("livre", "higienizacao") and target.encounter_id != enc.id:
            raise HospitalError(f"Leito {target.code} já foi ocupado. Registre uma nova internação.")
        enc.status, enc.discharged_at = "internado", None
        enc.bed_id = None
        note = _occupy(db, hosp, enc, target, at)
    elif ev == "A08":
        pass
    else:
        raise HospitalError(f"Evento {ev} não tratado.")
    enc.updated_at = at
    return enc, note


def _drop_reservations(db: Session, enc: Encounter, keep: str | None = None) -> None:
    db.flush()
    if enc.id is None:
        return
    for bed in db.scalars(select(HospitalBed).where(HospitalBed.reserved_encounter == enc.id)):
        if bed.id != keep and bed.status == "reservado":
            bed.status, bed.reserved_encounter, bed.status_since = "livre", None, now()


# --------------------------------------------------------------------------- compatibilidade e sugestões de leito
def _room_occupants(db: Session, bed: HospitalBed) -> list[Encounter]:
    db.flush()
    if not bed.room:
        return []
    ids = [b.encounter_id or b.reserved_encounter for b in db.scalars(select(HospitalBed).where(
        HospitalBed.unit_id == bed.unit_id, HospitalBed.room == bed.room, HospitalBed.id != bed.id))]
    ids = [i for i in ids if i]
    return list(db.scalars(select(Encounter).where(Encounter.id.in_(ids)))) if ids else []


def check_fit(db: Session, need: dict[str, Any], bed: HospitalBed, unit: HospitalUnit) -> tuple[list[str], list[str]]:
    """Regras de alocação. Devolve (motivos a favor, impedimentos)."""
    good, bad = [], []
    kind, age, sex = need.get("kind"), need.get("age"), need.get("sex", "U")
    if kind and unit.kind != kind:
        bad.append(f"unidade é {UNIT_KINDS[unit.kind].lower()}, o pedido é {UNIT_KINDS.get(kind, kind).lower()}")
    if age is not None and age < 18 and unit.kind not in ("pediatria", "uti", "semi") and kind != "maternidade":
        bad.append("paciente menor de 18 anos fora da pediatria")
    if age is not None and age >= 18 and unit.kind == "pediatria":
        bad.append("adulto na pediatria")
    if unit.kind == "maternidade" and sex == "M":
        bad.append("maternidade")
    if need.get("isolation") and not bed.isolation:
        bad.append("paciente precisa de isolamento e o leito não é de isolamento")
    if unit.kind not in CRITICAL_KINDS and sex in "MF":
        others = {o.sex for o in _room_occupants(db, bed) if o.sex in "MF"}
        if others and others != {sex}:
            bad.append(f"quarto {bed.room} ocupado por paciente de outro sexo")
        elif others:
            good.append(f"quarto {bed.room} com paciente do mesmo sexo")
    if need.get("specialty") and unit.specialty and need["specialty"].lower() in unit.specialty.lower():
        good.append(f"unidade da especialidade ({unit.specialty})")
    if not need.get("isolation") and bed.isolation:
        good.append("usa leito de isolamento sem necessidade")
    return good, bad


def suggestions(db: Session, hosp: Hospital, need: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    unit_map = {u.id: u for u in units(db, hosp.code)}
    occupancy: Counter = Counter()
    sizes: Counter = Counter()
    for bed in beds(db, hosp.code):
        sizes[bed.unit_id] += 1
        if bed.status in ("ocupado", "reservado"):
            occupancy[bed.unit_id] += 1
    out = []
    for bed in beds(db, hosp.code):
        unit = unit_map.get(bed.unit_id)
        if unit is None or bed.status not in ("livre", "higienizacao"):
            continue
        good, bad = check_fit(db, need, bed, unit)
        if bad:
            continue
        score = 10.0 if bed.status == "livre" else 4.0
        score += 3 * any("especialidade" in g for g in good)
        score += 1 * any("mesmo sexo" in g for g in good)
        score -= 2 * any("isolamento" in g for g in good)
        score += 2 * (1 - occupancy[bed.unit_id] / max(1, sizes[bed.unit_id]))
        reasons = [g for g in good if "sem necessidade" not in g]
        reasons.insert(0, "livre agora" if bed.status == "livre" else
                       f"em higienização há {hours_since(bed.status_since):.1f} h")
        out.append({"bed_id": bed.id, "bed": bed.code, "room": bed.room, "unit": unit.name, "unit_code": unit.code,
                    "status": bed.status, "isolation": bed.isolation, "score": round(score, 2), "reasons": reasons,
                    "warnings": [g for g in good if "sem necessidade" in g]})
    out.sort(key=lambda s: (-s["score"], s["unit"], s["bed"]))
    return out[:limit]


def need_of(enc: Encounter) -> dict[str, Any]:
    return {"kind": enc.needed_kind, "age": enc.age, "sex": enc.sex, "isolation": enc.isolation,
            "specialty": enc.specialty}


def need_of_request(req: BedRequest) -> dict[str, Any]:
    return {"kind": req.needed_kind, "age": req.age, "sex": req.sex, "isolation": req.isolation, "specialty": ""}


def _check_bed(db: Session, bed_id: str, need: dict[str, Any], force: bool, note: str) -> HospitalBed:
    bed = db.get(HospitalBed, bed_id)
    if bed is None:
        raise HTTPException(404, "Leito não encontrado.")
    if bed.status != "livre":
        raise HTTPException(409, f"Leito {bed.code} está {BED_STATUSES[bed.status].lower()}.")
    unit = db.get(HospitalUnit, bed.unit_id)
    _, bad = check_fit(db, need, bed, unit)
    if bad and not force:
        raise HTTPException(409, {"message": "Leito incompatível: " + "; ".join(bad) + ".", "impedimentos": bad})
    if bad and len(note.strip()) < 15:
        raise HTTPException(422, "Para alocar mesmo assim, descreva a justificativa (mínimo de 15 caracteres).")
    return bed


# --------------------------------------------------------------------------- decisões da operação
def reserve(db: Session, hosp: Hospital, username: str, enc: Encounter, bed_id: str, force: bool = False,
            note: str = "") -> HospitalAction:
    if enc.status not in ("aguardando_leito", "pronto_socorro", "internado", "pre_internacao"):
        raise HTTPException(409, "Só pacientes em atendimento podem receber leito.")
    bed = _check_bed(db, bed_id, need_of(enc) | {"kind": enc.needed_kind or None}, force, note)
    _drop_reservations(db, enc)
    if hosp.mode == "manual":
        unit = db.get(HospitalUnit, bed.unit_id)
        adt = hl7.Adt(event="A02" if enc.status == "internado" else "A01", hospital=hosp.code, visit=enc.visit,
                      unit=unit.code, room=bed.room, bed=bed.code, source="manual")
        applied = apply_adt(db, adt)
        if applied.event.status == "erro":
            raise HTTPException(409, applied.event.detail)
        return record(db, hosp, username, "internar" if adt.event == "A01" else "transferir", encounter=enc.id,
                      bed=bed.id, justificativa=note.strip() if force else "")
    bed.status, bed.status_since, bed.reserved_encounter = "reservado", now(), enc.id
    return record(db, hosp, username, "reservar_leito", target="prontuario", encounter=enc.id, bed=bed.id,
                  justificativa=note.strip() if force else "",
                  instrucao=f"Registrar {'transferência' if enc.status == 'internado' else 'internação'} do "
                            f"atendimento {enc.visit} no leito {bed.code}.")


def cancel_reservation(db: Session, hosp: Hospital, username: str, enc: Encounter) -> None:
    db.flush()
    found = [b for b in db.scalars(select(HospitalBed).where(HospitalBed.reserved_encounter == enc.id))]
    if not found:
        raise HTTPException(409, "Este paciente não tem leito reservado.")
    _drop_reservations(db, enc)
    for item in db.scalars(select(HospitalAction).where(HospitalAction.encounter_id == enc.id,
                                                        HospitalAction.status == "pendente",
                                                        HospitalAction.kind == "reservar_leito")):
        item.status, item.note = "dispensado", f"Reserva cancelada por {username}."
    record(db, hosp, username, "cancelar_reserva", encounter=enc.id, bed=found[0].id)


def bed_operation(db: Session, hosp: Hospital, username: str, bed: HospitalBed, op: str, note: str) -> None:
    rules = {"liberar": ({"higienizacao"}, "livre"), "higienizar": ({"livre"}, "higienizacao"),
             "bloquear": ({"livre", "higienizacao"}, "bloqueado"), "desbloquear": ({"bloqueado"}, "livre")}
    if op not in rules:
        raise HTTPException(422, "Operação desconhecida.")
    allowed, target = rules[op]
    if bed.status not in allowed:
        raise HTTPException(409, f"Leito {bed.code} está {BED_STATUSES[bed.status].lower()}; não é possível {op}.")
    if op == "bloquear" and len(note.strip()) < 5:
        raise HTTPException(422, "Informe o motivo do bloqueio.")
    _set_bed(bed, target, now())
    bed.note = note.strip()[:200] if op == "bloquear" else ""
    record(db, hosp, username, f"leito_{op}", bed=bed.id, motivo=note.strip()[:200])


def update_plan(db: Session, hosp: Hospital, username: str, enc: Encounter, changes: dict[str, Any]) -> None:
    """Plano de alta e dados da operação. Ficam no Mirante; a equipe também registra no prontuário."""
    done = {}
    if "previsao_alta" in changes:
        enc.expected_discharge = changes["previsao_alta"]
        done["previsao_alta"] = iso(enc.expected_discharge)
    if "apto_alta" in changes:
        ready = bool(changes["apto_alta"])
        if ready and enc.ready_since is None:
            enc.ready_since = now()
        if not ready:
            enc.ready_since = None
            enc.lounge = False
        done["apto_alta"] = ready
    if "destino" in changes:
        if changes["destino"] and changes["destino"] not in DESTINATIONS:
            raise HTTPException(422, "Destino desconhecido.")
        enc.destination = changes["destino"] or ""
        done["destino"] = enc.destination
    if "nivel_cuidado" in changes:
        if changes["nivel_cuidado"] not in CARE_LEVELS:
            raise HTTPException(422, "Nível de cuidado desconhecido.")
        enc.care_level = changes["nivel_cuidado"]
        done["nivel_cuidado"] = enc.care_level
    if "isolamento" in changes:
        enc.isolation = bool(changes["isolamento"])
        done["isolamento"] = enc.isolation
    if "tipo_leito" in changes:
        if changes["tipo_leito"] not in INPATIENT_KINDS:
            raise HTTPException(422, "Tipo de leito desconhecido.")
        enc.needed_kind = changes["tipo_leito"]
        done["tipo_leito"] = enc.needed_kind
    if "sala_de_alta" in changes:
        lounge = bool(changes["sala_de_alta"])
        if lounge and enc.ready_since is None:
            raise HTTPException(409, "Marque o paciente como apto para alta antes de levá-lo à sala de alta.")
        enc.lounge = lounge
        done["sala_de_alta"] = lounge
    if not done:
        raise HTTPException(422, "Nada a alterar.")
    record(db, hosp, username, "plano_alta", encounter=enc.id, **done)


def add_task(db: Session, hosp: Hospital, username: str, enc: Encounter, kind: str, team: str, description: str,
             owner: str, due: datetime | None) -> DischargeTask:
    if enc.status not in ("internado", "aguardando_leito"):
        raise HTTPException(409, "Pendências de alta só para pacientes internados.")
    if kind not in TASK_KINDS or team not in TEAMS:
        raise HTTPException(422, "Tipo de pendência ou equipe desconhecida.")
    task = DischargeTask(encounter_id=enc.id, kind=kind, team=team, description=description.strip()[:300],
                         owner=owner.strip()[:120], due=due, created_by=username)
    db.add(task)
    record(db, hosp, username, "pendencia_criada", encounter=enc.id, tipo=kind, equipe=team)
    return task


def close_task(db: Session, hosp: Hospital, username: str, task: DischargeTask, status: str) -> None:
    if status not in ("concluida", "cancelada", "aberta"):
        raise HTTPException(422, "Situação desconhecida.")
    task.status = status
    task.done_by, task.done_at = (None, None) if status == "aberta" else (username, now())
    record(db, hosp, username, f"pendencia_{status}", encounter=task.encounter_id, pendencia=task.id)


# --------------------------------------------------------------------------- regulação
def decide_request(db: Session, hosp: Hospital, username: str, req: BedRequest, accept: bool, bed_id: str | None,
                   reason: str, force: bool = False) -> None:
    if req.status != "pendente":
        raise HTTPException(409, "Este pedido já foi decidido.")
    if accept:
        if not bed_id:
            raise HTTPException(422, "Escolha o leito para aceitar o pedido.")
        bed = _check_bed(db, bed_id, need_of_request(req), force, reason)
        bed.status, bed.status_since, bed.reserved_request = "reservado", now(), req.id
        req.status, req.bed_id = "aceito", bed.id
    else:
        if len(reason.strip()) < 10:
            raise HTTPException(422, "Explique a recusa para a central (mínimo de 10 caracteres).")
        req.status = "recusado"
    req.decided_by, req.decided_at, req.reason = username, now(), reason.strip()[:300]
    record(db, hosp, username, "regulacao_aceita" if accept else "regulacao_recusada", request=req.id,
           bed=req.bed_id, target="central_regulacao", protocolo=req.protocol, motivo=req.reason)


def arrive_request(db: Session, hosp: Hospital, username: str, req: BedRequest, visit: str) -> Encounter:
    """Chegada do paciente regulado. No modo integrado, a internação chega pelo prontuário (A01 no leito reservado)."""
    if req.status != "aceito":
        raise HTTPException(409, "Só pedidos aceitos recebem o paciente.")
    if hosp.mode == "integrado":
        raise HTTPException(409, "Este hospital recebe o censo do prontuário. Registre a internação no prontuário; "
                                 "o Mirante liga o pedido quando o leito reservado for ocupado.")
    bed = db.get(HospitalBed, req.bed_id)
    unit = db.get(HospitalUnit, bed.unit_id)
    adt = hl7.Adt(event="A01", hospital=hosp.code, visit=visit, patient_id=f"REG-{req.protocol or req.id}",
                  id_type="REG", sex=req.sex, unit=unit.code, room=bed.room, bed=bed.code, source="manual")
    applied = apply_adt(db, adt)
    if applied.event.status != "aplicado" or applied.encounter is None:
        raise HTTPException(409, applied.event.detail or "Não foi possível registrar a chegada.")
    enc = applied.encounter
    enc.initials, enc.age, enc.isolation, enc.origin = req.initials, req.age, req.isolation, "regulacao"
    req.status, req.encounter_id = "internado", enc.id
    record(db, hosp, username, "regulacao_chegada", request=req.id, encounter=enc.id, bed=bed.id)
    return enc


# --------------------------------------------------------------------------- movimentações no modo manual
def manual_event(db: Session, hosp: Hospital, username: str, event: str, *, visit: str, unit: str = "", bed: str = "",
                 name: str = "", sex: str = "U", age: int | None = None, destination: str = "",
                 needed_kind: str = "", isolation: bool = False) -> Encounter:
    if hosp.mode != "manual":
        raise HTTPException(409, "Este hospital recebe o censo do prontuário. Registre a movimentação lá; o Mirante "
                                 "acompanha pela integração.")
    room = ""
    if unit and bed:
        found = db.get(HospitalBed, bed_key(hosp.code, unit, bed))
        room = found.room if found is not None else ""
    birth = date(today().year - age, 1, 1) if age is not None else None
    adt = hl7.Adt(event=event, hospital=hosp.code, visit=visit, patient_id=visit, id_type="ATD", name=name, sex=sex,
                  birth=birth, unit=unit, room=room, bed=bed, disposition=destination, source="manual")
    applied = apply_adt(db, adt)
    if applied.event.status != "aplicado" or applied.encounter is None:
        raise HTTPException(409, applied.event.detail or "Movimentação não aplicada.")
    enc = applied.encounter
    if age is not None:
        enc.age = age
    if event == "A14" and needed_kind:
        enc.needed_kind = needed_kind
    if isolation:
        enc.isolation = True
    record(db, hosp, username, f"manual_{event}", encounter=enc.id, bed=enc.bed_id)
    return enc


# --------------------------------------------------------------------------- retenção
def apply_retention(db: Session, hospital: str, days: int) -> int:
    """Apaga nome e iniciais de atendimentos encerrados há mais de `days` dias. O prontuário guarda o registro."""
    db.flush()
    limit = now() - timedelta(days=days)
    count = 0
    for enc in db.scalars(select(Encounter).where(Encounter.hospital == hospital,
                                                  Encounter.status.in_(("alta", "cancelado")),
                                                  Encounter.name_sealed != "")):
        if (aware(enc.discharged_at) or aware(enc.updated_at) or now()) < limit:
            enc.name_sealed, enc.initials = "", ""
            count += 1
    return count
