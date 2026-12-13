"""Leitura de mensagens ADT do prontuário: HL7 v2 (MLLP ou texto) e recursos FHIR R4.

As duas entradas viram o mesmo objeto `Adt`, que services/hospital.py aplica ao censo.
Só os campos usados na operação são lidos. Data de nascimento vira idade; o identificador do paciente vira
pseudônimo antes de chegar ao banco.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("America/Sao_Paulo")

# Eventos ADT tratados (HL7 v2.5, capítulo 3).
EVENTS = {
    "A01": "Internação",
    "A02": "Transferência interna",
    "A03": "Alta",
    "A04": "Registro no pronto-socorro",
    "A05": "Pré-internação",
    "A08": "Atualização de dados",
    "A11": "Cancelamento de internação",
    "A12": "Cancelamento de transferência",
    "A13": "Cancelamento de alta",
    "A14": "Pedido de internação (aguardando leito)",
    "A20": "Situação do leito",
    "A27": "Cancelamento do pedido de internação",
}
# Preferência do identificador do paciente em PID-3 (tipo do HL7 0203 e usos no Brasil).
ID_PRIORITY = ("MR", "PI", "CNS", "NS", "CPF", "PN", "SS")
# PV1-36 (tabela 0112) para o destino da alta.
DISPOSITION = {
    "01": "domicilio", "1": "domicilio", "06": "domicilio_apoio", "6": "domicilio_apoio",
    "02": "transferencia", "2": "transferencia", "03": "longa_permanencia", "3": "longa_permanencia",
    "04": "longa_permanencia", "4": "longa_permanencia", "05": "retaguarda", "5": "retaguarda",
    "20": "obito",
}
# NPU-2 (tabela 0116) para a situação do leito.
BED_STATUS = {"C": "bloqueado", "H": "higienizacao", "K": "higienizacao", "O": "ocupado", "U": "livre",
              "I": "bloqueado"}


class Hl7Error(ValueError):
    pass


@dataclass
class Adt:
    event: str
    hospital: str
    visit: str
    patient_id: str = ""
    id_type: str = ""
    name: str = ""
    sex: str = "U"
    birth: date | None = None
    patient_class: str = ""
    unit: str = ""
    room: str = ""
    bed: str = ""
    prior_unit: str = ""
    prior_bed: str = ""
    at: datetime = field(default_factory=lambda: datetime.now(UTC))
    admitted_at: datetime | None = None
    discharged_at: datetime | None = None
    expected_discharge: date | None = None
    specialty: str = ""
    disposition: str = ""
    bed_status: str = ""
    message_id: str = ""
    digest: str = ""
    source: str = "hl7"


# --------------------------------------------------------------------------- HL7 v2
def split_messages(text: str) -> list[str]:
    """Separa mensagens recebidas em lote ou com o envelope MLLP (0x0B ... 0x1C 0x0D)."""
    text = text.replace("\x0b", "").replace("\x1c", "\n")
    text = text.replace("\r\n", "\r").replace("\n", "\r")
    parts = re.split(r"\r(?=MSH)", "\r" + text.strip("\r "))
    return [p.strip("\r ") for p in parts if p.strip("\r ").startswith("MSH")]


class Message:
    def __init__(self, raw: str):
        raw = raw.strip()
        if not raw.startswith("MSH") or len(raw) < 8:
            raise Hl7Error("A mensagem precisa começar com o segmento MSH.")
        self.raw = raw
        self.sep = raw[3]
        enc = raw[4:8]
        self.comp, self.rep, self.esc = enc[0], enc[1], enc[2]
        self.sub = enc[3] if len(enc) > 3 else "&"
        self.segments: dict[str, list[list[str]]] = {}
        for line in raw.replace("\n", "\r").split("\r"):
            line = line.strip()
            if len(line) < 3:
                continue
            fields = line.split(self.sep)
            name = fields[0]
            if name == "MSH":
                fields = ["MSH", self.sep] + fields[1:]  # MSH-1 é o próprio separador
            self.segments.setdefault(name, []).append(fields)

    def _unescape(self, value: str) -> str:
        e = self.esc
        if e not in value:
            return value
        table = {"F": self.sep, "S": self.comp, "T": self.sub, "R": self.rep, "E": e}
        return re.sub(re.escape(e) + r"([FSTRE])" + re.escape(e), lambda m: table[m.group(1)], value)

    def field(self, seg: str, n: int, rep: int = 0) -> str:
        rows = self.segments.get(seg)
        if not rows or n >= len(rows[0]):
            return ""
        reps = rows[0][n].split(self.rep)
        return reps[rep] if rep < len(reps) else ""

    def get(self, seg: str, n: int, comp: int = 1, rep: int = 0) -> str:
        parts = self.field(seg, n, rep).split(self.comp)
        value = parts[comp - 1] if comp - 1 < len(parts) else ""
        return self._unescape(value.split(self.sub)[0]).strip()

    def repetitions(self, seg: str, n: int) -> list[list[str]]:
        rows = self.segments.get(seg)
        if not rows or n >= len(rows[0]):
            return []
        return [[self._unescape(c.split(self.sub)[0]).strip() for c in r.split(self.comp)]
                for r in rows[0][n].split(self.rep) if r]


def parse_ts(value: str) -> datetime | None:
    """Data e hora do HL7 (AAAAMMDD[HHMM[SS[.s]]][±ZZZZ]). Sem fuso, vale o horário de Brasília."""
    value = (value or "").strip()
    if not value:
        return None
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?(?:\.\d+)?([+-]\d{4})?", value)
    if not m:
        raise Hl7Error(f"Data e hora inválida: {value!r}")
    y, mo, d, h, mi, s, tz = m.groups()
    dt = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0))
    if tz:
        sign = 1 if tz[0] == "+" else -1
        from datetime import timedelta, timezone
        offset = timezone(sign * timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5])))
        return dt.replace(tzinfo=offset).astimezone(UTC)
    return dt.replace(tzinfo=LOCAL_TZ).astimezone(UTC)


def _date(value: str) -> date | None:
    ts = parse_ts(value[:8]) if value else None
    return ts.astimezone(LOCAL_TZ).date() if ts else None


def _patient_id(reps: list[list[str]]) -> tuple[str, str]:
    found = {}
    for comps in reps:
        ident = comps[0] if comps else ""
        kind = (comps[4] if len(comps) > 4 else "").upper()
        if ident:
            found.setdefault(kind, ident)
    for kind in ID_PRIORITY:
        if kind in found:
            return found[kind], kind
    if found:
        kind, ident = next(iter(found.items()))
        return ident, kind or "ID"
    return "", ""


def parse_adt(raw: str, default_hospital: str = "") -> Adt:
    msg = Message(raw)
    kind = msg.get("MSH", 9, 1)
    event = (msg.get("MSH", 9, 2) or msg.get("EVN", 1)).upper()
    if kind and kind.upper() != "ADT":
        raise Hl7Error(f"Tipo de mensagem não tratado: {kind}. Envie mensagens ADT.")
    if not event:
        raise Hl7Error("Evento ausente em MSH-9.")
    hospital = default_hospital or msg.get("PV1", 3, 4) or msg.get("MSH", 4, 1)
    if event == "A20":
        bed = msg.repetitions("NPU", 1)
        loc = bed[0] if bed else []
        status = msg.get("NPU", 2)
        return Adt(event=event, hospital=hospital, visit="", unit=loc[0] if loc else "",
                   room=loc[1] if len(loc) > 1 else "", bed=loc[2] if len(loc) > 2 else "",
                   bed_status=BED_STATUS.get(status.upper(), ""), at=parse_ts(msg.get("EVN", 2))
                   or parse_ts(msg.get("MSH", 7)) or datetime.now(UTC), message_id=msg.get("MSH", 10),
                   digest=hashlib.sha256(raw.encode()).hexdigest())
    visit = msg.get("PV1", 19) or msg.get("PID", 18)
    if not visit:
        raise Hl7Error("Número do atendimento ausente (PV1-19).")
    pid, id_type = _patient_id(msg.repetitions("PID", 3))
    family, given = msg.get("PID", 5, 1), msg.get("PID", 5, 2)
    birth = _date(msg.get("PID", 7))
    sex = (msg.get("PID", 8) or "U")[:1].upper()
    return Adt(
        event=event, hospital=hospital, visit=visit, patient_id=pid, id_type=id_type,
        name=" ".join(p for p in (given, family) if p), sex=sex if sex in "MFOU" else "U", birth=birth,
        patient_class=msg.get("PV1", 2).upper(),
        unit=msg.get("PV1", 3, 1), room=msg.get("PV1", 3, 2), bed=msg.get("PV1", 3, 3),
        prior_unit=msg.get("PV1", 6, 1), prior_bed=msg.get("PV1", 6, 3),
        at=parse_ts(msg.get("EVN", 6)) or parse_ts(msg.get("EVN", 2)) or parse_ts(msg.get("MSH", 7))
        or datetime.now(UTC),
        admitted_at=parse_ts(msg.get("PV1", 44)), discharged_at=parse_ts(msg.get("PV1", 45)),
        expected_discharge=_date(msg.get("PV2", 9)), specialty=msg.get("PV1", 10),
        disposition=DISPOSITION.get(msg.get("PV1", 36), ""), message_id=msg.get("MSH", 10),
        digest=hashlib.sha256(raw.encode()).hexdigest(),
    )


def ack(raw: str | None, code: str, text: str = "") -> str:
    """Resposta ACK (MSA-1 AA, AE ou AR) para o sistema que enviou."""
    now = datetime.now(LOCAL_TZ).strftime("%Y%m%d%H%M%S")
    control, sending, facility, version = "", "", "", "2.5"
    if raw:
        try:
            msg = Message(raw)
            control, sending, facility = msg.get("MSH", 10), msg.get("MSH", 3), msg.get("MSH", 4)
            version = msg.get("MSH", 12) or version
        except Hl7Error:
            pass
    clean = re.sub(r"[|^~\\&\r\n]", " ", text)[:80]
    return (f"MSH|^~\\&|MIRANTE|MIRANTE|{sending}|{facility}|{now}||ACK|{control}-ACK|P|{version}\r"
            f"MSA|{code}|{control}|{clean}\r")


# --------------------------------------------------------------------------- FHIR R4
FHIR_STATUS = {"planned": "A14", "arrived": "A04", "triaged": "A04", "in-progress": "A01", "onleave": "A01",
               "finished": "A03", "cancelled": "A11", "entered-in-error": "A11"}


def _ident(resource: dict[str, Any]) -> tuple[str, str]:
    for ident in resource.get("identifier") or []:
        coding = ((ident.get("type") or {}).get("coding") or [{}])[0]
        code = (coding.get("code") or "").upper()
        if ident.get("value") and code in ID_PRIORITY:
            return ident["value"], code
    for ident in resource.get("identifier") or []:
        if ident.get("value"):
            return ident["value"], "ID"
    return "", ""


def _fhir_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Hl7Error(f"Data FHIR inválida: {value!r}") from exc
    return (dt if dt.tzinfo else dt.replace(tzinfo=LOCAL_TZ)).astimezone(UTC)


def parse_fhir(bundle: dict[str, Any], default_hospital: str = "") -> list[Adt]:
    """Bundle com Encounter, Patient e Location. Cada Encounter vira um Adt."""
    if bundle.get("resourceType") != "Bundle":
        raise Hl7Error("Envie um Bundle FHIR R4.")
    by_ref: dict[str, dict[str, Any]] = {}
    encounters = []
    for entry in bundle.get("entry") or []:
        res = entry.get("resource") or {}
        rtype, rid = res.get("resourceType"), res.get("id")
        if rtype and rid:
            by_ref[f"{rtype}/{rid}"] = res
        if entry.get("fullUrl"):
            by_ref[entry["fullUrl"]] = res
        if rtype == "Encounter":
            encounters.append(res)
    if not encounters:
        raise Hl7Error("O Bundle não tem Encounter.")
    out = []
    for enc in encounters:
        visit, _ = _ident(enc)
        visit = visit or enc.get("id", "")
        if not visit:
            raise Hl7Error("Encounter sem identificador.")
        patient = by_ref.get((enc.get("subject") or {}).get("reference", ""), {})
        pid, id_type = _ident(patient)
        name = ""
        for n in patient.get("name") or []:
            name = n.get("text") or " ".join([*(n.get("given") or []), n.get("family") or ""]).strip()
            if name:
                break
        sex = {"male": "M", "female": "F", "other": "O"}.get(patient.get("gender", ""), "U")
        birth = date.fromisoformat(patient["birthDate"][:10]) if patient.get("birthDate") else None
        unit = room = bed = ""
        for loc in enc.get("location") or []:
            if loc.get("status") not in (None, "active", "reserved"):
                continue
            res = by_ref.get((loc.get("location") or {}).get("reference", ""), {})
            phys = (((res.get("physicalType") or {}).get("coding") or [{}])[0].get("code") or "").lower()
            code = res.get("name") or (_ident(res)[0])
            if phys == "bd":
                bed = code
                parent = by_ref.get((res.get("partOf") or {}).get("reference", ""), {})
                if parent:
                    pphys = (((parent.get("physicalType") or {}).get("coding") or [{}])[0].get("code") or "").lower()
                    if pphys == "ro":
                        room = parent.get("name", "")
                        parent = by_ref.get((parent.get("partOf") or {}).get("reference", ""), {})
                    unit = unit or parent.get("name") or _ident(parent)[0]
            elif phys == "ro":
                room = code
            elif phys in ("wa", "wi", "lvl", ""):
                unit = unit or code
        provider = by_ref.get((enc.get("serviceProvider") or {}).get("reference", ""), {})
        period = enc.get("period") or {}
        hosp = enc.get("hospitalization") or {}
        disp = (((hosp.get("dischargeDisposition") or {}).get("coding") or [{}])[0].get("code") or "")
        status = enc.get("status", "")
        event = FHIR_STATUS.get(status)
        if event is None:
            raise Hl7Error(f"Situação do Encounter não tratada: {status!r}")
        if event == "A01" and not bed:
            event = "A14"
        cls = ((enc.get("class") or {}).get("code") or "").upper()
        raw = repr(sorted(enc.items()))
        out.append(Adt(
            event=event, hospital=default_hospital or _ident(provider)[0], visit=visit, patient_id=pid,
            id_type=id_type, name=name, sex=sex, birth=birth, patient_class={"IMP": "I", "EMER": "E"}.get(cls, cls),
            unit=unit, room=room, bed=bed, at=_fhir_ts((enc.get("meta") or {}).get("lastUpdated"))
            or datetime.now(UTC), admitted_at=_fhir_ts(period.get("start")), discharged_at=_fhir_ts(period.get("end")),
            disposition=DISPOSITION.get(disp, disp if disp in DISPOSITION.values() else ""),
            specialty=(((enc.get("serviceType") or {}).get("coding") or [{}])[0].get("display") or ""),
            message_id=enc.get("id", ""), digest=hashlib.sha256(raw.encode()).hexdigest(), source="fhir",
        ))
    return out


def age_at(birth: date | None, when: datetime) -> int | None:
    if birth is None:
        return None
    d = when.astimezone(LOCAL_TZ).date()
    return d.year - birth.year - ((d.month, d.day) < (birth.month, birth.day))


def build_adt(event: str, *, hospital: str, visit: str = "", patient_id: str = "", name: str = "", sex: str = "U",
              birth: date | None = None, unit: str = "", room: str = "", bed: str = "", prior_unit: str = "",
              prior_bed: str = "", patient_class: str = "I", expected_discharge: date | None = None,
              specialty: str = "", disposition: str = "", bed_status: str = "", control: str = "",
              at: datetime | None = None) -> str:
    """Monta uma mensagem HL7 v2.5. Usada pelo simulador e pelos exemplos da documentação."""
    at = (at or datetime.now(UTC)).astimezone(LOCAL_TZ)
    ts = at.strftime("%Y%m%d%H%M%S")
    control = control or hashlib.sha1(f"{event}{visit}{bed}{ts}".encode()).hexdigest()[:12]
    lines = [f"MSH|^~\\&|PRONTUARIO|{hospital}|MIRANTE|MIRANTE|{ts}||ADT^{event}^ADT_{event}|{control}|P|2.5",
             f"EVN|{event}|{ts}"]
    if event == "A20":
        code = {v: k for k, v in BED_STATUS.items() if k in "CHOU"}.get(bed_status, "U")
        lines.append(f"NPU|{unit}^{room}^{bed}^{hospital}|{code}")
        return "\r".join(lines) + "\r"
    given, family = (name.split(" ", 1) + [""])[:2] if name else ("", "")
    disp = {v: k for k, v in DISPOSITION.items() if len(k) == 2}.get(disposition, "")
    lines.append(f"PID|1||{patient_id}^^^{hospital}^MR||{family}^{given}||"
                 f"{birth.strftime('%Y%m%d') if birth else ''}|{sex}")
    pv1 = [""] * 46
    pv1[0], pv1[1], pv1[2] = "PV1", "1", patient_class
    pv1[3] = f"{unit}^{room}^{bed}^{hospital}" if unit else ""
    pv1[6] = f"{prior_unit}^^{prior_bed}" if prior_unit else ""
    pv1[10] = specialty
    pv1[19] = visit
    pv1[36] = disp
    lines.append("|".join(pv1).rstrip("|"))
    if expected_discharge:
        pv2 = [""] * 10
        pv2[0], pv2[9] = "PV2", expected_discharge.strftime("%Y%m%d")
        lines.append("|".join(pv2))
    return "\r".join(lines) + "\r"
