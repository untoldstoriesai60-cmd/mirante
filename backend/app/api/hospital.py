"""API do produto Saúde: operação hospitalar (leitos, regulação, altas, centro cirúrgico, escala, integração) e rede.

Acesso em duas camadas, como na LGPD e no modelo dos hospitais que usam a mesma arquitetura:
- habilitação DADOS_SAUDE para entrar no produto (quem presta o cuidado ou faz a gestão do serviço);
- checkpoint com finalidade e base legal (art. 11, II, f) para ver dados de pacientes, com registro de acesso.
Os números agregados (quadro central, previsão, superlotação) só exigem a habilitação.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..auth import User, current_user, require
from ..db import get_db
from ..hospital_models import (
    BedRequest,
    DischargeTask,
    Encounter,
    Hospital,
    HospitalAction,
    HospitalBed,
    HospitalEvent,
    HospitalUnit,
    StaffShift,
    SurgeryCase,
    SurgerySession,
)
from ..platform_models import PersonalDataAccess
from ..services import hl7, security
from ..services import hospital as H
from ..services import hospital_demo as demo
from ..services import hospital_plan as P

router = APIRouter(prefix="/api/hospital", tags=["saúde: operação hospitalar"])
network_router = APIRouter(prefix="/api/saude-rede", tags=["saúde: rede"])

MARKING = "DADOS_SAUDE"
ACCESS_WINDOW = timedelta(minutes=15)
STATUS_LABELS = {"pronto_socorro": "Em atendimento (PS ou RPA)", "aguardando_leito": "Aguardando leito",
                 "internado": "Internado", "alta": "Alta", "cancelado": "Cancelado",
                 "pre_internacao": "Pré-internação"}


# --------------------------------------------------------------------------- acesso
def _cleared(db: Session, user: User) -> None:
    cat = security.catalog(db)
    if MARKING not in cat:
        security.seed_markings(db)
        security.invalidate()
        cat = security.catalog(db)
    if not security.clearance(db, user).can_see([MARKING], cat):
        raise HTTPException(403, "O produto Saúde exige a habilitação DADOS_SAUDE. Peça ao administrador.")


def viewer(db: Session = Depends(get_db), user: User = Depends(current_user)) -> User:
    _cleared(db, user)
    return user


def operator(db: Session = Depends(get_db), user: User = Depends(require("analyst"))) -> User:
    _cleared(db, user)
    return user


def _patient_access(db: Session, user: User, entity: str, action: str = "ler", detail: str = "",
                    always: bool = False) -> None:
    """Exige checkpoint aberto e registra o acesso. Leituras repetidas da mesma tela entram uma vez a cada 15 min."""
    cat = security.catalog(db)
    cp = security.active_checkpoints(db, user.username).get(MARKING)
    if cp is None:
        raise security.checkpoint_required([MARKING], cat)
    if not always:
        recent = db.scalar(select(PersonalDataAccess.id).where(
            PersonalDataAccess.username == user.username, PersonalDataAccess.entity_id == entity,
            PersonalDataAccess.checkpoint_id == cp.id, PersonalDataAccess.action == action,
            PersonalDataAccess.at >= H.now() - ACCESS_WINDOW).limit(1))
        if recent is not None:
            return
    db.add(PersonalDataAccess(username=user.username, entity_id=entity, checkpoint_id=cp.id, action=action,
                              detail=detail[:500]))
    db.commit()


def _hosp(db: Session, code: str | None) -> Hospital:
    return H.get_hospital(db, code)


def _commit(db: Session) -> None:
    try:
        db.commit()
    except (StaleDataError, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(409, "Outra pessoa alterou este registro. Atualize a tela e tente de novo.") from exc


def _enc(db: Session, hosp: Hospital, enc_id: int, version: int | None = None) -> Encounter:
    enc = db.get(Encounter, enc_id)
    if enc is None or enc.hospital != hosp.code:
        raise HTTPException(404, "Atendimento não encontrado.")
    if version is not None and enc.version != version:
        raise HTTPException(409, "Outra pessoa alterou este paciente. Atualize a tela e tente de novo.")
    return enc


# --------------------------------------------------------------------------- serialização
def _tasks_by_encounter(db: Session, ids: list[int]) -> dict[int, list[DischargeTask]]:
    out: dict[int, list[DischargeTask]] = {}
    if not ids:
        return out
    for t in db.scalars(select(DischargeTask).where(DischargeTask.encounter_id.in_(ids))
                        .order_by(DischargeTask.id)):
        out.setdefault(t.encounter_id, []).append(t)
    return out


def _task_dict(t: DischargeTask) -> dict[str, Any]:
    overdue = t.status == "aberta" and t.due is not None and H.aware(t.due) < H.now()
    return {"id": t.id, "encounter_id": t.encounter_id, "kind": t.kind, "kind_label": H.TASK_KINDS.get(t.kind, t.kind),
            "team": t.team, "team_label": H.TEAMS.get(t.team, t.team), "description": t.description,
            "owner": t.owner, "due": H.iso(t.due), "status": t.status, "overdue": overdue,
            "lounge_ok": t.kind in H.LOUNGE_TASKS, "created_by": t.created_by, "created_at": H.iso(t.created_at),
            "done_by": t.done_by, "done_at": H.iso(t.done_at)}


def _enc_dict(enc: Encounter, units: dict[str, HospitalUnit], beds: dict[str, HospitalBed],
              tasks: list[DischargeTask] | None = None) -> dict[str, Any]:
    unit = units.get(enc.unit_id or "")
    bed = beds.get(enc.bed_id or "")
    reserved = next((b for b in beds.values() if b.reserved_encounter == enc.id and b.status == "reservado"), None)
    los = H.hours_since(enc.admitted_at)
    open_tasks = [t for t in (tasks or []) if t.status == "aberta"]
    return {
        "id": enc.id, "visit": enc.visit, "initials": enc.initials or "—", "sex": enc.sex, "age": enc.age,
        "status": enc.status, "status_label": STATUS_LABELS.get(enc.status, enc.status), "origin": enc.origin,
        "unit_id": enc.unit_id, "unit": unit.name if unit else None, "unit_kind": unit.kind if unit else None,
        "bed_id": enc.bed_id, "bed": bed.code if bed else None, "needed_kind": enc.needed_kind,
        "needed_label": H.UNIT_KINDS.get(enc.needed_kind, "") if enc.needed_kind else "",
        "specialty": enc.specialty, "care_level": enc.care_level,
        "care_label": H.CARE_LEVELS[enc.care_level][0] if enc.care_level in H.CARE_LEVELS else "",
        "isolation": enc.isolation, "arrived_at": H.iso(enc.arrived_at), "requested_at": H.iso(enc.requested_at),
        "wait_hours": round(H.hours_since(enc.requested_at), 1) if enc.requested_at and enc.status in
        ("aguardando_leito", "pre_internacao") else None,
        "admitted_at": H.iso(enc.admitted_at), "los_days": round(los / 24, 1) if los is not None else None,
        "expected_discharge": H.iso(enc.expected_discharge),
        "overdue_discharge": bool(enc.expected_discharge and enc.expected_discharge < H.today()
                                  and enc.status == "internado"),
        "ready": enc.ready_since is not None, "ready_hours": round(H.hours_since(enc.ready_since), 1)
        if enc.ready_since else None, "destination": enc.destination,
        "destination_label": H.DESTINATIONS.get(enc.destination, ""), "lounge": enc.lounge,
        "reserved_bed_id": reserved.id if reserved else None, "reserved_bed": reserved.code if reserved else None,
        "open_tasks": len(open_tasks), "tasks": [_task_dict(t) for t in tasks or []],
        "lounge_ready": enc.ready_since is not None and all(t.kind in H.LOUNGE_TASKS for t in open_tasks),
        "source": enc.source, "simulated": enc.simulated, "version": enc.version,
    }


def _maps(db: Session, hosp: Hospital) -> tuple[dict[str, HospitalUnit], dict[str, HospitalBed]]:
    return {u.id: u for u in H.units(db, hosp.code)}, {b.id: b for b in H.beds(db, hosp.code)}


def _request_dict(r: BedRequest, beds: dict[str, HospitalBed]) -> dict[str, Any]:
    bed = beds.get(r.bed_id or "")
    return {"id": r.id, "origin": r.origin, "protocol": r.protocol, "initials": r.initials, "age": r.age,
            "sex": r.sex, "needed_kind": r.needed_kind, "needed_label": H.UNIT_KINDS.get(r.needed_kind, ""),
            "isolation": r.isolation, "priority": r.priority, "summary": r.summary,
            "requested_at": H.iso(r.requested_at), "wait_hours": round(H.hours_since(r.requested_at) or 0, 1),
            "status": r.status, "bed_id": r.bed_id, "bed": bed.code if bed else None, "decided_by": r.decided_by,
            "decided_at": H.iso(r.decided_at), "reason": r.reason, "simulated": r.simulated, "version": r.version}


def _action_dict(a: HospitalAction) -> dict[str, Any]:
    return {"id": a.id, "at": H.iso(a.at), "username": a.username, "kind": a.kind, "encounter_id": a.encounter_id,
            "bed_id": a.bed_id, "bed": (a.bed_id or "").split(":")[-1] or None, "request_id": a.request_id,
            "case_id": a.case_id, "shift_id": a.shift_id, "detail": a.detail or {}, "target": a.target,
            "target_label": H.TARGETS.get(a.target, ""), "status": a.status, "confirmed_at": H.iso(a.confirmed_at),
            "event_id": a.event_id, "note": a.note}


# --------------------------------------------------------------------------- hospitais e demonstração
@router.get("/hospitais")
def list_hospitals(db: Session = Depends(get_db), _: User = Depends(viewer)):
    rows = db.scalars(select(Hospital).order_by(Hospital.simulated, Hospital.name))
    return {"hospitals": [P.hospital_dict(h) for h in rows], "key": H.key_source(),
            "unit_kinds": H.UNIT_KINDS, "care_levels": {k: {"label": v[0], "hours": v[1], "nurse_share": v[2]}
                                                        for k, v in H.CARE_LEVELS.items()},
            "destinations": H.DESTINATIONS, "task_kinds": H.TASK_KINDS, "teams": H.TEAMS,
            "lounge_tasks": sorted(H.LOUNGE_TASKS), "targets": H.TARGETS}


@router.post("/demo", status_code=201)
def create_demo(db: Session = Depends(get_db), user: User = Depends(operator)):
    return demo.create_demo(db, user.username)


class AdvanceIn(BaseModel):
    minutos: int = Field(60, ge=15, le=480)


@router.post("/demo/avancar")
def advance_demo(body: AdvanceIn, db: Session = Depends(get_db), _: User = Depends(operator)):
    if db.get(Hospital, demo.CODE) is None:
        raise HTTPException(404, "Crie o hospital de demonstração antes.")
    return demo.advance(db, body.minutos)


# --------------------------------------------------------------------------- estrutura
class HospitalIn(BaseModel):
    codigo: str = Field(min_length=1, max_length=32)
    nome: str = Field(min_length=3, max_length=200)
    municipio: str = Field("", max_length=7)
    modo: Literal["integrado", "manual"] = "integrado"
    parametros: dict[str, Any] = Field(default_factory=dict)


class UnitIn(BaseModel):
    codigo: str = Field(min_length=1, max_length=40)
    nome: str = Field(min_length=2, max_length=160)
    tipo: str
    nivel_cuidado: str | None = None
    especialidade: str = Field("", max_length=40)
    ativa: bool = True


class BedIn(BaseModel):
    unidade: str
    codigo: str = Field(min_length=1, max_length=40)
    quarto: str = Field("", max_length=40)
    isolamento: bool = False
    sus: bool = True


class StructureIn(BaseModel):
    hospital: HospitalIn
    unidades: list[UnitIn] = Field(default_factory=list)
    leitos: list[BedIn] = Field(default_factory=list)


@router.get("/estrutura")
def structure(hospital: str | None = None, db: Session = Depends(get_db), _: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    return {"hospital": P.hospital_dict(hosp),
            "units": [{"id": u.id, "code": u.code, "name": u.name, "kind": u.kind, "care_level": u.care_level,
                       "specialty": u.specialty, "active": u.active} for u in H.units(db, hosp.code)],
            "beds": [{"id": b.id, "unit_id": b.unit_id, "code": b.code, "room": b.room, "isolation": b.isolation,
                      "sus": b.sus} for b in H.beds(db, hosp.code)]}


@router.put("/estrutura")
def save_structure(body: StructureIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    _cleared(db, user)
    hosp = H.save_structure(db, body.hospital.model_dump(), [u.model_dump() for u in body.unidades],
                            [b.model_dump() for b in body.leitos])
    H.record(db, hosp, user.username, "estrutura_salva", unidades=len(body.unidades), leitos=len(body.leitos))
    _commit(db)
    return {"hospital": hosp.code, "units": len(H.units(db, hosp.code)), "beds": len(H.beds(db, hosp.code))}


# --------------------------------------------------------------------------- agregados
@router.get("/central")
def central(hospital: str | None = None, db: Session = Depends(get_db), _: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    data = P.central(db, hosp)
    db.commit()  # marca divergências vencidas
    return data


@router.get("/previsao")
def forecast(hospital: str | None = None, horas: int = Query(24, ge=4, le=72), db: Session = Depends(get_db),
             _: User = Depends(viewer)):
    return P.forecast(db, _hosp(db, hospital), horas)


@router.get("/nedocs")
def nedocs(hospital: str | None = None, db: Session = Depends(get_db), _: User = Depends(viewer)):
    return P.nedocs(db, _hosp(db, hospital))


# --------------------------------------------------------------------------- leitos
@router.get("/leitos")
def bed_board(hospital: str | None = None, db: Session = Depends(get_db), user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:leitos")
    units, beds = _maps(db, hosp)
    encs = {e.id: e for e in H.active_encounters(db, hosp.code)}
    tasks = _tasks_by_encounter(db, list(encs))
    out = []
    for unit in units.values():
        rows = []
        for bed in (b for b in beds.values() if b.unit_id == unit.id):
            occ = encs.get(bed.encounter_id or 0)
            res = encs.get(bed.reserved_encounter or 0)
            req = db.get(BedRequest, bed.reserved_request) if bed.reserved_request else None
            rows.append({
                "id": bed.id, "code": bed.code, "room": bed.room, "status": bed.status,
                "status_label": H.BED_STATUSES[bed.status], "since_hours": round(H.hours_since(bed.status_since) or 0,
                                                                              1),
                "isolation": bed.isolation, "sus": bed.sus, "note": bed.note, "version": bed.version,
                "patient": _enc_dict(occ, units, beds, tasks.get(occ.id)) if occ else None,
                "reserved_for": ({"kind": "atendimento", "id": res.id, "initials": res.initials, "age": res.age,
                                  "sex": res.sex} if res else
                                 {"kind": "regulacao", "id": req.id, "initials": req.initials, "age": req.age,
                                  "sex": req.sex, "protocol": req.protocol} if req else None),
            })
        others = [_enc_dict(e, units, beds) for e in encs.values() if e.unit_id == unit.id and not e.bed_id
                  and e.status in ("pronto_socorro", "aguardando_leito")]
        out.append({"unit_id": unit.id, "code": unit.code, "name": unit.name, "kind": unit.kind,
                    "kind_label": H.UNIT_KINDS[unit.kind], "specialty": unit.specialty, "beds": rows,
                    "without_bed": others})
    return {"hospital": P.hospital_dict(hosp), "units": out}


class BedOpIn(BaseModel):
    operacao: Literal["liberar", "higienizar", "bloquear", "desbloquear"]
    motivo: str = Field("", max_length=200)
    version: int | None = None


@router.post("/leitos/{bed_id}/operacao")
def bed_operation(bed_id: str, body: BedOpIn, hospital: str | None = None, db: Session = Depends(get_db),
                  user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    bed = db.get(HospitalBed, bed_id)
    if bed is None or bed.hospital != hosp.code:
        raise HTTPException(404, "Leito não encontrado.")
    if body.version is not None and bed.version != body.version:
        raise HTTPException(409, "O leito mudou desde que a tela foi carregada. Atualize e tente de novo.")
    H.bed_operation(db, hosp, user.username, bed, body.operacao, body.motivo)
    _commit(db)
    return {"id": bed.id, "status": bed.status}


# --------------------------------------------------------------------------- alocação e regulação
@router.get("/aguardando")
def waiting(hospital: str | None = None, db: Session = Depends(get_db), user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:aguardando")
    units, beds = _maps(db, hosp)
    encs = [e for e in H.active_encounters(db, hosp.code) if e.status in ("aguardando_leito", "pre_internacao")]
    encs.sort(key=lambda e: (e.status != "aguardando_leito", H.aware(e.requested_at) or H.now()))
    reqs = list(db.scalars(select(BedRequest).where(BedRequest.hospital == hosp.code).order_by(
        BedRequest.priority, BedRequest.requested_at)))
    recent = H.now() - timedelta(hours=24)
    return {"hospital": P.hospital_dict(hosp),
            "patients": [_enc_dict(e, units, beds) for e in encs],
            "requests": [_request_dict(r, beds) for r in reqs if r.status in ("pendente", "aceito")
                         or H.aware(r.decided_at or r.requested_at) >= recent]}


@router.get("/sugestoes")
def suggestions(internacao: int | None = None, pedido: int | None = None, hospital: str | None = None,
                db: Session = Depends(get_db), user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    if internacao is not None:
        enc = _enc(db, hosp, internacao)
        need = H.need_of(enc)
    elif pedido is not None:
        req = db.get(BedRequest, pedido)
        if req is None or req.hospital != hosp.code:
            raise HTTPException(404, "Pedido não encontrado.")
        need = H.need_of_request(req)
    else:
        raise HTTPException(422, "Informe a internação ou o pedido.")
    return {"need": need, "suggestions": H.suggestions(db, hosp, need),
            "rules": ["tipo de unidade pedido", "criança fora da pediatria só em UTI ou semi-intensiva",
                      "adulto não vai para a pediatria", "isolamento só em leito de isolamento",
                      "quarto compartilhado com pacientes do mesmo sexo (fora de UTI e semi)",
                      "preferência: leito livre, unidade da especialidade, unidade menos ocupada"]}


class ReserveIn(BaseModel):
    internacao: int
    leito: str
    forcar: bool = False
    justificativa: str = Field("", max_length=300)


@router.post("/reservar")
def reserve(body: ReserveIn, hospital: str | None = None, db: Session = Depends(get_db),
            user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    enc = _enc(db, hosp, body.internacao)
    action = H.reserve(db, hosp, user.username, enc, body.leito, body.forcar, body.justificativa)
    _commit(db)
    return _action_dict(action)


class EncRef(BaseModel):
    internacao: int


@router.post("/cancelar-reserva")
def cancel_reservation(body: EncRef, hospital: str | None = None, db: Session = Depends(get_db),
                       user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    H.cancel_reservation(db, hosp, user.username, _enc(db, hosp, body.internacao))
    _commit(db)
    return {"ok": True}


class RequestIn(BaseModel):
    origem: str = Field(min_length=3, max_length=160)
    protocolo: str = Field("", max_length=60)
    iniciais: str = Field("", max_length=12)
    idade: int | None = Field(None, ge=0, le=130)
    sexo: Literal["M", "F", "U"] = "U"
    tipo_leito: str
    isolamento: bool = False
    prioridade: int = Field(3, ge=1, le=4)
    resumo: str = Field("", max_length=500)


@router.post("/solicitacoes", status_code=201)
def create_request(body: RequestIn, hospital: str | None = None, db: Session = Depends(get_db),
                   user: User = Depends(require("analyst"))):
    """Pedido de vaga vindo da central de regulação (integração) ou registrado pelo NIR."""
    hosp = _hosp(db, hospital)
    if body.tipo_leito not in H.INPATIENT_KINDS:
        raise HTTPException(422, "Tipo de leito desconhecido.")
    req = BedRequest(hospital=hosp.code, origin=body.origem, protocol=body.protocolo, initials=body.iniciais,
                     age=body.idade, sex=body.sexo, needed_kind=body.tipo_leito, isolation=body.isolamento,
                     priority=body.prioridade, summary=body.resumo)
    db.add(req)
    db.flush()
    H.record(db, hosp, user.username, "regulacao_recebida", request=req.id, protocolo=body.protocolo)
    _commit(db)
    return {"id": req.id}


class DecideIn(BaseModel):
    aceitar: bool
    leito: str | None = None
    motivo: str = Field("", max_length=300)
    forcar: bool = False
    version: int | None = None


@router.post("/solicitacoes/{req_id}/decidir")
def decide_request(req_id: int, body: DecideIn, hospital: str | None = None, db: Session = Depends(get_db),
                   user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    req = db.get(BedRequest, req_id)
    if req is None or req.hospital != hosp.code:
        raise HTTPException(404, "Pedido não encontrado.")
    if body.version is not None and req.version != body.version:
        raise HTTPException(409, "O pedido mudou desde que a tela foi carregada.")
    H.decide_request(db, hosp, user.username, req, body.aceitar, body.leito, body.motivo, body.forcar)
    _commit(db)
    return {"id": req.id, "status": req.status, "bed_id": req.bed_id}


class ArriveIn(BaseModel):
    atendimento: str = Field(min_length=1, max_length=40)


@router.post("/solicitacoes/{req_id}/chegada")
def arrive(req_id: int, body: ArriveIn, hospital: str | None = None, db: Session = Depends(get_db),
           user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    req = db.get(BedRequest, req_id)
    if req is None or req.hospital != hosp.code:
        raise HTTPException(404, "Pedido não encontrado.")
    enc = H.arrive_request(db, hosp, user.username, req, body.atendimento)
    _commit(db)
    return {"encounter_id": enc.id}


class MoveIn(BaseModel):
    evento: Literal["A01", "A02", "A03", "A04", "A11", "A13", "A14", "A27"]
    atendimento: str = Field(min_length=1, max_length=40)
    unidade: str = ""
    leito: str = ""
    nome: str = Field("", max_length=200)
    sexo: Literal["M", "F", "U"] = "U"
    idade: int | None = Field(None, ge=0, le=130)
    destino: str = ""
    tipo_leito: str = ""
    isolamento: bool = False


@router.post("/movimentacoes", status_code=201)
def manual_move(body: MoveIn, hospital: str | None = None, db: Session = Depends(get_db),
                user: User = Depends(operator)):
    """Hospital sem integração: o NIR registra a movimentação aqui, com os mesmos eventos ADT do HL7."""
    hosp = _hosp(db, hospital)
    if body.nome:
        _patient_access(db, user, f"hospital:{hosp.code}:movimentacao", "registrar", always=True,
                        detail=f"{body.evento} {body.atendimento}")
    enc = H.manual_event(db, hosp, user.username, body.evento, visit=body.atendimento, unit=body.unidade,
                         bed=body.leito, name=body.nome, sex=body.sexo, age=body.idade, destination=body.destino,
                         needed_kind=body.tipo_leito, isolation=body.isolamento)
    _commit(db)
    return {"encounter_id": enc.id, "status": enc.status}


# --------------------------------------------------------------------------- paciente e altas
@router.get("/internacoes/{enc_id}")
def encounter_detail(enc_id: int, hospital: str | None = None, db: Session = Depends(get_db),
                     user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    enc = _enc(db, hosp, enc_id)
    _patient_access(db, user, f"hospital:{hosp.code}:internacao:{enc.id}")
    units, beds = _maps(db, hosp)
    tasks = _tasks_by_encounter(db, [enc.id]).get(enc.id, [])
    events = db.scalars(select(HospitalEvent).where(HospitalEvent.encounter_id == enc.id)
                        .order_by(HospitalEvent.at.desc()).limit(50))
    actions = db.scalars(select(HospitalAction).where(HospitalAction.encounter_id == enc.id)
                         .order_by(HospitalAction.at.desc()).limit(50))
    return {**_enc_dict(enc, units, beds, tasks),
            "events": [{"id": e.id, "at": H.iso(e.at), "kind": e.kind, "status": e.status, "detail": e.detail,
                        "bed": (e.bed_id or "").split(":")[-1] or None, "source": e.source} for e in events],
            "actions": [_action_dict(a) for a in actions]}


class IdentifyIn(BaseModel):
    motivo: str = Field(min_length=10, max_length=300)


@router.post("/internacoes/{enc_id}/identificacao")
def identify(enc_id: int, body: IdentifyIn, hospital: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(viewer)):
    """Nome completo do paciente. Cada consulta fica no registro de acessos, com o motivo."""
    hosp = _hosp(db, hospital)
    enc = _enc(db, hosp, enc_id)
    _patient_access(db, user, f"hospital:{hosp.code}:internacao:{enc.id}", "identificar", body.motivo, always=True)
    return {"id": enc.id, "name": H.unseal(db, enc.name_sealed) or None, "visit": enc.visit}


class PlanIn(BaseModel):
    previsao_alta: date | None = None
    apto_alta: bool | None = None
    destino: str | None = None
    nivel_cuidado: str | None = None
    isolamento: bool | None = None
    tipo_leito: str | None = None
    sala_de_alta: bool | None = None
    version: int | None = None


@router.patch("/internacoes/{enc_id}")
def update_plan(enc_id: int, body: PlanIn, hospital: str | None = None, db: Session = Depends(get_db),
                user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    enc = _enc(db, hosp, enc_id, body.version)
    changes = body.model_dump(exclude_unset=True, exclude={"version"})
    H.update_plan(db, hosp, user.username, enc, changes)
    _commit(db)
    return {"id": enc.id, "version": enc.version}


@router.get("/altas")
def discharges(hospital: str | None = None, db: Session = Depends(get_db), user: User = Depends(viewer)):
    """Quadro de altas: aptos, previstos até amanhã e atrasados, com pendências por equipe."""
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:altas")
    units, beds = _maps(db, hosp)
    inpatients = [e for e in H.active_encounters(db, hosp.code) if e.status == "internado"]
    tasks = _tasks_by_encounter(db, [e.id for e in inpatients])
    tomorrow = H.today() + timedelta(days=1)
    rows = [_enc_dict(e, units, beds, tasks.get(e.id)) for e in inpatients
            if e.ready_since is not None or (e.expected_discharge and e.expected_discharge <= tomorrow)
            or any(t.status == "aberta" for t in tasks.get(e.id, []))]
    rows.sort(key=lambda r: (not r["ready"], not r["lounge"], r["expected_discharge"] or "9999"))
    by_team: dict[str, dict[str, int]] = {}
    for r in rows:
        for t in r["tasks"]:
            if t["status"] != "aberta":
                continue
            team = by_team.setdefault(t["team"], {"open": 0, "overdue": 0})
            team["open"] += 1
            team["overdue"] += t["overdue"]
    start_local = datetime.combine(H.today(), datetime.min.time(), hl7.LOCAL_TZ)
    done = list(db.scalars(select(Encounter).where(Encounter.hospital == hosp.code, Encounter.status == "alta",
                                                   Encounter.discharged_at >= start_local)))
    by_hour: dict[int, int] = {}
    for e in done:
        hour = H.aware(e.discharged_at).astimezone(hl7.LOCAL_TZ).hour
        by_hour[hour] = by_hour.get(hour, 0) + 1
    return {"hospital": P.hospital_dict(hosp), "patients": rows,
            "teams": [{"team": k, "label": H.TEAMS[k], **v} for k, v in sorted(by_team.items())],
            "summary": {"ready": sum(r["ready"] for r in rows), "lounge": sum(r["lounge"] for r in rows),
                        "lounge_ready": sum(r["lounge_ready"] and not r["lounge"] for r in rows),
                        "expected_today": sum(1 for r in rows if r["expected_discharge"] == H.iso(H.today())),
                        "overdue": sum(r["overdue_discharge"] for r in rows), "discharged_today": len(done),
                        "before_noon": sum(v for h, v in by_hour.items() if h < 12)},
            "discharges_by_hour": by_hour}


class TaskIn(BaseModel):
    tipo: str
    equipe: str
    descricao: str = Field(min_length=3, max_length=300)
    responsavel: str = Field("", max_length=120)
    prazo: datetime | None = None


@router.post("/internacoes/{enc_id}/pendencias", status_code=201)
def add_task(enc_id: int, body: TaskIn, hospital: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    enc = _enc(db, hosp, enc_id)
    task = H.add_task(db, hosp, user.username, enc, body.tipo, body.equipe, body.descricao, body.responsavel,
                      body.prazo)
    _commit(db)
    return _task_dict(task)


class TaskStatusIn(BaseModel):
    situacao: Literal["aberta", "concluida", "cancelada"]


@router.patch("/pendencias/{task_id}")
def update_task(task_id: int, body: TaskStatusIn, hospital: str | None = None, db: Session = Depends(get_db),
                user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    task = db.get(DischargeTask, task_id)
    if task is None or db.get(Encounter, task.encounter_id).hospital != hosp.code:
        raise HTTPException(404, "Pendência não encontrada.")
    H.close_task(db, hosp, user.username, task, body.situacao)
    _commit(db)
    return _task_dict(task)


# --------------------------------------------------------------------------- centro cirúrgico
@router.get("/cirurgias/fila")
def surgery_queue(hospital: str | None = None, db: Session = Depends(get_db), user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:fila_cirurgica")
    return P.queue(db, hosp)


@router.get("/cirurgias/salas")
def surgery_sessions(hospital: str | None = None, inicio: date | None = None, dias: int = Query(42, ge=1, le=84),
                     db: Session = Depends(get_db), user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:agenda_cirurgica")
    return P.sessions(db, hosp, inicio, dias)


def _session(db: Session, hosp: Hospital, session_id: int) -> SurgerySession:
    s = db.get(SurgerySession, session_id)
    if s is None or s.hospital != hosp.code:
        raise HTTPException(404, "Sala não encontrada.")
    return s


@router.get("/cirurgias/salas/{session_id}/sugestoes")
def surgery_suggestions(session_id: int, hospital: str | None = None, db: Session = Depends(get_db),
                        user: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    _patient_access(db, user, f"hospital:{hosp.code}:fila_cirurgica")
    return P.session_suggestions(db, hosp, _session(db, hosp, session_id))


class ScheduleIn(BaseModel):
    casos: list[int] = Field(min_length=1, max_length=20)


@router.post("/cirurgias/salas/{session_id}/agendar")
def schedule(session_id: int, body: ScheduleIn, hospital: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    n = P.schedule_cases(db, hosp, user.username, _session(db, hosp, session_id), body.casos)
    _commit(db)
    return {"scheduled": n}


def _case(db: Session, hosp: Hospital, case_id: int, version: int | None = None) -> SurgeryCase:
    case = db.get(SurgeryCase, case_id)
    if case is None or case.hospital != hosp.code:
        raise HTTPException(404, "Caso não encontrado.")
    if version is not None and case.version != version:
        raise HTTPException(409, "O caso mudou desde que a tela foi carregada.")
    return case


class ValidateIn(BaseModel):
    contato: bool = False
    preop: Literal["pendente", "apto", "inapto"] | None = None
    prioridade: int | None = Field(None, ge=1, le=4)
    retirar: bool = False
    motivo: str = Field("", max_length=200)
    version: int | None = None


@router.post("/cirurgias/casos/{case_id}/validar")
def validate_case(case_id: int, body: ValidateIn, hospital: str | None = None, db: Session = Depends(get_db),
                  user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    case = _case(db, hosp, case_id, body.version)
    P.validate_case(db, hosp, user.username, case, body.model_dump(exclude_unset=True, exclude={"version"}))
    _commit(db)
    return P.case_row(case, P.params(hosp))


class ReasonIn(BaseModel):
    motivo: str = Field(min_length=5, max_length=200)


@router.post("/cirurgias/casos/{case_id}/desmarcar")
def unschedule(case_id: int, body: ReasonIn, hospital: str | None = None, db: Session = Depends(get_db),
               user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    P.unschedule_case(db, hosp, user.username, _case(db, hosp, case_id), body.motivo)
    _commit(db)
    return {"ok": True}


# --------------------------------------------------------------------------- escala
@router.get("/escala")
def roster(hospital: str | None = None, inicio: date | None = None, dias: int = Query(7, ge=1, le=42),
           db: Session = Depends(get_db), _: User = Depends(viewer)):
    return P.roster(db, _hosp(db, hospital), inicio, dias)


@router.get("/escala/plantao")
def shift_staff(dia: date, turno: Literal["D", "N"], hospital: str | None = None, db: Session = Depends(get_db),
                _: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    rows = db.scalars(select(StaffShift).where(StaffShift.hospital == hosp.code, StaffShift.day == dia,
                                               StaffShift.shift == turno).order_by(StaffShift.unit_id,
                                                                                   StaffShift.role,
                                                                                   StaffShift.name))
    return {"staff": [{"id": s.id, "unit_id": s.unit_id, "home_unit_id": s.home_unit_id, "role": s.role,
                       "name": s.name, "status": s.status, "version": s.version} for s in rows],
            **P.float_suggestions(db, hosp, dia, turno)}


class MoveShiftIn(BaseModel):
    unidade: str


@router.post("/escala/{shift_id}/remanejar")
def move_shift(shift_id: int, body: MoveShiftIn, hospital: str | None = None, db: Session = Depends(get_db),
               user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    shift = db.get(StaffShift, shift_id)
    if shift is None or shift.hospital != hosp.code:
        raise HTTPException(404, "Plantão não encontrado.")
    P.move_shift(db, hosp, user.username, shift, body.unidade)
    _commit(db)
    return {"id": shift.id, "unit_id": shift.unit_id}


class AbsenceIn(BaseModel):
    falta: bool = True


@router.post("/escala/{shift_id}/falta")
def absence(shift_id: int, body: AbsenceIn, hospital: str | None = None, db: Session = Depends(get_db),
            user: User = Depends(operator)):
    hosp = _hosp(db, hospital)
    shift = db.get(StaffShift, shift_id)
    if shift is None or shift.hospital != hosp.code:
        raise HTTPException(404, "Plantão não encontrado.")
    P.mark_absence(db, hosp, user.username, shift, body.falta)
    _commit(db)
    return {"id": shift.id, "status": shift.status}


# --------------------------------------------------------------------------- integração e conciliação
@router.post("/hl7", response_class=PlainTextResponse)
async def receive_hl7(request: Request, hospital: str | None = None, db: Session = Depends(get_db),
                      _: User = Depends(require("analyst"))):
    """Recebe mensagens HL7 v2 ADT (texto, com ou sem moldura MLLP) e devolve um ACK por mensagem."""
    raw = (await request.body()).decode("utf-8", errors="replace")
    acks = []
    for msg in hl7.split_messages(raw):
        try:
            adt = hl7.parse_adt(msg, hospital or "")
        except hl7.Hl7Error as exc:
            acks.append(hl7.ack(msg, "AR", str(exc)))
            continue
        applied = H.apply_adt(db, adt)
        db.commit()
        code = {"aplicado": "AA", "ignorado": "AA", "erro": "AE"}[applied.event.status]
        acks.append(hl7.ack(msg, code, applied.event.detail))
    if not acks:
        raise HTTPException(422, "Nenhuma mensagem HL7 encontrada.")
    return PlainTextResponse("\r\n".join(acks), media_type="x-application/hl7-v2+er7")


@router.post("/fhir")
def receive_fhir(bundle: dict[str, Any] = Body(...), hospital: str | None = None, db: Session = Depends(get_db),
                 _: User = Depends(require("analyst"))):
    """Recebe um Bundle FHIR R4 com Encounter, Patient e Location (perfis da RNDS ou do prontuário)."""
    try:
        items = hl7.parse_fhir(bundle, hospital or "")
    except hl7.Hl7Error as exc:
        raise HTTPException(422, str(exc)) from exc
    results = []
    for adt in items:
        applied = H.apply_adt(db, adt)
        db.commit()
        results.append({"event": adt.event, "visit": adt.visit, "status": applied.event.status,
                        "detail": applied.event.detail})
    return {"results": results}


@router.get("/eventos")
def events(hospital: str | None = None, situacao: str | None = None, limit: int = Query(100, ge=1, le=500),
           db: Session = Depends(get_db), _: User = Depends(viewer)):
    hosp = _hosp(db, hospital)
    stmt = select(HospitalEvent).where(HospitalEvent.hospital == hosp.code)
    if situacao:
        stmt = stmt.where(HospitalEvent.status == situacao)
    rows = list(db.scalars(stmt.order_by(HospitalEvent.received_at.desc(), HospitalEvent.id.desc()).limit(limit)))
    since = H.now() - timedelta(hours=24)
    last24 = list(db.scalars(select(HospitalEvent).where(HospitalEvent.hospital == hosp.code,
                                                         HospitalEvent.received_at >= since)))
    last = max((H.aware(e.received_at) for e in last24), default=None)
    return {"events": [{"id": e.id, "at": H.iso(e.at), "received_at": H.iso(e.received_at), "kind": e.kind,
                        "source": e.source, "message_id": e.message_id, "status": e.status, "detail": e.detail,
                        "unit": (e.unit_id or "").split(":")[-1] or None,
                        "bed": (e.bed_id or "").split(":")[-1] or None, "encounter_id": e.encounter_id,
                        "simulated": e.simulated} for e in rows],
            "last_24h": {"total": len(last24), "errors": sum(e.status == "erro" for e in last24),
                         "ignored": sum(e.status == "ignorado" for e in last24),
                         "last_received": H.iso(last),
                         "minutes_since_last": round((H.now() - last).total_seconds() / 60, 1) if last else None}}


@router.get("/acoes")
def actions(hospital: str | None = None, situacao: str | None = None, limit: int = Query(200, ge=1, le=1000),
            db: Session = Depends(get_db), _: User = Depends(viewer)):
    """Registro de decisões. Pendentes e divergentes são o que falta lançar ou conferir no sistema de origem."""
    hosp = _hosp(db, hospital)
    H.refresh_divergences(db, hosp.code)
    db.commit()
    stmt = select(HospitalAction).where(HospitalAction.hospital == hosp.code)
    if situacao:
        stmt = stmt.where(HospitalAction.status.in_(situacao.split(",")))
    rows = list(db.scalars(stmt.order_by(HospitalAction.at.desc()).limit(limit)))
    counts: dict[str, int] = {}
    for a in db.scalars(select(HospitalAction).where(HospitalAction.hospital == hosp.code,
                                                     HospitalAction.status.in_(("pendente", "divergente")))):
        counts[a.status] = counts.get(a.status, 0) + 1
    return {"actions": [_action_dict(a) for a in rows], "counts": counts}


class CheckIn(BaseModel):
    situacao: Literal["confirmado", "dispensado"]
    nota: str = Field("", max_length=300)


@router.post("/acoes/{action_id}/conferir")
def check_action(action_id: int, body: CheckIn, hospital: str | None = None, db: Session = Depends(get_db),
                 user: User = Depends(operator)):
    """Quem lança no sistema de origem confirma aqui (ou dispensa, com nota)."""
    hosp = _hosp(db, hospital)
    item = db.get(HospitalAction, action_id)
    if item is None or item.hospital != hosp.code:
        raise HTTPException(404, "Decisão não encontrada.")
    if item.status not in ("pendente", "divergente"):
        raise HTTPException(409, "Esta decisão não está pendente.")
    if body.situacao == "dispensado" and len(body.nota.strip()) < 5:
        raise HTTPException(422, "Explique por que a decisão foi dispensada.")
    item.status, item.confirmed_at = body.situacao, H.now()
    item.note = f"{body.situacao.capitalize()} por {user.username}" + (f": {body.nota.strip()}" if body.nota else ".")
    _commit(db)
    return _action_dict(item)


# --------------------------------------------------------------------------- titular e retenção
class SubjectIn(BaseModel):
    tipo: str = Field("MR", max_length=8)
    identificador: str = Field(min_length=3, max_length=40)


@router.post("/titular")
def subject(body: SubjectIn, hospital: str | None = None, db: Session = Depends(get_db),
            user: User = Depends(require("admin"))):
    """Pedido do titular (LGPD, art. 18): o que o Mirante guarda sobre o paciente e quem acessou."""
    _cleared(db, user)
    hosp = _hosp(db, hospital)
    key = H.pseudonym(db, hosp.code, body.tipo, body.identificador)
    _patient_access(db, user, f"hospital:{hosp.code}:titular:{key}", "titular", always=True)
    encs = list(db.scalars(select(Encounter).where(Encounter.hospital == hosp.code, Encounter.patient_key == key)))
    cases = list(db.scalars(select(SurgeryCase).where(SurgeryCase.hospital == hosp.code,
                                                      SurgeryCase.patient_key == key)))
    entities = [f"hospital:{hosp.code}:internacao:{e.id}" for e in encs]
    accesses = list(db.scalars(select(PersonalDataAccess).where(PersonalDataAccess.entity_id.in_(entities))
                               .order_by(PersonalDataAccess.at))) if entities else []
    return {"patient_key": key,
            "encounters": [{"id": e.id, "visit": e.visit, "status": e.status, "arrived_at": H.iso(e.arrived_at),
                            "admitted_at": H.iso(e.admitted_at), "discharged_at": H.iso(e.discharged_at),
                            "unit_id": e.unit_id, "name_stored": bool(e.name_sealed)} for e in encs],
            "surgery_cases": [P.case_row(c, P.params(hosp)) for c in cases],
            "accesses": [{"at": H.iso(a.at), "username": a.username, "action": a.action, "detail": a.detail}
                         for a in accesses],
            "note": "Os dados oficiais do atendimento estão no prontuário do hospital, que é o controlador."}


class RetentionIn(BaseModel):
    dias: int = Field(90, ge=7, le=3650)


@router.post("/retencao")
def retention(body: RetentionIn, hospital: str | None = None, db: Session = Depends(get_db),
              user: User = Depends(require("admin"))):
    _cleared(db, user)
    hosp = _hosp(db, hospital)
    n = H.apply_retention(db, hosp.code, body.dias)
    H.record(db, hosp, user.username, "retencao_aplicada", dias=body.dias, nomes_apagados=n)
    _commit(db)
    return {"names_removed": n}


# --------------------------------------------------------------------------- rede (só agregados)
@network_router.get("")
def network(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return P.network(db)


@network_router.post("/publicar")
def publish_own(hospital: str | None = None, db: Session = Depends(get_db), user: User = Depends(operator)):
    """Gera o boletim agregado do hospital desta instalação e guarda na visão de rede."""
    hosp = _hosp(db, hospital)
    data = P.bulletin(db, hosp)
    P.store_bulletin(db, user.username, data)
    db.commit()
    return data


@network_router.get("/boletim")
def own_bulletin(hospital: str | None = None, db: Session = Depends(get_db), _: User = Depends(viewer)):
    """Boletim agregado para enviar à secretaria ou à central de regulação (sem dados de pacientes)."""
    return P.bulletin(db, _hosp(db, hospital))


@network_router.post("/boletins", status_code=201)
def receive_bulletin(data: dict[str, Any] = Body(...), db: Session = Depends(get_db),
                     user: User = Depends(require("analyst"))):
    item = P.store_bulletin(db, user.username, data)
    db.commit()
    return {"id": item.id}
