"""Leitura da operação: quadro central, previsão de leitos, superlotação do PS, centro cirúrgico, escala e rede.

Tudo aqui é explicável: cada número mostra de onde veio. Não há modelo de aprendizado de máquina; as regras e os
pesos estão no código e em docs/hospitais.md, e o hospital ajusta os parâmetros.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..hospital_models import (
    BedRequest,
    DischargeTask,
    Encounter,
    Hospital,
    HospitalAction,
    HospitalBed,
    HospitalEvent,
    HospitalUnit,
    NetworkBulletin,
    StaffShift,
    SurgeryCase,
    SurgerySession,
)
from . import hospital as H
from .hl7 import LOCAL_TZ

DEFAULTS: dict[str, Any] = {
    # Previsão de altas: probabilidade de sair na janela.
    "prob_alta_apto": 0.85,
    "prob_alta_prevista": 0.5,
    "janela_previsao_horas": 24,
    "dias_historico": 28,
    # Pronto-socorro
    "ventiladores_ps": 0,
    "horas_ultimo_leito_ps": None,
    "limite_espera_leito_horas": 4,
    "limite_rpa_horas": 1,
    "limite_higienizacao_horas": 2,
    "limite_regulacao_horas": 1,
    "limite_apto_alta_horas": 24,
    # Centro cirúrgico: prazo-alvo por prioridade (dias), intervalo entre cirurgias e regra 6-4-2.
    "prazo_prioridade_dias": {"1": 30, "2": 90, "3": 180, "4": 365},
    "intervalo_cirurgias_min": 30,
    "dias_validacao_contato": 90,
    "meta_ocupacao_sala": {"14": 0.85, "28": 0.70, "42": 0.50},
    # Escala: jornada semanal e índice de segurança técnica (Parecer Normativo Cofen nº 1/2024).
    "jornada_semanal_horas": 36,
    "ist": 0.15,
    "equipe_fixa": {},
}
NEDOCS_BANDS = [
    (20, 1, "Normal"),
    (60, 2, "Ocupado"),
    (100, 3, "Muito ocupado"),
    (140, 4, "Superlotado"),
    (180, 5, "Gravemente superlotado"),
    (float("inf"), 6, "Perigosamente superlotado"),
]


def params(hosp: Hospital) -> dict[str, Any]:
    merged = dict(DEFAULTS)
    for key, value in (hosp.params or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = {**merged[key], **value}
        else:
            merged[key] = value
    return merged


def _local(value: datetime | None) -> datetime | None:
    value = H.aware(value)
    return value.astimezone(LOCAL_TZ) if value else None


def _unit_maps(db: Session, hosp: Hospital) -> tuple[dict[str, HospitalUnit], list[HospitalBed]]:
    return {u.id: u for u in H.units(db, hosp.code)}, H.beds(db, hosp.code)


# --------------------------------------------------------------------------- capacidade por unidade
def capacity(db: Session, hosp: Hospital) -> list[dict[str, Any]]:
    unit_map, bed_rows = _unit_maps(db, hosp)
    counts: dict[str, Counter] = defaultdict(Counter)
    for bed in bed_rows:
        counts[bed.unit_id][bed.status] += 1
    waiting = Counter(e.needed_kind for e in H.active_encounters(db, hosp.code)
                      if e.status == "aguardando_leito" and e.needed_kind)
    out = []
    for unit in unit_map.values():
        c = counts[unit.id]
        total = sum(c.values())
        operational = total - c["bloqueado"]
        busy = c["ocupado"] + c["reservado"]
        out.append({
            "unit_id": unit.id, "code": unit.code, "name": unit.name, "kind": unit.kind,
            "kind_label": H.UNIT_KINDS[unit.kind], "specialty": unit.specialty, "total": total,
            "operational": operational, "occupied": c["ocupado"], "reserved": c["reservado"],
            "cleaning": c["higienizacao"], "blocked": c["bloqueado"], "free": c["livre"],
            "occupancy": round(busy / operational, 3) if operational else None,
            "waiting_kind": waiting[unit.kind] if unit.kind in H.INPATIENT_KINDS else 0,
        })
    order = list(H.UNIT_KINDS)
    out.sort(key=lambda r: (order.index(r["kind"]), r["code"]))
    return out


# --------------------------------------------------------------------------- previsão de leitos
def _admission_rate(db: Session, hosp: Hospital, days: int) -> tuple[dict[str, float], int]:
    """Internações não eletivas por dia, por tipo de unidade, na média dos últimos `days` dias."""
    db.flush()
    since = H.now() - timedelta(days=days)
    unit_map = {u.id: u for u in H.units(db, hosp.code)}
    rows = db.execute(select(HospitalEvent.unit_id, Encounter.origin).join(
        Encounter, Encounter.id == HospitalEvent.encounter_id).where(
        HospitalEvent.hospital == hosp.code, HospitalEvent.kind == "A01", HospitalEvent.status == "aplicado",
        HospitalEvent.at >= since)).all()
    counter: Counter = Counter()
    for unit_id, origin in rows:
        unit = unit_map.get(unit_id or "")
        if unit is not None and origin != "eletiva":
            counter[unit.kind] += 1
    first = db.scalar(select(HospitalEvent.at).where(HospitalEvent.hospital == hosp.code,
                                                     HospitalEvent.kind == "A01")
                      .order_by(HospitalEvent.at).limit(1))
    observed = days
    if first is not None:
        observed = max(1, min(days, math.ceil((H.now() - H.aware(first)).total_seconds() / 86400)))
    return {k: v / observed for k, v in counter.items()}, observed


def forecast(db: Session, hosp: Hospital, hours: int | None = None) -> dict[str, Any]:
    """Balanço de leitos por tipo de unidade para as próximas horas.

    oferta = livres + em higienização + altas esperadas (apto para alta: 85%; alta prevista na janela: 50%)
    demanda = aguardando leito + pré-internações + cirurgias agendadas que vão para o tipo + média de internações
              não eletivas nos últimos 28 dias, proporcional à janela
    """
    p = params(hosp)
    hours = int(hours or p["janela_previsao_horas"])
    end = H.now() + timedelta(hours=hours)
    end_day = _local(end).date()
    unit_map, bed_rows = _unit_maps(db, hosp)
    rate, observed = _admission_rate(db, hosp, int(p["dias_historico"]))
    kinds: dict[str, dict[str, Any]] = {}
    for kind in H.INPATIENT_KINDS:
        if not any(u.kind == kind for u in unit_map.values()):
            continue
        kinds[kind] = {"kind": kind, "label": H.UNIT_KINDS[kind], "beds": 0, "occupied": 0, "free": 0,
                       "cleaning": 0, "reserved": 0, "blocked": 0, "discharges_ready": 0, "discharges_expected": 0,
                       "expected_discharges": 0.0, "waiting": 0, "pre_admissions": 0, "surgeries": 0,
                       "unplanned_rate_day": round(rate.get(kind, 0.0), 2), "unplanned": 0.0}
    for bed in bed_rows:
        unit = unit_map.get(bed.unit_id)
        if unit is None or unit.kind not in kinds:
            continue
        row = kinds[unit.kind]
        row["beds"] += 1
        key = {"ocupado": "occupied", "livre": "free", "higienizacao": "cleaning", "reservado": "reserved",
               "bloqueado": "blocked"}[bed.status]
        row[key] += 1
    for enc in H.active_encounters(db, hosp.code):
        unit = unit_map.get(enc.unit_id or "")
        if enc.status == "internado" and unit is not None and unit.kind in kinds:
            row = kinds[unit.kind]
            if enc.ready_since is not None:
                row["discharges_ready"] += 1
                row["expected_discharges"] += p["prob_alta_apto"]
            elif enc.expected_discharge is not None and enc.expected_discharge <= end_day:
                row["discharges_expected"] += 1
                row["expected_discharges"] += p["prob_alta_prevista"]
        elif enc.status == "aguardando_leito" and enc.needed_kind in kinds:
            kinds[enc.needed_kind]["waiting"] += 1
        elif enc.status == "pre_internacao" and enc.needed_kind in kinds:
            kinds[enc.needed_kind]["pre_admissions"] += 1
    start_day = H.today()
    for (case,) in db.execute(select(SurgeryCase).join(
            SurgerySession, SurgerySession.id == SurgeryCase.session_id).where(
            SurgeryCase.hospital == hosp.code, SurgeryCase.status == "agendado",
            SurgerySession.day >= start_day, SurgerySession.day <= end_day)).all():
        kind = "uti" if case.needs_icu else case.destination_kind
        if kind in kinds:
            kinds[kind]["surgeries"] += 1
    out = []
    for row in kinds.values():
        row["unplanned"] = round(row["unplanned_rate_day"] * hours / 24, 1)
        row["expected_discharges"] = round(row["expected_discharges"], 1)
        supply = row["free"] + row["cleaning"] + row["expected_discharges"]
        demand = row["waiting"] + row["pre_admissions"] + row["surgeries"] + row["unplanned"]
        row["supply"], row["demand"] = round(supply, 1), round(demand, 1)
        row["balance"] = round(supply - demand, 1)
        row["status"] = "deficit" if row["balance"] < 0 else ("justo" if row["balance"] < 2 else "folga")
        out.append(row)
    return {"hours": hours, "until": H.iso(end), "history_days": observed, "kinds": out,
            "method": {
                "oferta": "livres + em higienização + altas esperadas",
                "altas": f"apto para alta conta {p['prob_alta_apto']:.0%}; alta prevista até "
                         f"{end_day.strftime('%d/%m')} conta {p['prob_alta_prevista']:.0%}",
                "demanda": "aguardando leito + pré-internações + cirurgias agendadas com destino no tipo + "
                           f"internações não eletivas (média de {observed} dias) proporcionais à janela",
            }}


# --------------------------------------------------------------------------- superlotação do PS (NEDOCS)
def nedocs(db: Session, hosp: Hospital) -> dict[str, Any]:
    """National Emergency Department Overcrowding Scale (Weiss et al., 2004), usada no programa Lean nas Emergências.

    escore = -20 + 85,8·(pacientes no PS / leitos do PS) + 600·(aguardando internação / leitos de internação)
             + 13,4·ventiladores no PS + 0,93·maior espera por leito (h) + 5,64·espera do último paciente até o leito (h)
    """
    p = params(hosp)
    unit_map, bed_rows = _unit_maps(db, hosp)
    ps_units = {uid for uid, u in unit_map.items() if u.kind == "ps"}
    if not ps_units:
        return {"available": False, "message": "Hospital sem pronto-socorro cadastrado."}
    ps_beds = sum(1 for b in bed_rows if b.unit_id in ps_units)
    hosp_beds = sum(1 for b in bed_rows if unit_map[b.unit_id].kind in H.INPATIENT_KINDS)
    active = H.active_encounters(db, hosp.code)
    in_ps = [e for e in active if e.unit_id in ps_units and e.status in ("pronto_socorro", "aguardando_leito")]
    boarders = [e for e in in_ps if e.status == "aguardando_leito"]
    longest = max((H.hours_since(e.requested_at) or 0 for e in boarders), default=0.0)
    vent = float(p["ventiladores_ps"] or 0)
    last_bed = p["horas_ultimo_leito_ps"]
    if ps_beds == 0 or hosp_beds == 0:
        return {"available": False, "message": "Cadastre os leitos do PS e de internação para calcular."}
    parts = {
        "pacientes": 85.8 * len(in_ps) / ps_beds,
        "internacoes": 600 * len(boarders) / hosp_beds,
        "ventiladores": 13.4 * vent,
        "maior_espera": 0.93 * longest,
        "ultimo_leito": 5.64 * float(last_bed or 0),
    }
    score = max(0.0, min(200.0, -20 + sum(parts.values())))
    level, label = next((lvl, lab) for limit, lvl, lab in NEDOCS_BANDS if score <= limit)
    return {
        "available": True, "score": round(score, 1), "level": level, "label": label,
        "inputs": {
            "ps_patients": {"value": len(in_ps), "source": "censo"},
            "ps_beds": {"value": ps_beds, "source": "estrutura"},
            "boarders": {"value": len(boarders), "source": "censo"},
            "hospital_beds": {"value": hosp_beds, "source": "estrutura"},
            "ventilators": {"value": vent, "source": "parâmetro do hospital (ventiladores_ps)"},
            "longest_boarder_hours": {"value": round(longest, 1), "source": "censo"},
            "last_bed_hours": {"value": last_bed, "source": "parâmetro do hospital (horas_ultimo_leito_ps)"
                               if last_bed is not None else "não informado; conta como 0"},
        },
        "parts": {k: round(v, 1) for k, v in parts.items()},
        "bands": [{"max": None if math.isinf(m) else m, "level": lvl, "label": lab} for m, lvl, lab in NEDOCS_BANDS],
    }


# --------------------------------------------------------------------------- centro cirúrgico
def _targets(p: dict[str, Any]) -> dict[int, int]:
    return {int(k): int(v) for k, v in p["prazo_prioridade_dias"].items()}


def case_row(case: SurgeryCase, p: dict[str, Any], ref: date | None = None) -> dict[str, Any]:
    ref = ref or H.today()
    waited = (ref - case.listed_at).days
    target = _targets(p).get(case.priority, 365)
    flags = []
    if waited > target:
        flags.append("prazo vencido")
    elif waited > 0.8 * target:
        flags.append("prazo perto de vencer")
    if case.last_contact is None or (ref - case.last_contact).days > int(p["dias_validacao_contato"]):
        flags.append("validar contato")
    if case.preop == "pendente":
        flags.append("pré-operatório pendente")
    elif case.preop == "inapto":
        flags.append("inapto no pré-operatório")
    if case.needs_icu:
        flags.append("precisa de UTI")
    return {"id": case.id, "initials": case.initials, "age": case.age, "sex": case.sex, "specialty": case.specialty,
            "procedure": case.procedure, "code": case.code, "priority": case.priority,
            "listed_at": H.iso(case.listed_at), "waited_days": waited, "target_days": target,
            "breach_ratio": round(waited / target, 2), "minutes": case.minutes, "preop": case.preop,
            "last_contact": H.iso(case.last_contact), "needs_icu": case.needs_icu,
            "destination_kind": case.destination_kind, "status": case.status, "session_id": case.session_id,
            "position": case.position, "flags": flags, "version": case.version}


def queue(db: Session, hosp: Hospital) -> dict[str, Any]:
    db.flush()
    p = params(hosp)
    cases = list(db.scalars(select(SurgeryCase).where(SurgeryCase.hospital == hosp.code,
                                                      SurgeryCase.status == "aguardando")))
    rows = [case_row(c, p) for c in cases]
    rows.sort(key=lambda r: (r["priority"], -r["breach_ratio"], r["listed_at"]))
    by_spec: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        by_spec[r["specialty"]]["total"] += 1
        by_spec[r["specialty"]]["vencidos"] += "prazo vencido" in r["flags"]
        by_spec[r["specialty"]]["validar"] += "validar contato" in r["flags"]
    return {"cases": rows, "targets": _targets(p),
            "by_specialty": [{"specialty": k, **v} for k, v in sorted(by_spec.items())],
            "total": len(rows), "breached": sum("prazo vencido" in r["flags"] for r in rows),
            "to_validate": sum("validar contato" in r["flags"] for r in rows)}


def _session_load(db: Session, session: SurgerySession, turnover: int) -> tuple[list[SurgeryCase], int]:
    db.flush()
    cases = list(db.scalars(select(SurgeryCase).where(SurgeryCase.session_id == session.id,
                                                      SurgeryCase.status.in_(("agendado", "realizado")))
                            .order_by(SurgeryCase.position, SurgeryCase.id)))
    used = sum(c.minutes for c in cases) + turnover * max(0, len(cases) - 1)
    return cases, used


def sessions(db: Session, hosp: Hospital, start: date | None = None, days: int = 42) -> dict[str, Any]:
    """Salas dos próximos dias com ocupação. Regra 6-4-2: revisar a agenda 6, 4 e 2 semanas antes."""
    db.flush()
    p = params(hosp)
    start = start or H.today()
    turnover = int(p["intervalo_cirurgias_min"])
    goals = sorted((int(k), float(v)) for k, v in p["meta_ocupacao_sala"].items())
    rows = []
    icu_by_day: Counter = Counter()
    for s in db.scalars(select(SurgerySession).where(
            SurgerySession.hospital == hosp.code, SurgerySession.day >= start,
            SurgerySession.day < start + timedelta(days=days), SurgerySession.status == "ativa")
            .order_by(SurgerySession.day, SurgerySession.room, SurgerySession.start)):
        cases, used = _session_load(db, s, turnover)
        util = used / s.minutes if s.minutes else 0.0
        ahead = (s.day - H.today()).days
        goal = next((g for limit, g in goals if ahead <= limit), None)
        flag = ""
        if goal is not None and util < goal:
            flag = f"abaixo da meta de {goal:.0%} a {ahead} dia{'s' if ahead != 1 else ''} da cirurgia"
        icu = sum(1 for c in cases if c.needs_icu and c.status == "agendado")
        icu_by_day[s.day] += icu
        rows.append({"id": s.id, "room": s.room, "day": H.iso(s.day), "start": s.start, "minutes": s.minutes,
                     "specialty": s.specialty, "surgeon": s.surgeon, "used_minutes": used,
                     "free_minutes": max(0, s.minutes - used), "utilization": round(util, 3),
                     "days_ahead": ahead, "flag": flag, "icu_cases": icu,
                     "cases": [{"id": c.id, "initials": c.initials, "procedure": c.procedure, "minutes": c.minutes,
                                "priority": c.priority, "needs_icu": c.needs_icu, "status": c.status,
                                "position": c.position} for c in cases]})
    icu_free = sum(1 for b in H.beds(db, hosp.code) if b.status in ("livre", "higienizacao")
                   and db.get(HospitalUnit, b.unit_id).kind == "uti")
    risks = [{"day": H.iso(d), "icu_cases": n, "icu_free_now": icu_free}
             for d, n in sorted(icu_by_day.items()) if n and n > icu_free and (d - H.today()).days <= 2]
    return {"start": H.iso(start), "days": days, "turnover_minutes": turnover, "goals": dict(goals),
            "sessions": rows, "icu_risks": risks}


def session_suggestions(db: Session, hosp: Hospital, session: SurgerySession) -> dict[str, Any]:
    """Preenche o tempo livre da sala pela fila: prioridade, depois quem está mais perto ou além do prazo, depois
    quem entrou antes. Só entra quem tem pré-operatório apto e é da especialidade da sala. A equipe revisa tudo."""
    db.flush()
    p = params(hosp)
    turnover = int(p["intervalo_cirurgias_min"])
    booked, used = _session_load(db, session, turnover)
    free = session.minutes - used
    candidates = [c for c in db.scalars(select(SurgeryCase).where(
        SurgeryCase.hospital == hosp.code, SurgeryCase.status == "aguardando"))
        if c.specialty.lower() == session.specialty.lower()]
    rows = [case_row(c, p, session.day) for c in candidates]
    rows.sort(key=lambda r: (r["priority"], -r["breach_ratio"], r["listed_at"]))
    picked, skipped = [], []
    for r in rows:
        cost = r["minutes"] + (turnover if booked or picked else 0)
        if r["preop"] != "apto":
            skipped.append({**r, "reason": "pré-operatório " + ("pendente" if r["preop"] == "pendente" else "inapto")})
        elif cost > free:
            skipped.append({**r, "reason": f"não cabe: precisa de {cost} min, restam {free}"})
        else:
            free -= cost
            why = [f"prioridade {r['priority']}", f"{r['waited_days']} de {r['target_days']} dias de espera"]
            if "validar contato" in r["flags"]:
                why.append("confirme o contato antes de agendar")
            picked.append({**r, "reasons": why})
    return {"session_id": session.id, "free_minutes_before": session.minutes - used, "free_minutes_after": free,
            "suggested": picked, "skipped": skipped[:15],
            "rule": "ordem: prioridade, proporção do prazo já consumida, data de entrada na fila; só pré-operatório apto "
                    "e da especialidade da sala; intervalo de "
                    f"{turnover} min entre cirurgias"}


def schedule_cases(db: Session, hosp: Hospital, username: str, session: SurgerySession, case_ids: list[int]) -> int:
    db.flush()
    p = params(hosp)
    turnover = int(p["intervalo_cirurgias_min"])
    booked, used = _session_load(db, session, turnover)
    if session.status != "ativa":
        raise HTTPException(409, "Sala cancelada.")
    pos = max((c.position or 0 for c in booked), default=0)
    for cid in case_ids:
        case = db.get(SurgeryCase, cid)
        if case is None or case.hospital != hosp.code:
            raise HTTPException(404, f"Caso {cid} não encontrado.")
        if case.status != "aguardando":
            raise HTTPException(409, f"Caso {cid} não está aguardando.")
        if case.preop != "apto":
            raise HTTPException(409, f"Caso {cid} sem pré-operatório apto.")
        cost = case.minutes + (turnover if pos else 0)
        if used + cost > session.minutes:
            raise HTTPException(409, f"Caso {cid} não cabe no tempo da sala.")
        used += cost
        pos += 1
        case.status, case.session_id, case.position = "agendado", session.id, pos
        H.record(db, hosp, username, "cirurgia_agendada", target="agenda_cirurgica", case=case.id,
                 sala=session.room, dia=H.iso(session.day), instrucao=f"Agendar {case.procedure} na sala "
                 f"{session.room} em {session.day.strftime('%d/%m')}, posição {pos}.")
    return len(case_ids)


def unschedule_case(db: Session, hosp: Hospital, username: str, case: SurgeryCase, reason: str) -> None:
    if case.status != "agendado":
        raise HTTPException(409, "Caso não está agendado.")
    if len(reason.strip()) < 5:
        raise HTTPException(422, "Informe o motivo.")
    session_id = case.session_id
    case.status, case.session_id, case.position = "aguardando", None, None
    H.record(db, hosp, username, "cirurgia_desmarcada", target="agenda_cirurgica", case=case.id, sessao=session_id,
             motivo=reason.strip()[:200])


def validate_case(db: Session, hosp: Hospital, username: str, case: SurgeryCase, changes: dict[str, Any]) -> None:
    """Validação da fila (contato, pré-operatório, prioridade, retirada). As correções vão para o registro de
    mudanças que a equipe de qualidade de dados lança no sistema de origem."""
    done: dict[str, Any] = {}
    if changes.get("contato"):
        case.last_contact = H.today()
        done["contato"] = H.iso(case.last_contact)
    if "preop" in changes:
        if changes["preop"] not in ("pendente", "apto", "inapto"):
            raise HTTPException(422, "Situação do pré-operatório desconhecida.")
        case.preop = changes["preop"]
        done["preop"] = case.preop
    if "prioridade" in changes:
        if int(changes["prioridade"]) not in (1, 2, 3, 4):
            raise HTTPException(422, "Prioridade vai de 1 a 4.")
        case.priority = int(changes["prioridade"])
        done["prioridade"] = case.priority
    if changes.get("retirar"):
        reason = str(changes.get("motivo", "")).strip()
        if len(reason) < 5:
            raise HTTPException(422, "Informe o motivo da retirada da fila.")
        if case.status == "agendado":
            raise HTTPException(409, "Desmarque a cirurgia antes de retirar da fila.")
        case.status, case.removed_reason = "retirado", reason[:200]
        done["retirado"] = reason[:200]
    if not done:
        raise HTTPException(422, "Nada a alterar.")
    H.record(db, hosp, username, "fila_validada", target="lista_espera", case=case.id, **done)


# --------------------------------------------------------------------------- escala de enfermagem
def staffing_need(db: Session, hosp: Hospital, unit: HospitalUnit,
                  encounters: list[Encounter] | None = None) -> dict[str, Any]:
    """Dimensionamento pelo Parecer Normativo Cofen nº 1/2024.

    Horas de enfermagem nas 24 h por paciente: mínimo 4, intermediário 6, alta dependência 10, semi-intensivo 10,
    intensivo 18. Percentual mínimo de enfermeiros conforme a categoria de maior carga da unidade. Profissionais em
    serviço por turno de 12 h = horas da unidade / 24. Quadro de pessoal = horas × (7 / jornada semanal) × (1 + IST).
    """
    p = params(hosp)
    fixed = (p.get("equipe_fixa") or {}).get(unit.code)
    if unit.kind not in H.INPATIENT_KINDS:
        if fixed:
            return {"method": "equipe mínima fixada pelo hospital", "nurses": int(fixed.get("enfermeiro", 0)),
                    "techs": int(fixed.get("tecnico", 0)), "total": int(fixed.get("enfermeiro", 0)) +
                    int(fixed.get("tecnico", 0)), "patients": None, "hours": None, "headcount": None,
                    "by_level": {}}
        return {"method": "unidade assistencial especial: fora do sistema de classificação de pacientes; "
                          "informe a equipe mínima do hospital", "nurses": None, "techs": None, "total": None,
                "patients": None, "hours": None, "headcount": None, "by_level": {}}
    if encounters is None:
        encounters = [e for e in H.active_encounters(db, hosp.code) if e.unit_id == unit.id
                      and e.status == "internado"]
    levels: Counter = Counter()
    for e in encounters:
        level = e.care_level or unit.care_level
        if e.age is not None and e.age < 6 and level == "minimo":
            level = "intermediario"
        levels[level] += 1
    reserved = sum(1 for b in H.beds(db, hosp.code) if b.unit_id == unit.id and b.status == "reservado")
    if reserved:
        levels[unit.care_level] += reserved
    hours = sum(H.CARE_LEVELS[lvl][1] * n for lvl, n in levels.items())
    if not hours:
        return {"method": "Parecer Normativo Cofen nº 1/2024", "nurses": 0, "techs": 0, "total": 0, "patients": 0,
                "hours": 0, "headcount": 0, "by_level": {}, "dominant": None, "nurse_share": None}
    dominant = max(levels, key=lambda lvl: (H.CARE_LEVELS[lvl][1] * levels[lvl], H.CARE_LEVELS[lvl][1]))
    share = H.CARE_LEVELS[dominant][2]
    total = math.ceil(hours / 24)
    nurses = max(1, math.ceil(total * share))
    total = max(total, nurses)
    km = 7 / float(p["jornada_semanal_horas"]) * (1 + float(p["ist"]))
    return {"method": "Parecer Normativo Cofen nº 1/2024", "patients": sum(levels.values()), "hours": hours,
            "by_level": dict(levels), "dominant": dominant, "nurse_share": share, "total": total, "nurses": nurses,
            "techs": total - nurses, "headcount": math.ceil(hours * km), "km": round(km, 4),
            "reserved_counted": reserved}


def shift_now() -> tuple[date, str]:
    """Dia e turno em curso no horário de Brasília. Da meia-noite às 7h, o turno é a noite que começou ontem."""
    local = H.now().astimezone(LOCAL_TZ)
    if local.hour >= 19:
        return local.date(), "N"
    if local.hour < 7:
        return local.date() - timedelta(days=1), "N"
    return local.date(), "D"


def roster(db: Session, hosp: Hospital, start: date | None = None, days: int = 7) -> dict[str, Any]:
    """Escala da semana por unidade e turno, comparada com a necessidade calculada pelo censo atual."""
    db.flush()
    start = start or shift_now()[0]  # a semana começa no turno em curso, para ele aparecer mesmo de madrugada
    unit_map = {u.id: u for u in H.units(db, hosp.code)}
    needs = {uid: staffing_need(db, hosp, u) for uid, u in unit_map.items()}
    shifts = list(db.scalars(select(StaffShift).where(
        StaffShift.hospital == hosp.code, StaffShift.day >= start, StaffShift.day < start + timedelta(days=days))))
    grid: dict[tuple[str, date, str], Counter] = defaultdict(Counter)
    for s in shifts:
        if s.status == "escalado":
            grid[(s.unit_id, s.day, s.shift)][s.role] += 1
    cur_day, cur_shift = shift_now()
    rows = []
    for uid, unit in unit_map.items():
        need = needs[uid]
        cells = []
        for i in range(days):
            d = start + timedelta(days=i)
            for sh in ("D", "N"):
                have = grid[(uid, d, sh)]
                cell = {"day": H.iso(d), "shift": sh, "nurses": have["enfermeiro"], "techs": have["tecnico"],
                        "current": d == cur_day and sh == cur_shift}
                if need["total"] is not None:
                    cell["nurse_gap"] = have["enfermeiro"] - need["nurses"]
                    cell["total_gap"] = have["enfermeiro"] + have["tecnico"] - need["total"]
                cells.append(cell)
        rows.append({"unit_id": uid, "code": unit.code, "name": unit.name, "kind": unit.kind, "need": need,
                     "cells": cells})
    return {"start": H.iso(start), "days": days, "current": {"day": H.iso(cur_day), "shift": cur_shift},
            "units": rows, "note": "Necessidade calculada pelo censo atual; nos dias seguintes vale como referência."}


def float_suggestions(db: Session, hosp: Hospital, day: date, shift: str) -> dict[str, Any]:
    """Remanejamentos de quem sobra para quem falta no turno. UTI e semi-intensiva só recebem quem é dessas unidades."""
    db.flush()
    unit_map = {u.id: u for u in H.units(db, hosp.code)}
    needs = {uid: staffing_need(db, hosp, u) for uid, u in unit_map.items()}
    staff = list(db.scalars(select(StaffShift).where(StaffShift.hospital == hosp.code, StaffShift.day == day,
                                                     StaffShift.shift == shift, StaffShift.status == "escalado")))
    by_unit: dict[str, dict[str, list[StaffShift]]] = defaultdict(lambda: defaultdict(list))
    for s in staff:
        by_unit[s.unit_id][s.role].append(s)
    surplus: dict[str, list[StaffShift]] = defaultdict(list)
    deficit: list[tuple[str, str, int]] = []
    for uid, need in needs.items():
        if need["total"] is None:
            continue
        want = {"enfermeiro": need["nurses"], "tecnico": need["techs"]}
        for role in ("enfermeiro", "tecnico"):
            have = by_unit[uid][role]
            if len(have) > want[role]:
                surplus[role].extend(sorted(have, key=lambda s: s.home_unit_id != uid)[: len(have) - want[role]])
            elif len(have) < want[role]:
                deficit.append((uid, role, want[role] - len(have)))
    deficit.sort(key=lambda d: (unit_map[d[0]].kind not in H.CRITICAL_KINDS, -d[2]))
    moves, unmet = [], []
    for uid, role, missing in deficit:
        target = unit_map[uid]
        for _ in range(missing):
            pool = [s for s in surplus[role] if target.kind not in H.CRITICAL_KINDS
                    or unit_map.get(s.home_unit_id, target).kind in H.CRITICAL_KINDS]
            if not pool:
                unmet.append({"unit_id": uid, "unit": target.name, "role": role})
                continue
            pick = sorted(pool, key=lambda s: (s.home_unit_id != uid, unit_map[s.unit_id].kind != target.kind))[0]
            surplus[role].remove(pick)
            moves.append({"shift_id": pick.id, "name": pick.name, "role": role,
                          "from_unit": unit_map[pick.unit_id].name, "to_unit_id": uid, "to_unit": target.name,
                          "reason": f"{target.name} precisa de mais {missing} {role}(s); "
                                    f"{unit_map[pick.unit_id].name} tem sobra"})
    return {"day": H.iso(day), "shift": shift, "moves": moves, "unmet": unmet,
            "rule": "Sobra = escalados acima da necessidade do Parecer Cofen 1/2024. UTI e semi-intensiva recebem "
                    "apenas profissionais lotados nessas unidades."}


def move_shift(db: Session, hosp: Hospital, username: str, shift: StaffShift, unit_id: str) -> None:
    unit = db.get(HospitalUnit, unit_id)
    if unit is None or unit.hospital != hosp.code:
        raise HTTPException(404, "Unidade não encontrada.")
    home = db.get(HospitalUnit, shift.home_unit_id)
    if unit.kind in H.CRITICAL_KINDS and (home is None or home.kind not in H.CRITICAL_KINDS):
        raise HTTPException(409, f"{unit.name} só recebe profissionais lotados em UTI ou semi-intensiva.")
    if shift.status != "escalado":
        raise HTTPException(409, "Plantão não está escalado.")
    origin = shift.unit_id
    shift.unit_id = unit.id
    H.record(db, hosp, username, "escala_remanejada", target="escala", shift=shift.id, de=origin, para=unit.id,
             dia=H.iso(shift.day), turno=shift.shift)


def mark_absence(db: Session, hosp: Hospital, username: str, shift: StaffShift, absent: bool) -> None:
    shift.status = "falta" if absent else "escalado"
    H.record(db, hosp, username, "escala_falta" if absent else "escala_presenca", target="escala", shift=shift.id,
             dia=H.iso(shift.day), turno=shift.shift)


# --------------------------------------------------------------------------- quadro central e alertas
def _alert(level: str, kind: str, text: str, link: str, count: int = 1) -> dict[str, Any]:
    return {"level": level, "kind": kind, "text": text, "link": link, "count": count}


def alerts(db: Session, hosp: Hospital, fc: dict[str, Any] | None = None, nd: dict[str, Any] | None = None,
           rs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    db.flush()
    p = params(hosp)
    out: list[dict[str, Any]] = []
    unit_map, bed_rows = _unit_maps(db, hosp)
    active = H.active_encounters(db, hosp.code)
    boarders = [e for e in active if e.status == "aguardando_leito"]
    over24 = [e for e in boarders if (H.hours_since(e.requested_at) or 0) >= 24
              and unit_map.get(e.unit_id or "") is not None and unit_map[e.unit_id].kind == "ps"]
    if over24:
        out.append(_alert("critico", "ps_24h", f"{len(over24)} paciente(s) no PS há mais de 24 h aguardando leito. "
                          "A Resolução CFM 2.077/2014 (art. 14) fixa 24 h como limite de permanência no PS.",
                          "/saude/alocacao", len(over24)))
    limit = float(p["limite_espera_leito_horas"])
    late = [e for e in boarders if limit <= (H.hours_since(e.requested_at) or 0) < 24]
    if late:
        out.append(_alert("atencao", "espera_leito", f"{len(late)} paciente(s) aguardando leito há mais de "
                           f"{limit:g} h.", "/saude/alocacao", len(late)))
    rpa = [e for e in boarders if e.origin == "rpa"
           and (H.hours_since(e.requested_at) or 0) >= float(p["limite_rpa_horas"])]
    if rpa:
        out.append(_alert("atencao", "rpa", f"{len(rpa)} paciente(s) presos na recuperação pós-anestésica.",
                          "/saude/alocacao", len(rpa)))
    cleaning = [b for b in bed_rows if b.status == "higienizacao"
                and (H.hours_since(b.status_since) or 0) >= float(p["limite_higienizacao_horas"])]
    if cleaning:
        out.append(_alert("atencao", "higienizacao", f"{len(cleaning)} leito(s) em higienização há mais de "
                           f"{float(p['limite_higienizacao_horas']):g} h.", "/saude/leitos", len(cleaning)))
    reqs = list(db.scalars(select(BedRequest).where(BedRequest.hospital == hosp.code,
                                                    BedRequest.status == "pendente")))
    old = [r for r in reqs if (H.hours_since(r.requested_at) or 0) >= float(p["limite_regulacao_horas"])]
    if old:
        out.append(_alert("critico" if any(r.priority == 1 for r in old) else "atencao", "regulacao",
                          f"{len(old)} pedido(s) da regulação sem resposta há mais de "
                          f"{float(p['limite_regulacao_horas']):g} h.", "/saude/alocacao", len(old)))
    ready = [e for e in active if e.status == "internado" and e.ready_since is not None
             and (H.hours_since(e.ready_since) or 0) >= float(p["limite_apto_alta_horas"])]
    if ready:
        out.append(_alert("atencao", "apto_alta", f"{len(ready)} paciente(s) aptos para alta há mais de "
                           f"{float(p['limite_apto_alta_horas']):g} h.", "/saude/altas", len(ready)))
    fc = fc or forecast(db, hosp)
    for row in fc["kinds"]:
        if row["status"] == "deficit":
            out.append(_alert("atencao", "previsao", f"{row['label']}: faltam cerca de {-row['balance']:.0f} leito(s) "
                               f"nas próximas {fc['hours']} h.", "/saude/leitos"))
    nd = nd or nedocs(db, hosp)
    if nd.get("available") and nd["level"] >= 4:
        out.append(_alert("critico" if nd["level"] >= 5 else "atencao", "nedocs",
                          f"PS {nd['label'].lower()} (NEDOCS {nd['score']:.0f}).", "/saude"))
    H.refresh_divergences(db, hosp.code)
    div = db.scalar(select(HospitalAction.id).where(HospitalAction.hospital == hosp.code,
                                                    HospitalAction.status == "divergente").limit(1))
    if div is not None:
        n = len(list(db.scalars(select(HospitalAction.id).where(HospitalAction.hospital == hosp.code,
                                                                HospitalAction.status == "divergente"))))
        out.append(_alert("atencao", "divergencia", f"{n} decisão(ões) sem confirmação ou diferente no prontuário.",
                          "/saude/integracao", n))
    day, shift = shift_now()
    rs = rs or roster(db, hosp, day, 1)
    short = [u["name"] for u in rs["units"] for c in u["cells"] if c["current"] and c.get("total_gap", 0) < 0]
    if short:
        out.append(_alert("atencao", "escala", "Equipe abaixo do Parecer Cofen 1/2024 neste turno: " +
                          ", ".join(short) + ".", "/saude/escala", len(short)))
    risks = sessions(db, hosp, H.today(), 3)["icu_risks"]
    for r in risks:
        out.append(_alert("atencao", "uti_cirurgia", f"{r['icu_cases']} cirurgia(s) com UTI em {r['day']} e "
                           f"{r['icu_free_now']} leito(s) de UTI disponíveis agora.", "/saude/cirurgias"))
    rank = {"critico": 0, "atencao": 1, "info": 2}
    out.sort(key=lambda a: rank[a["level"]])
    return out


def central(db: Session, hosp: Hospital) -> dict[str, Any]:
    db.flush()
    cap = capacity(db, hosp)
    fc = forecast(db, hosp)
    nd = nedocs(db, hosp)
    active = H.active_encounters(db, hosp.code)
    inpatient = [c for c in cap if c["kind"] in H.INPATIENT_KINDS]
    operational = sum(c["operational"] for c in inpatient)
    busy = sum(c["occupied"] + c["reserved"] for c in inpatient)
    start_local = datetime.combine(H.today(), datetime.min.time(), LOCAL_TZ)
    discharged_today = len(list(db.scalars(select(Encounter.id).where(
        Encounter.hospital == hosp.code, Encounter.status == "alta", Encounter.discharged_at >= start_local))))
    open_tasks = len(list(db.scalars(select(DischargeTask.id).join(Encounter).where(
        Encounter.hospital == hosp.code, DischargeTask.status == "aberta"))))
    reqs = len(list(db.scalars(select(BedRequest.id).where(BedRequest.hospital == hosp.code,
                                                           BedRequest.status == "pendente"))))
    waiting = [e for e in active if e.status == "aguardando_leito"]
    ps_ids = {c["unit_id"] for c in cap if c["kind"] == "ps"}
    return {
        "hospital": hospital_dict(hosp),
        "updated_at": H.iso(H.now()),
        "kpis": {
            "occupancy": round(busy / operational, 3) if operational else None,
            "inpatients": sum(1 for e in active if e.status == "internado"),
            "free_beds": sum(c["free"] for c in inpatient),
            "cleaning": sum(c["cleaning"] for c in inpatient),
            "blocked": sum(c["blocked"] for c in inpatient),
            "waiting": len(waiting),
            "longest_wait_hours": round(max((H.hours_since(e.requested_at) or 0 for e in waiting), default=0), 1),
            "ps_patients": sum(1 for e in active if e.status in ("pronto_socorro", "aguardando_leito")
                               and e.unit_id in ps_ids),
            "ready_for_discharge": sum(1 for e in active if e.status == "internado" and e.ready_since is not None),
            "discharged_today": discharged_today,
            "expected_discharges": round(sum(k["expected_discharges"] for k in fc["kinds"]), 1),
            "open_tasks": open_tasks,
            "regulation_pending": reqs,
        },
        "capacity": cap,
        "forecast": fc,
        "nedocs": nd,
        "alerts": alerts(db, hosp, fc, nd),
    }


def hospital_dict(hosp: Hospital) -> dict[str, Any]:
    return {"code": hosp.code, "name": hosp.name, "municipio": hosp.municipio, "mode": hosp.mode,
            "simulated": hosp.simulated, "params": params(hosp)}


# --------------------------------------------------------------------------- rede (só agregados)
def bulletin(db: Session, hosp: Hospital) -> dict[str, Any]:
    """Boletim do hospital para a rede: só números agregados, nenhum dado de paciente."""
    cap = capacity(db, hosp)
    nd = nedocs(db, hosp)
    by_kind: dict[str, Counter] = defaultdict(Counter)
    for c in cap:
        for key in ("total", "operational", "occupied", "reserved", "free", "cleaning", "blocked"):
            by_kind[c["kind"]][key] += c[key]
    waiting = Counter(e.needed_kind or "indefinido" for e in H.active_encounters(db, hosp.code)
                      if e.status == "aguardando_leito")
    return {"hospital": hosp.code, "name": hosp.name, "municipio": hosp.municipio, "at": H.iso(H.now()),
            "simulated": hosp.simulated, "kinds": {k: dict(v) for k, v in by_kind.items()},
            "waiting": dict(waiting), "nedocs": nd.get("score") if nd.get("available") else None}


SUPPRESS_BELOW = 5


def network(db: Session) -> dict[str, Any]:
    """Último boletim de cada hospital da rede. Contagens de pacientes aguardando abaixo de 5 aparecem como "<5"."""
    db.flush()
    latest: dict[str, NetworkBulletin] = {}
    for b in db.scalars(select(NetworkBulletin).order_by(NetworkBulletin.at)):
        latest[b.hospital] = b
    rows, totals = [], defaultdict(Counter)
    for b in latest.values():
        data = b.data or {}
        for kind, c in (data.get("kinds") or {}).items():
            for key, val in c.items():
                totals[kind][key] += int(val)
        waiting = {k: (v if v >= SUPPRESS_BELOW else "<5") for k, v in (data.get("waiting") or {}).items() if v}
        rows.append({"hospital": b.hospital, "name": b.name, "municipio": b.municipio, "at": H.iso(b.at),
                     "age_hours": round(H.hours_since(b.at) or 0, 1), "kinds": data.get("kinds") or {},
                     "waiting": waiting, "nedocs": b.nedocs, "simulated": bool(data.get("simulated"))})
    rows.sort(key=lambda r: r["name"])
    return {"hospitals": rows, "totals": {k: dict(v) for k, v in totals.items()},
            "rule": f"Só agregados. Contagens de pacientes aguardando menores que {SUPPRESS_BELOW} aparecem como <5."}


def store_bulletin(db: Session, username: str, data: dict[str, Any]) -> NetworkBulletin:
    for key in ("hospital", "name", "kinds"):
        if key not in data:
            raise HTTPException(422, f"Boletim sem o campo {key}.")
    forbidden = {"patients", "pacientes", "encounters", "nome", "name_sealed", "visit", "cpf", "cns"}
    if forbidden & {k.lower() for k in data}:
        raise HTTPException(422, "Boletim da rede não aceita dados de pacientes; envie só agregados.")
    for kind, counts in data["kinds"].items():
        if kind not in H.UNIT_KINDS or not isinstance(counts, dict):
            raise HTTPException(422, f"Tipo de unidade desconhecido no boletim: {kind}.")
        if any(not isinstance(v, int) or v < 0 for v in counts.values()):
            raise HTTPException(422, "As contagens do boletim devem ser inteiros não negativos.")
    at = datetime.fromisoformat(data["at"]) if data.get("at") else H.now()
    clean = {"kinds": data["kinds"], "waiting": {k: int(v) for k, v in (data.get("waiting") or {}).items()},
             "simulated": bool(data.get("simulated", False))}
    item = NetworkBulletin(hospital=str(data["hospital"])[:32], name=str(data["name"])[:200],
                           municipio=str(data.get("municipio", ""))[:7], at=H.aware(at), received_by=username,
                           data=clean, nedocs=data.get("nedocs"))
    db.add(item)
    return item
