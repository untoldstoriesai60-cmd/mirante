"""Hospital de demonstração com dados sintéticos.

Os pacientes, profissionais e hospitais da rede são inventados e marcados como simulados. O censo atual entra como
mensagens HL7 v2 que passam pelo mesmo leitor da integração real, para que a demonstração exercite o caminho todo.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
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
from . import hl7
from . import hospital as H
from . import hospital_plan as P

CODE = "DEMO-0001"
NAME = "Hospital Municipal Exemplo [DEMONSTRAÇÃO]"
MUNICIPIO = "3509502"  # Campinas (SP), código IBGE

UNITS = [
    # código, nome, tipo, nível, especialidade, leitos, leitos por quarto, leitos de isolamento
    ("PS-ADULTO", "Pronto-socorro adulto", "ps", "intermediario", "", 14, 1, 2),
    ("CM-A", "Clínica médica A", "enfermaria", "intermediario", "Clínica Médica", 24, 2, 2),
    ("CM-B", "Clínica médica B", "enfermaria", "intermediario", "Clínica Médica", 24, 2, 2),
    ("CC-1", "Clínica cirúrgica", "enfermaria", "intermediario", "Cirurgia", 20, 2, 2),
    ("PED", "Pediatria", "pediatria", "intermediario", "Pediatria", 12, 2, 2),
    ("SEMI", "Semi-intensiva adulto", "semi", "semi_intensivo", "", 8, 1, 2),
    ("UTI-A", "UTI adulto", "uti", "intensivo", "", 10, 1, 2),
    ("RPA", "Recuperação pós-anestésica", "rpa", "semi_intensivo", "", 6, 6, 0),
]
FIRST_F = ["Ana", "Maria", "Juliana", "Francisca", "Antônia", "Adriana", "Luciana", "Patrícia", "Fernanda", "Helena",
           "Beatriz", "Cláudia", "Rita", "Sônia", "Vera", "Lúcia", "Alice", "Laura", "Valentina", "Sofia"]
FIRST_M = ["José", "João", "Antônio", "Francisco", "Carlos", "Paulo", "Pedro", "Lucas", "Luiz", "Marcos", "Rafael",
           "Daniel", "Sebastião", "Raimundo", "Miguel", "Arthur", "Gabriel", "Heitor", "Davi", "Bernardo"]
LAST = ["Silva", "Santos", "Oliveira", "Souza", "Rodrigues", "Ferreira", "Alves", "Pereira", "Lima", "Gomes", "Costa",
        "Ribeiro", "Martins", "Carvalho", "Almeida", "Lopes", "Soares", "Fernandes", "Vieira", "Barbosa"]
SPECIALTIES = {
    "Cirurgia Geral": [("Colecistectomia videolaparoscópica", 120), ("Herniorrafia inguinal", 90),
                       ("Hernioplastia umbilical", 75), ("Apendicectomia eletiva", 90)],
    "Ortopedia": [("Artroplastia total de joelho", 180), ("Artroplastia total de quadril", 180),
                  ("Artroscopia de joelho", 90), ("Retirada de material de síntese", 60)],
    "Urologia": [("Ressecção transuretral de próstata", 120), ("Ureterolitotripsia", 90), ("Postectomia", 45)],
    "Ginecologia": [("Histerectomia total", 150), ("Laqueadura tubária", 60), ("Miomectomia", 120)],
    "Otorrinolaringologia": [("Amigdalectomia", 60), ("Septoplastia", 90), ("Timpanoplastia", 120)],
}
ROOMS = ["SALA 1", "SALA 2", "SALA 3", "SALA 4"]
ROOM_PLAN = {0: ["Cirurgia Geral", "Ortopedia", "Urologia", "Ginecologia"],
             1: ["Cirurgia Geral", "Ortopedia", "Otorrinolaringologia", "Ginecologia"],
             2: ["Cirurgia Geral", "Ortopedia", "Urologia", "Ginecologia"],
             3: ["Cirurgia Geral", "Ortopedia", "Otorrinolaringologia", "Urologia"],
             4: ["Cirurgia Geral", "Ortopedia", "Ginecologia", "Urologia"]}
NETWORK = [
    ("DEMO-0002", "Hospital Regional Norte [DEMONSTRAÇÃO]", 0.93),
    ("DEMO-0003", "Hospital Filantrópico Santa Clara [DEMONSTRAÇÃO]", 0.81),
    ("DEMO-0004", "Hospital Estadual Sul [DEMONSTRAÇÃO]", 0.97),
]


def _name(rng: random.Random, sex: str) -> str:
    first = rng.choice(FIRST_F if sex == "F" else FIRST_M)
    return f"{first} {rng.choice(LAST)} {rng.choice(LAST)}"


def _age(rng: random.Random, kind: str) -> int:
    if kind == "pediatria":
        return rng.choice([0, 1, 2, 3, 4, 5, 7, 9, 11, 13, 15, 16])
    if kind in ("uti", "semi"):
        return rng.randint(45, 92)
    return rng.randint(19, 90)


def _birth(age: int, rng: random.Random) -> date:
    return H.today() - timedelta(days=age * 365 + rng.randint(30, 330))


class _Feed:
    """Gera mensagens HL7 v2, passa pelo leitor e aplica, como faria a integração com o prontuário."""

    def __init__(self, db: Session, rng: random.Random):
        self.db, self.rng, self.seq, self.messages = db, rng, 0, []

    def send(self, event: str, **kw: Any) -> H.Applied:
        self.seq += 1
        raw = hl7.build_adt(event, hospital=CODE, control=f"DEMO{self.seq:06d}{self.rng.randint(0, 999):03d}", **kw)
        adt = hl7.parse_adt(raw, CODE)
        applied = H.apply_adt(self.db, adt, simulated=True)
        self.messages.append({"event": event, "status": applied.event.status, "detail": applied.event.detail,
                              "control": adt.message_id})
        return applied


def remove_demo(db: Session) -> None:
    hosp_codes = [CODE]
    enc_ids = select(Encounter.id).where(Encounter.hospital.in_(hosp_codes))
    db.execute(delete(DischargeTask).where(DischargeTask.encounter_id.in_(enc_ids)))
    for model in (HospitalAction, HospitalEvent, BedRequest, StaffShift, SurgeryCase, HospitalBed, Encounter):
        db.execute(delete(model).where(model.hospital.in_(hosp_codes)))
    db.execute(delete(SurgerySession).where(SurgerySession.hospital.in_(hosp_codes)))
    db.execute(delete(HospitalUnit).where(HospitalUnit.hospital.in_(hosp_codes)))
    db.execute(delete(NetworkBulletin).where(NetworkBulletin.hospital.in_([CODE] + [c for c, _, _ in NETWORK])))
    db.execute(delete(Hospital).where(Hospital.code.in_(hosp_codes)))
    db.flush()


def create_demo(db: Session, username: str, seed: int = 7) -> dict[str, Any]:
    rng = random.Random(seed)
    remove_demo(db)
    now = H.now()
    unit_rows, bed_rows = [], []
    for code, name, kind, level, spec, n, per_room, iso in UNITS:
        unit_rows.append({"codigo": code, "nome": name, "tipo": kind, "nivel_cuidado": level, "especialidade": spec})
        for i in range(n):
            room = f"{code}-{(i // per_room) + 1:02d}" if per_room > 1 else f"{code}-{i + 1:02d}"
            bed_rows.append({"unidade": code, "codigo": f"{code}-{i + 1:02d}", "quarto": room,
                             "isolamento": i >= n - iso and iso > 0})
    hosp = H.save_structure(db, {
        "codigo": CODE, "nome": NAME, "municipio": MUNICIPIO, "modo": "integrado", "simulado": True,
        "parametros": {"ventiladores_ps": 1, "horas_ultimo_leito_ps": 1.5,
                       "equipe_fixa": {"PS-ADULTO": {"enfermeiro": 3, "tecnico": 8},
                                       "RPA": {"enfermeiro": 1, "tecnico": 3}}},
    }, unit_rows, bed_rows)
    unit_map = {u.code: u for u in H.units(db, CODE)}
    beds_by_unit: dict[str, list[HospitalBed]] = {}
    for bed in H.beds(db, CODE):
        beds_by_unit.setdefault(bed.unit_id.split(":", 1)[1], []).append(bed)

    _history(db, rng, unit_map)
    feed = _Feed(db, rng)
    visit = 900000
    occupancy = {"CM-A": 0.92, "CM-B": 0.88, "CC-1": 0.8, "PED": 0.67, "SEMI": 0.88, "UTI-A": 0.9}
    inpatients: list[Encounter] = []
    for ucode, share in occupancy.items():
        unit = unit_map[ucode]
        pool = beds_by_unit[ucode]
        rooms_sex: dict[str, str] = {}
        target = round(len(pool) * share)
        for bed in pool[:target]:
            visit += 1
            sex = rooms_sex.get(bed.room) if unit.kind not in H.CRITICAL_KINDS else None
            sex = sex or rng.choice("MF")
            rooms_sex.setdefault(bed.room, sex)
            age = _age(rng, unit.kind)
            los = rng.uniform(0.3, 9 if unit.kind != "uti" else 14)
            admitted = now - timedelta(days=los)
            expected = None
            if rng.random() < 0.7:
                expected = H.today() + timedelta(days=rng.choice([-1, 0, 1, 1, 2, 2, 3, 4, 5, 6, 8]))
            spec = unit.specialty if unit.kind == "enfermaria" else ""
            if ucode == "CC-1":
                spec = rng.choice(list(SPECIALTIES))
            applied = feed.send("A01", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}",
                                name=_name(rng, sex), sex=sex, birth=_birth(age, rng), unit=ucode, room=bed.room,
                                bed=bed.code, specialty=spec, expected_discharge=expected, at=admitted)
            enc = applied.encounter
            if enc is not None:
                enc.origin = "eletiva" if ucode == "CC-1" and rng.random() < 0.6 else rng.choice(["ps", "ps",
                                                                                                  "regulacao"])
                if unit.kind == "enfermaria":
                    enc.care_level = rng.choices(["minimo", "intermediario", "alta_dependencia"], [2, 6, 2])[0]
                if rng.random() < 0.08:
                    enc.isolation = True
                inpatients.append(enc)

    # Pacientes aptos para alta, com pendências por equipe e alguns na sala de alta.
    ward = [e for e in inpatients if (e.unit_id or "").split(":", 1)[1] in ("CM-A", "CM-B", "CC-1", "PED")]
    rng.shuffle(ward)
    task_plan = [
        [("exame", "medica", "Resultado de ecocardiograma")],
        [("transporte", "transporte", "Ambulância para retorno ao município de origem")],
        [("vaga_externa", "externo", "Vaga em leito de retaguarda solicitada à Secretaria Municipal de Saúde"),
         ("servico_social", "servico_social", "Avaliação de rede de apoio familiar")],
        [("medicacao", "farmacia", "Conciliação de medicamentos e receita de alta")],
        [("equipamento", "externo", "Concentrador de oxigênio domiciliar")],
        [("parecer", "medica", "Parecer da cardiologia")],
        [("familia", "servico_social", "Contato com familiar responsável"),
         ("documentacao", "medica", "Relatório de alta")],
        [],
        [],
    ]
    for i, enc in enumerate(ward[:9]):
        enc.ready_since = now - timedelta(hours=rng.choice([2, 5, 9, 14, 20, 27, 31, 40]))
        enc.destination = rng.choice(["domicilio", "domicilio", "domicilio_apoio", "retaguarda"])
        if task_plan[i] and task_plan[i][0][0] == "vaga_externa":
            enc.destination = "retaguarda"
        for kind, team, text in task_plan[i]:
            db.add(DischargeTask(encounter_id=enc.id, kind=kind, team=team, description=text,
                                 owner=rng.choice(["Enf. plantonista", "NIR", "Serviço social", "Dr(a). assistente"]),
                                 due=now + timedelta(hours=rng.choice([2, 6, 12, 24])), created_by="demonstracao",
                                 created_at=enc.ready_since))
        if i in (1, 3):
            enc.lounge = True
    for enc in ward[9:15]:
        db.add(DischargeTask(encounter_id=enc.id, kind=rng.choice(["exame", "procedimento", "parecer"]),
                             team="medica", description="Aguardando definição da equipe", owner="Dr(a). assistente",
                             created_by="demonstracao", created_at=now - timedelta(hours=rng.randint(3, 30))))

    # Leitos em higienização e bloqueados, informados pelo prontuário (A20).
    for ucode, bstatus, n in (("CM-A", "higienizacao", 1), ("CM-B", "higienizacao", 2), ("CC-1", "higienizacao", 1),
                              ("UTI-A", "higienizacao", 1), ("CM-B", "bloqueado", 1), ("PED", "bloqueado", 1)):
        free = [b for b in beds_by_unit[ucode] if b.status == "livre"]
        for bed in free[:n]:
            hours_ago = rng.choice([0.5, 1.2, 2.6, 3.4]) if bstatus == "higienizacao" else 20
            feed.send("A20", unit=ucode, room=bed.room, bed=bed.code, bed_status=bstatus,
                      at=now - timedelta(hours=hours_ago))
            bed.status_since = now - timedelta(hours=hours_ago)
            if bstatus == "bloqueado":
                bed.note = "Manutenção de rede de gases" if ucode == "CM-B" else "Troca de mobiliário"

    # Pronto-socorro: pacientes em atendimento e pacientes aguardando leito (boarding).
    ps_beds = beds_by_unit["PS-ADULTO"]
    boarding = [("enfermaria", "CM-A", 27.5, "Clínica Médica"), ("enfermaria", "CM-B", 9.0, "Clínica Médica"),
                ("uti", "UTI-A", 6.2, ""), ("enfermaria", "CC-1", 4.5, "Cirurgia Geral"),
                ("semi", "SEMI", 2.1, ""), ("enfermaria", "CM-A", 1.0, "Clínica Médica")]
    for i, bed in enumerate(ps_beds[:13]):
        visit += 1
        sex = rng.choice("MF")
        age = _age(rng, "enfermaria")
        arrived = now - timedelta(hours=rng.uniform(0.5, 6))
        if i < len(boarding):
            arrived = now - timedelta(hours=boarding[i][2] + rng.uniform(2, 5))
        feed.send("A04", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", name=_name(rng, sex), sex=sex,
                  birth=_birth(age, rng), unit="PS-ADULTO", room=bed.room, bed=bed.code, patient_class="E",
                  at=arrived)
        if i < len(boarding):
            kind, need_unit, waited, spec = boarding[i]
            applied = feed.send("A14", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", sex=sex,
                                unit=need_unit, specialty=spec, patient_class="E",
                                at=now - timedelta(hours=waited))
            if applied.encounter is not None:
                applied.encounter.unit_id = H.unit_key(CODE, "PS-ADULTO")
                applied.encounter.bed_id = bed.id
                applied.encounter.needed_kind = kind
                applied.encounter.isolation = i == 1
    for _ in range(3):  # sem leito no PS: maca no corredor ou cadeira
        visit += 1
        sex = rng.choice("MF")
        feed.send("A04", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", name=_name(rng, sex), sex=sex,
                  birth=_birth(_age(rng, "enfermaria"), rng), unit="PS-ADULTO", patient_class="E",
                  at=now - timedelta(hours=rng.uniform(0.2, 3)))

    # Recuperação pós-anestésica: um paciente pronto para subir e sem leito.
    rpa = beds_by_unit["RPA"]
    for i, bed in enumerate(rpa[:3]):
        visit += 1
        sex = rng.choice("MF")
        feed.send("A01", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", name=_name(rng, sex), sex=sex,
                  birth=_birth(_age(rng, "enfermaria"), rng), unit="RPA", room=bed.room, bed=bed.code,
                  specialty="Ortopedia", at=now - timedelta(hours=2.5 - i * 0.6))
        if i == 0:
            applied = feed.send("A14", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", sex=sex,
                                unit="CC-1", specialty="Ortopedia", at=now - timedelta(hours=1.6))
            if applied.encounter is not None:
                applied.encounter.unit_id, applied.encounter.bed_id = H.unit_key(CODE, "RPA"), bed.id
                applied.encounter.origin = "rpa"
                applied.encounter.needed_kind = "enfermaria"

    # Pré-internações eletivas para amanhã (A05).
    for i in range(3):
        visit += 1
        sex = rng.choice("MF")
        feed.send("A05", visit=str(visit), patient_id=f"P{visit * 7 % 1000003:07d}", name=_name(rng, sex), sex=sex,
                  birth=_birth(_age(rng, "enfermaria"), rng), unit="CC-1", specialty="Cirurgia Geral",
                  at=now - timedelta(hours=8 + i))

    # Uma reserva já confirmada pelo prontuário e duas pendentes, uma delas antiga (vira divergência).
    waiting = sorted((e for e in H.active_encounters(db, CODE) if e.status == "aguardando_leito"),
                     key=lambda e: H.aware(e.requested_at))
    ages = [7.5, 0.4]
    for enc in waiting[1:]:
        options = [o for o in H.suggestions(db, hosp, H.need_of(enc), limit=10) if o["status"] == "livre"]
        if not options or not ages:
            continue
        action = H.reserve(db, hosp, "nir.demonstracao", enc, options[0]["bed_id"])
        action.at = now - timedelta(hours=ages.pop(0))
    db.flush()

    # Pedidos da central de regulação.
    for origin, protocol, kind, prio, age, sex, iso, text, hours_ago in [
        ("Central de Regulação Regional [DEMONSTRAÇÃO]", "REG-2026-118204", "uti", 1, 67, "M", False,
         "Insuficiência respiratória em ventilação não invasiva na UPA, necessita UTI.", 1.4),
        ("UPA Norte [DEMONSTRAÇÃO]", "REG-2026-118311", "enfermaria", 2, 74, "F", True,
         "Pneumonia com necessidade de isolamento respiratório.", 0.7),
        ("Central de Regulação Regional [DEMONSTRAÇÃO]", "REG-2026-118355", "pediatria", 3, 4, "M", False,
         "Bronquiolite, saturação limítrofe, necessita internação.", 0.3),
    ]:
        db.add(BedRequest(hospital=CODE, origin=origin, protocol=protocol, initials=rng.choice(["M. S.", "J. O.",
                                                                                                 "A. L."]),
                          age=age, sex=sex, needed_kind=kind, isolation=iso, priority=prio, summary=text,
                          requested_at=now - timedelta(hours=hours_ago), simulated=True))

    _surgery(db, rng)
    _staff(db, rng, unit_map)
    db.flush()
    _network(db, hosp, rng, username)
    H.record(db, hosp, username, "demonstracao_criada")
    db.commit()
    return {"hospital": CODE, "messages": len(feed.messages),
            "errors": [m for m in feed.messages if m["status"] == "erro"]}


def _history(db: Session, rng: random.Random, unit_map: dict[str, HospitalUnit]) -> None:
    """28 dias de internações encerradas, para a média de internações e o tempo de permanência."""
    now = H.now()
    daily = {"CM-A": 2.6, "CM-B": 2.4, "CC-1": 2.0, "PED": 1.2, "SEMI": 0.9, "UTI-A": 0.8}
    n = 0
    for day in range(28, 0, -1):
        for ucode, mean in daily.items():
            unit = unit_map[ucode]
            for _ in range(int(mean) + (1 if rng.random() < mean - int(mean) else 0)):
                n += 1
                admitted = now - timedelta(days=day, hours=rng.uniform(0, 23))
                discharged = admitted + timedelta(days=rng.uniform(1, 8))
                if discharged > now - timedelta(hours=2):
                    continue  # ainda estaria internado; o censo atual é gerado à parte
                origin = "eletiva" if ucode == "CC-1" and rng.random() < 0.5 else "ps"
                enc = Encounter(hospital=CODE, visit=f"H{n:06d}", patient_key=f"hist{n:06d}", status="alta",
                                origin=origin, unit_id=unit.id, arrived_at=admitted, admitted_at=admitted,
                                discharged_at=discharged, sex=rng.choice("MF"), age=_age(rng, unit.kind),
                                destination="domicilio", source="hl7", simulated=True, updated_at=discharged)
                db.add(enc)
                db.flush()
                db.add(HospitalEvent(at=admitted, received_at=admitted, hospital=CODE, kind="A01", source="hl7",
                                     encounter_id=enc.id, unit_id=unit.id, simulated=True,
                                     detail="histórico da demonstração"))
                db.add(HospitalEvent(at=discharged, received_at=discharged, hospital=CODE, kind="A03", source="hl7",
                                     encounter_id=enc.id, unit_id=unit.id, simulated=True,
                                     detail="histórico da demonstração"))
    db.flush()


def _surgery(db: Session, rng: random.Random) -> None:
    today = H.today()
    sessions: list[SurgerySession] = []
    for offset in range(0, 43):
        day = today + timedelta(days=offset)
        if day.weekday() > 4:
            continue
        for room, spec in zip(ROOMS, ROOM_PLAN[day.weekday()], strict=True):
            s = SurgerySession(hospital=CODE, room=room, day=day, start="07:00", minutes=360 if room != "SALA 4"
                               else 300, specialty=spec, surgeon=f"Equipe de {spec.lower()}", simulated=True)
            db.add(s)
            sessions.append(s)
    db.flush()
    cases: list[SurgeryCase] = []
    n = 0
    for spec, procs in SPECIALTIES.items():
        count = {"Cirurgia Geral": 130, "Ortopedia": 100, "Urologia": 100, "Ginecologia": 90,
                 "Otorrinolaringologia": 60}[spec]
        for _ in range(count):
            n += 1
            proc, minutes = rng.choice(procs)
            sex = "F" if spec == "Ginecologia" else ("M" if proc.startswith(("Ressecção", "Postectomia"))
                                                     else rng.choice("MF"))
            age = rng.randint(5, 14) if proc == "Amigdalectomia" and rng.random() < 0.6 else rng.randint(24, 82)
            prio = rng.choices([1, 2, 3, 4], [1, 3, 5, 3])[0]
            listed = today - timedelta(days=int(rng.triangular(5, 400, 60)))
            contact = listed + timedelta(days=rng.randint(0, max(0, (today - listed).days)))
            if rng.random() < 0.25:
                contact = None
            icu = proc.startswith("Artroplastia") and age > 70 or (spec == "Cirurgia Geral" and rng.random() < 0.05)
            c = SurgeryCase(hospital=CODE, patient_key=f"fila{n:05d}", initials=_name(rng, sex).split()[0][0] + ". "
                            + rng.choice(LAST)[0] + ".", age=age, sex=sex, specialty=spec, procedure=proc,
                            priority=prio, listed_at=listed, minutes=minutes + rng.choice([-15, 0, 0, 15, 30]),
                            preop=rng.choices(["apto", "pendente", "inapto"], [7, 2, 1])[0], last_contact=contact,
                            needs_icu=icu, destination_kind="enfermaria", simulated=True)
            db.add(c)
            cases.append(c)
    db.flush()
    turnover = P.DEFAULTS["intervalo_cirurgias_min"]
    fill = {14: 0.9, 28: 0.75, 43: 0.55}
    pool = sorted((c for c in cases if c.preop == "apto"), key=lambda c: (c.priority, c.listed_at))
    for s in sessions:
        ahead = (s.day - today).days
        goal = next(v for k, v in fill.items() if ahead < k)
        if s.room == "SALA 3" and 7 <= ahead < 14:
            goal = 0.45  # sala que vai aparecer abaixo da meta na revisão 6-4-2
        used, pos = 0, 0
        for c in list(pool):
            if used >= s.minutes * goal:
                break
            if c.specialty != s.specialty:
                continue
            cost = c.minutes + (turnover if pos else 0)
            if used + cost > s.minutes:
                continue
            used += cost
            pos += 1
            c.status, c.session_id, c.position = "agendado", s.id, pos
            pool.remove(c)
    # Duas artroplastias com UTI amanhã para mostrar o risco de leito crítico.
    tomorrow = [s for s in sessions if (s.day - today).days in (1, 2, 3) and s.specialty == "Ortopedia"]
    if tomorrow:
        for c in [c for c in cases if c.status == "agendado" and c.session_id == tomorrow[0].id][:2]:
            c.needs_icu = True


def _staff(db: Session, rng: random.Random, unit_map: dict[str, HospitalUnit]) -> None:
    today = P.shift_now()[0]  # dia do turno em curso: de madrugada, ainda é a noite de ontem
    hosp = db.get(Hospital, CODE)
    names = iter(f"{rng.choice(FIRST_F + FIRST_M)} {rng.choice(LAST)}" for _ in range(100000))
    for unit in unit_map.values():
        need = P.staffing_need(db, hosp, unit)
        nurses = need["nurses"] or 0
        techs = need["techs"] or 0
        for i in range(7):
            day = today + timedelta(days=i)
            for shift in ("D", "N"):
                delta = rng.choice([-1, 0, 0, 0, 0, 1]) if unit.kind in H.INPATIENT_KINDS and i > 0 else 0
                if unit.code == "CM-B" and i == 0:
                    delta = -2  # falta no turno de hoje
                if unit.code == "CC-1" and i == 0:
                    delta = 2  # sobra que pode ser remanejada
                n_nurse = max(1, nurses + (1 if delta > 1 else 0))
                n_tech = max(0, techs + delta)
                for role, count in (("enfermeiro", n_nurse), ("tecnico", n_tech)):
                    for _ in range(count):
                        db.add(StaffShift(hospital=CODE, unit_id=unit.id, home_unit_id=unit.id, day=day, shift=shift,
                                          role=role, name=next(names), simulated=True))


def _network(db: Session, hosp: Hospital, rng: random.Random, username: str) -> None:
    own = P.bulletin(db, hosp)
    P.store_bulletin(db, username, own)
    for code, name, occ in NETWORK:
        kinds = {}
        for kind, total in (("ps", rng.randint(10, 30)), ("enfermaria", rng.randint(60, 160)),
                            ("pediatria", rng.randint(10, 30)), ("uti", rng.randint(10, 30)),
                            ("semi", rng.randint(0, 12))):
            if total == 0:
                continue
            blocked = rng.randint(0, 2)
            operational = total - blocked
            occupied = min(operational, round(operational * min(1.0, occ + rng.uniform(-0.06, 0.06))))
            cleaning = min(operational - occupied, rng.randint(0, 3))
            kinds[kind] = {"total": total, "operational": operational, "occupied": occupied, "reserved": 0,
                           "cleaning": cleaning, "blocked": blocked, "free": operational - occupied - cleaning}
        P.store_bulletin(db, username, {
            "hospital": code, "name": name, "municipio": MUNICIPIO, "simulated": True, "kinds": kinds,
            "waiting": {"enfermaria": rng.randint(0, 12), "uti": rng.randint(0, 6)},
            "nedocs": round(rng.uniform(60, 170), 1),
            "at": (H.now() - timedelta(minutes=rng.randint(5, 50))).isoformat(),
        })


# --------------------------------------------------------------------------- simulação do próximo intervalo
def advance(db: Session, minutes: int = 60, seed: int | None = None) -> dict[str, Any]:
    """Simula o que o prontuário enviaria no próximo intervalo: confirmações de reservas, leitos limpos, altas,
    chegadas ao PS e pedidos de leito. Tudo entra como HL7 v2 pelo mesmo leitor da integração."""
    hosp = db.get(Hospital, CODE)
    if hosp is None:
        return {"messages": [], "message": "Crie o hospital de demonstração antes."}
    rng = random.Random(seed)
    feed = _Feed(db, rng)
    feed.seq = int(datetime.now().timestamp()) % 1000000
    scale = max(0.25, minutes / 60)
    for bed in [b for b in H.beds(db, CODE) if b.status == "reservado" and b.reserved_encounter]:
        enc = db.get(Encounter, bed.reserved_encounter)
        if enc is None or rng.random() > 0.7:
            continue
        unit = db.get(HospitalUnit, bed.unit_id)
        feed.send("A02" if enc.status == "internado" else "A01", visit=enc.visit, sex=enc.sex, unit=unit.code,
                  room=bed.room, bed=bed.code)
    for bed in [b for b in H.beds(db, CODE) if b.status == "higienizacao"]:
        if (H.hours_since(bed.status_since) or 0) * 60 >= 40 and rng.random() < 0.6 * scale:
            unit = db.get(HospitalUnit, bed.unit_id)
            feed.send("A20", unit=unit.code, room=bed.room, bed=bed.code, bed_status="livre")
    ready = [e for e in H.active_encounters(db, CODE) if e.status == "internado" and e.ready_since is not None]
    open_by_enc = {t.encounter_id for t in db.scalars(select(DischargeTask).where(DischargeTask.status == "aberta"))}
    for enc in ready:
        chance = 0.5 if enc.id not in open_by_enc else 0.08
        if rng.random() < chance * scale:
            feed.send("A03", visit=enc.visit, sex=enc.sex, disposition=enc.destination or "domicilio")
    ps = [e for e in H.active_encounters(db, CODE) if e.status == "pronto_socorro"]
    for enc in ps:
        roll = rng.random()
        if roll < 0.15 * scale:
            feed.send("A03", visit=enc.visit, sex=enc.sex, disposition="domicilio")
        elif roll < 0.25 * scale:
            unit = rng.choice(["CM-A", "CM-B", "UTI-A", "CC-1"])
            feed.send("A14", visit=enc.visit, sex=enc.sex, unit=unit, patient_class="E")
    free_ps = [b for b in H.beds(db, CODE) if b.unit_id == H.unit_key(CODE, "PS-ADULTO") and b.status == "livre"]
    for _ in range(rng.choice([1, 2, 2, 3]) if scale >= 1 else 1):
        sex = rng.choice("MF")
        visit = f"9{rng.randint(10000, 99999)}"
        bed = free_ps.pop(0) if free_ps else None
        feed.send("A04", visit=visit, patient_id=f"P{rng.randint(1, 9999999):07d}", name=_name(rng, sex), sex=sex,
                  birth=_birth(_age(rng, "enfermaria"), rng), unit="PS-ADULTO", room=bed.room if bed else "",
                  bed=bed.code if bed else "", patient_class="E")
    db.commit()
    return {"messages": feed.messages, "minutes": minutes}
