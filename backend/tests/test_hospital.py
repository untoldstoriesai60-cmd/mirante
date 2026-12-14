"""Produto Saúde: integração HL7/FHIR, censo, alocação, regulação, altas, centro cirúrgico, escala, rede e LGPD."""

import math
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import select, update

from app.auth import User, current_user
from app.hospital_models import (
    BedRequest,
    Encounter,
    HospitalAction,
    HospitalBed,
    HospitalEvent,
    HospitalUnit,
    StaffShift,
    SurgeryCase,
    SurgerySession,
)
from app.main import app
from app.platform_models import Checkpoint, PersonalDataAccess
from app.services import hl7
from app.services import hospital as H
from app.services import hospital_demo as demo
from app.services import hospital_plan as P


def _structure(db, code="TST-1", mode="integrado", params=None):
    return H.save_structure(db, {"codigo": code, "nome": f"Hospital de teste {code}", "modo": mode,
                                 "parametros": params or {}}, [
        {"codigo": "PS", "nome": "Pronto-socorro", "tipo": "ps"},
        {"codigo": "ENF", "nome": "Enfermaria", "tipo": "enfermaria", "especialidade": "Clínica Médica"},
        {"codigo": "PED", "nome": "Pediatria", "tipo": "pediatria"},
        {"codigo": "UTI", "nome": "UTI", "tipo": "uti"},
    ], [
        {"unidade": "PS", "codigo": "PS-01"}, {"unidade": "PS", "codigo": "PS-02"},
        {"unidade": "ENF", "codigo": "101A", "quarto": "101"}, {"unidade": "ENF", "codigo": "101B", "quarto": "101"},
        {"unidade": "ENF", "codigo": "102A", "quarto": "102", "isolamento": True},
        {"unidade": "PED", "codigo": "P1", "quarto": "P"},
        {"unidade": "UTI", "codigo": "U1", "quarto": "U1"}, {"unidade": "UTI", "codigo": "U2", "quarto": "U2"},
    ])


def _send(db, code, event, **kw):
    raw = hl7.build_adt(event, hospital=code, **kw)
    return H.apply_adt(db, hl7.parse_adt(raw, code))


def _close_checkpoints(db, username="local"):
    db.execute(update(Checkpoint).where(Checkpoint.username == username, Checkpoint.marking == "DADOS_SAUDE")
               .values(revoked=True))
    db.commit()


def _open_checkpoint(client):
    r = client.post("/api/governanca/checkpoints", json={
        "marking": "DADOS_SAUDE", "purpose": "tutela_saude", "legal_basis": "lgpd_11_ii_f",
        "justification": "Gestão de leitos no plantão do NIR", "hours": 2})
    assert r.status_code == 201, r.text


class Api:
    """Cliente que fala com o hospital de demonstração (outros testes cadastram hospitais reais)."""

    def __init__(self, client):
        self.client = client

    def _call(self, method, path, **kw):
        params = dict(kw.pop("params", {}) or {})
        params.setdefault("hospital", demo.CODE)
        return getattr(self.client, method)(path, params=params, **kw)

    def get(self, path, **kw):
        return self._call("get", path, **kw)

    def post(self, path, **kw):
        return self._call("post", path, **kw)

    def patch(self, path, **kw):
        return self._call("patch", path, **kw)


@pytest.fixture
def api(client, db):
    r = client.post("/api/hospital/demo")
    assert r.status_code == 201, r.text
    assert r.json()["errors"] == []
    _open_checkpoint(client)
    return Api(client)


# --------------------------------------------------------------------------- HL7 e FHIR
def test_hl7_build_parse_ack_and_framing():
    at = datetime(2026, 3, 10, 13, 5, tzinfo=UTC)
    raw = hl7.build_adt("A01", hospital="H1", visit="V9", patient_id="123", name="Maria Souza", sex="F",
                        birth=date(1950, 5, 2), unit="ENF", room="101", bed="101A", specialty="Clínica Médica",
                        expected_discharge=date(2026, 3, 14), control="C1", at=at)
    adt = hl7.parse_adt(raw)
    assert (adt.event, adt.hospital, adt.visit, adt.patient_id, adt.id_type) == ("A01", "H1", "V9", "123", "MR")
    assert (adt.name, adt.sex, adt.birth) == ("Maria Souza", "F", date(1950, 5, 2))
    assert (adt.unit, adt.room, adt.bed, adt.expected_discharge) == ("ENF", "101", "101A", date(2026, 3, 14))
    assert adt.at == at  # hora local de Brasília convertida para UTC
    framed = "\x0b" + raw + "\x1c\r" + "\x0b" + raw.replace("C1", "C2") + "\x1c\r"
    assert len(hl7.split_messages(framed)) == 2
    reply = hl7.ack(raw, "AE", "Leito | desconhecido")
    assert "MSA|AE|C1|Leito   desconhecido" in reply
    with pytest.raises(hl7.Hl7Error):
        hl7.parse_adt("MSH|^~\\&|X|H1|M|M|20260101||ORU^R01|1|P|2.5\rPID|1\r")
    npu = hl7.parse_adt(hl7.build_adt("A20", hospital="H1", unit="ENF", room="101", bed="101A",
                                      bed_status="higienizacao"))
    assert (npu.event, npu.bed, npu.bed_status) == ("A20", "101A", "higienizacao")


def test_fhir_bundle_becomes_adt_events(db):
    _structure(db, "TST-FHIR")
    bundle = {"resourceType": "Bundle", "type": "collection", "entry": [
        {"resource": {"resourceType": "Patient", "id": "p1", "name": [{"given": ["João"], "family": "Lima"}],
                      "gender": "male", "birthDate": "1960-01-01",
                      "identifier": [{"type": {"coding": [{"code": "MR"}]}, "value": "PR-77"}]}},
        {"resource": {"resourceType": "Location", "id": "w", "name": "ENF",
                      "physicalType": {"coding": [{"code": "wa"}]}}},
        {"resource": {"resourceType": "Location", "id": "r", "name": "101", "partOf": {"reference": "Location/w"},
                      "physicalType": {"coding": [{"code": "ro"}]}}},
        {"resource": {"resourceType": "Location", "id": "b", "name": "101A", "partOf": {"reference": "Location/r"},
                      "physicalType": {"coding": [{"code": "bd"}]}}},
        {"resource": {"resourceType": "Encounter", "id": "e1", "status": "in-progress",
                      "class": {"code": "IMP"}, "subject": {"reference": "Patient/p1"},
                      "identifier": [{"value": "AT-1"}], "location": [{"location": {"reference": "Location/b"}}],
                      "period": {"start": "2026-03-10T08:00:00-03:00"}}},
    ]}
    items = hl7.parse_fhir(bundle, "TST-FHIR")
    assert [(a.event, a.unit, a.room, a.bed, a.name, a.patient_id) for a in items] == [
        ("A01", "ENF", "101", "101A", "João Lima", "PR-77")]
    applied = H.apply_adt(db, items[0])
    assert applied.event.status == "aplicado" and applied.encounter.status == "internado"
    assert db.get(HospitalBed, "TST-FHIR:ENF:101A").status == "ocupado"


# --------------------------------------------------------------------------- censo e conciliação
def test_adt_flow_reservation_and_reconciliation(db):
    hosp = _structure(db)
    ps = _send(db, "TST-1", "A04", visit="V1", patient_id="111", name="Ana Paula Reis", sex="F",
               birth=date(1980, 1, 1), unit="PS", room="PS-01", bed="PS-01", patient_class="E")
    enc = ps.encounter
    assert enc.status == "pronto_socorro" and enc.initials == "A. R." and enc.age >= 45
    assert "Ana" not in enc.name_sealed and H.unseal(db, enc.name_sealed) == "Ana Paula Reis"
    assert enc.patient_key == H.pseudonym(db, "TST-1", "MR", "111") != H.pseudonym(db, "OUTRO", "MR", "111")

    _send(db, "TST-1", "A14", visit="V1", sex="F", unit="ENF")
    assert enc.status == "aguardando_leito" and enc.needed_kind == "enfermaria" and enc.requested_at

    options = H.suggestions(db, hosp, H.need_of(enc))
    assert options and options[0]["unit_code"] == "ENF" and options[0]["bed"] != "102A"  # isolamento por último
    action = H.reserve(db, hosp, "nir", enc, "TST-1:ENF:101A")
    assert action.status == "pendente" and action.target == "prontuario"
    assert db.get(HospitalBed, "TST-1:ENF:101A").status == "reservado"

    admitted = _send(db, "TST-1", "A01", visit="V1", sex="F", unit="ENF", room="101", bed="101A")
    assert admitted.event.status == "aplicado" and enc.status == "internado"
    assert action.status == "confirmado" and action.event_id == admitted.event.id
    assert db.get(HospitalBed, "TST-1:PS:PS-01").status == "higienizacao"

    # mensagem repetida não é aplicada duas vezes
    raw = hl7.build_adt("A08", hospital="TST-1", visit="V1", sex="F", control="DUP")
    first = H.apply_adt(db, hl7.parse_adt(raw))
    again = H.apply_adt(db, hl7.parse_adt(raw))
    assert first.event.id == again.event.id

    # leito desconhecido vira erro; atendimento desconhecido é ignorado
    bad = _send(db, "TST-1", "A02", visit="V1", unit="ENF", bed="999")
    assert bad.event.status == "erro" and "desconhecido" in bad.event.detail
    assert _send(db, "TST-1", "A08", visit="NAO-EXISTE").event.status == "ignorado"

    # o prontuário registra outro leito: a decisão fica divergente
    _send(db, "TST-1", "A04", visit="V2", patient_id="222", sex="M", unit="PS", room="PS-02", bed="PS-02")
    enc2 = db.scalar(select(Encounter).where(Encounter.hospital == "TST-1", Encounter.visit == "V2"))
    _send(db, "TST-1", "A14", visit="V2", sex="M", unit="UTI")
    act2 = H.reserve(db, hosp, "nir", enc2, "TST-1:UTI:U1")
    _send(db, "TST-1", "A01", visit="V2", sex="M", unit="UTI", room="U2", bed="U2")
    assert act2.status == "divergente" and "U2" in act2.note
    assert db.get(HospitalBed, "TST-1:UTI:U1").status == "livre"  # a reserva foi desfeita

    _send(db, "TST-1", "A03", visit="V1", sex="F", disposition="domicilio")
    assert enc.status == "alta" and enc.destination == "domicilio"
    assert db.get(HospitalBed, "TST-1:ENF:101A").status == "higienizacao"
    _send(db, "TST-1", "A20", unit="ENF", room="101", bed="101A", bed_status="livre")
    assert db.get(HospitalBed, "TST-1:ENF:101A").status == "livre"

    # decisões pendentes sem confirmação viram divergência depois do prazo
    old = H.record(db, hosp, "nir", "reservar_leito", target="prontuario", encounter=enc2.id)
    db.flush()
    old.at = H.now() - timedelta(hours=7)
    assert H.refresh_divergences(db, "TST-1") >= 1 and old.status == "divergente"
    db.commit()


def test_placement_rules(db):
    hosp = _structure(db, "TST-RULES")
    _send(db, "TST-RULES", "A01", visit="M1", patient_id="1", sex="M", birth=date(1970, 1, 1), unit="ENF",
          room="101", bed="101A")
    child = {"kind": "enfermaria", "age": 5, "sex": "F", "isolation": False, "specialty": ""}
    woman = {"kind": "enfermaria", "age": 40, "sex": "F", "isolation": False, "specialty": ""}
    man = {"kind": "enfermaria", "age": 40, "sex": "M", "isolation": True, "specialty": "Clínica Médica"}
    unit = db.get(HospitalUnit, "TST-RULES:ENF")
    bed_b = db.get(HospitalBed, "TST-RULES:ENF:101B")
    assert any("menor de 18" in b for b in H.check_fit(db, child, bed_b, unit)[1])
    assert any("outro sexo" in b for b in H.check_fit(db, woman, bed_b, unit)[1])
    assert any("isolamento" in b for b in H.check_fit(db, man, bed_b, unit)[1])
    assert [s["bed"] for s in H.suggestions(db, hosp, man)] == ["102A"]
    assert {s["bed"] for s in H.suggestions(db, hosp, {**child, "kind": "pediatria"})} == {"P1"}
    enc = db.scalar(select(Encounter).where(Encounter.hospital == "TST-RULES", Encounter.visit == "M1"))
    _send(db, "TST-RULES", "A04", visit="F1", patient_id="2", sex="F", unit="PS", room="PS-01", bed="PS-01")
    fem = db.scalar(select(Encounter).where(Encounter.hospital == "TST-RULES", Encounter.visit == "F1"))
    fem.needed_kind, fem.status = "enfermaria", "aguardando_leito"
    with pytest.raises(HTTPException) as exc:
        H.reserve(db, hosp, "nir", fem, "TST-RULES:ENF:101B")
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        H.reserve(db, hosp, "nir", fem, "TST-RULES:ENF:101B", force=True, note="curta")
    assert exc.value.status_code == 422
    action = H.reserve(db, hosp, "nir", fem, "TST-RULES:ENF:101B", force=True,
                       note="Único leito disponível, quarto será dividido com biombo")
    assert action.detail["justificativa"].startswith("Único leito")
    assert enc.status == "internado"
    db.commit()


def test_manual_mode_registers_moves_without_pending(db):
    hosp = _structure(db, "TST-MAN", mode="manual")
    enc = H.manual_event(db, hosp, "nir", "A04", visit="X1", unit="PS", bed="PS-01", name="Carlos Lima", sex="M",
                         age=60)
    assert enc.status == "pronto_socorro" and enc.age == 60 and enc.source == "manual"
    enc = H.manual_event(db, hosp, "nir", "A14", visit="X1", unit="ENF", needed_kind="enfermaria")
    action = H.reserve(db, hosp, "nir", enc, "TST-MAN:ENF:101A")
    assert action.status == "registrado" and enc.status == "internado"
    assert db.get(HospitalBed, "TST-MAN:ENF:101A").status == "ocupado"
    integrated = _structure(db, "TST-INT")
    with pytest.raises(HTTPException) as exc:
        H.manual_event(db, integrated, "nir", "A04", visit="Y1", unit="PS")
    assert exc.value.status_code == 409
    db.commit()


# --------------------------------------------------------------------------- regras de dimensionamento e PS
def test_staffing_follows_cofen_parecer_1_2024(db):
    hosp = _structure(db, "TST-COFEN")
    ward = db.get(HospitalUnit, "TST-COFEN:ENF")
    icu = db.get(HospitalUnit, "TST-COFEN:UTI")
    make = lambda level, age=50: Encounter(care_level=level, age=age, status="internado")  # noqa: E731
    need = P.staffing_need(db, hosp, ward, [make("intermediario") for _ in range(10)])
    assert (need["hours"], need["total"], need["nurses"], need["techs"]) == (60, 3, 1, 2)
    need = P.staffing_need(db, hosp, icu, [make("intensivo") for _ in range(10)])
    assert (need["hours"], need["total"], need["nurses"]) == (180, 8, 5)  # 52% de enfermeiros
    assert need["headcount"] == math.ceil(180 * 7 / 36 * 1.15)
    mixed = P.staffing_need(db, hosp, ward, [make("minimo") for _ in range(4)] + [make("alta_dependencia")] * 3)
    assert mixed["dominant"] == "alta_dependencia" and mixed["nurse_share"] == 0.36  # categoria de maior carga
    kid = P.staffing_need(db, hosp, ward, [make("minimo", age=3)])
    assert kid["by_level"] == {"intermediario": 1}  # criança menor de 6 anos: no mínimo intermediário
    ps = P.staffing_need(db, hosp, db.get(HospitalUnit, "TST-COFEN:PS"))
    assert ps["total"] is None and "especial" in ps["method"]

    day = H.today()
    nurse = StaffShift(hospital="TST-COFEN", unit_id=ward.id, home_unit_id=ward.id, day=day, shift="D",
                       role="enfermeiro", name="Fulana")
    db.add(nurse)
    db.flush()
    with pytest.raises(HTTPException) as exc:
        P.move_shift(db, hosp, "coord", nurse, icu.id)
    assert exc.value.status_code == 409  # UTI só recebe quem é de UTI ou semi
    db.rollback()


def test_nedocs_formula(db):
    hosp = _structure(db, "TST-NED", params={"ventiladores_ps": 1, "horas_ultimo_leito_ps": 1})
    for i in (1, 2):
        _send(db, "TST-NED", "A04", visit=f"N{i}", patient_id=str(i), unit="PS", bed=f"PS-0{i}", room=f"PS-0{i}")
    _send(db, "TST-NED", "A14", visit="N1", unit="ENF", at=H.now() - timedelta(hours=10))
    res = P.nedocs(db, hosp)
    beds = 6  # enfermaria 3 + pediatria 1 + UTI 2
    expected = -20 + 85.8 * 2 / 2 + 600 * 1 / beds + 13.4 * 1 + 0.93 * 10 + 5.64 * 1
    assert res["available"] and abs(res["score"] - round(expected, 1)) < 0.2
    assert (res["level"], res["label"]) == (6, "Perigosamente superlotado")
    assert res["inputs"]["boarders"]["value"] == 1 and res["parts"]["internacoes"] == 100.0
    _send(db, "TST-NED", "A04", visit="N3", patient_id="3", unit="PS")  # no corredor, sem leito
    assert P.nedocs(db, hosp)["score"] == 200.0  # a escala vai até 200
    db.commit()


def test_forecast_explains_supply_and_demand(db):
    hosp = _structure(db, "TST-FC")
    _send(db, "TST-FC", "A01", visit="F1", patient_id="1", sex="M", unit="ENF", room="101", bed="101A")
    _send(db, "TST-FC", "A01", visit="F2", patient_id="2", sex="M", unit="ENF", room="101", bed="101B",
          expected_discharge=H.today())
    first = db.scalar(select(Encounter).where(Encounter.hospital == "TST-FC", Encounter.visit == "F1"))
    first.ready_since = H.now()
    _send(db, "TST-FC", "A04", visit="F3", patient_id="3", unit="PS", room="PS-01", bed="PS-01")
    _send(db, "TST-FC", "A14", visit="F3", unit="ENF")
    fc = P.forecast(db, hosp, 24)
    ward = next(k for k in fc["kinds"] if k["kind"] == "enfermaria")
    assert ward["free"] == 1 and ward["discharges_ready"] == 1 and ward["discharges_expected"] == 1
    assert ward["expected_discharges"] == 1.4 and ward["waiting"] == 1
    assert ward["supply"] == 2.4 and ward["demand"] == round(1 + ward["unplanned"], 1)
    assert "altas" in fc["method"]
    db.commit()


# --------------------------------------------------------------------------- API, checkpoint e registro de acesso
def test_api_requires_clearance_checkpoint_and_logs_access(client, db, api):
    assert api.get("/api/hospital/central").status_code == 200
    _close_checkpoints(db)
    r = api.get("/api/hospital/leitos")
    assert r.status_code == 428
    detail = r.json()["detail"]
    assert detail["checkpoint"] == "DADOS_SAUDE"
    assert set(detail["purposes"]) == {"tutela_saude", "atendimento_titular", "processo"}
    assert set(detail["legal_bases"]) == {"lgpd_11_ii_f", "lgpd_11_ii_a", "lgpd_11_ii_e"}
    bad = api.post("/api/governanca/checkpoints", json={
        "marking": "DADOS_SAUDE", "purpose": "controle_externo", "legal_basis": "lgpd_11_ii_f",
        "justification": "Auditoria de contratos da secretaria"})
    assert bad.status_code == 422
    bad = api.post("/api/governanca/checkpoints", json={
        "marking": "DADOS_SAUDE", "purpose": "tutela_saude", "legal_basis": "lgpd_7_vii",
        "justification": "Gestão de leitos no plantão do NIR"})
    assert bad.status_code == 422  # dado sensível: só bases do art. 11
    _open_checkpoint(client)
    assert api.get("/api/hospital/leitos").status_code == 200
    assert api.get("/api/hospital/leitos").status_code == 200
    logs = db.scalars(select(PersonalDataAccess).where(
        PersonalDataAccess.entity_id == f"hospital:{demo.CODE}:leitos")).all()
    assert len(logs) == 1  # leituras repetidas da mesma tela entram uma vez a cada 15 minutos

    patient = next(p for p in api.get("/api/hospital/aguardando").json()["patients"])
    assert "name" not in patient and patient["initials"]
    ident = api.post(f"/api/hospital/internacoes/{patient['id']}/identificacao",
                        json={"motivo": "Confirmar identidade antes da transferência"})
    assert ident.status_code == 200 and len(ident.json()["name"].split()) >= 2
    log = db.scalar(select(PersonalDataAccess).where(PersonalDataAccess.action == "identificar"))
    assert log is not None and "transferência" in log.detail

    try:
        app.dependency_overrides[current_user] = lambda: User("bia", ["analyst"])
        assert api.get("/api/hospital/central").status_code == 403
        assert api.get("/api/saude-rede").status_code == 200  # rede: só agregados
    finally:
        app.dependency_overrides.clear()


def test_demo_central_alerts_and_simulation(client, api):
    data = api.get("/api/hospital/central").json()
    kinds = {a["kind"] for a in data["alerts"]}
    assert {"ps_24h", "regulacao", "nedocs", "divergencia", "escala"} <= kinds
    assert data["kpis"]["waiting"] >= 5 and 0.7 < data["kpis"]["occupancy"] < 1
    assert data["nedocs"]["available"] and data["nedocs"]["score"] > 100
    before = api.get("/api/hospital/eventos").json()["last_24h"]["total"]
    r = api.post("/api/hospital/demo/avancar", json={"minutos": 60})
    assert r.status_code == 200 and r.json()["messages"]
    assert all(m["status"] != "erro" for m in r.json()["messages"])
    assert api.get("/api/hospital/eventos").json()["last_24h"]["total"] > before


def test_discharge_plan_tasks_and_lounge(client, db, api):
    board = api.get("/api/hospital/altas").json()
    assert board["patients"] and board["teams"]
    target = next(p for p in api.get("/api/hospital/leitos").json()["units"][1]["beds"]
                  if p["patient"] and not p["patient"]["ready"])["patient"]
    r = api.patch(f"/api/hospital/internacoes/{target['id']}", json={"sala_de_alta": True,
                                                                     "version": target["version"]})
    assert r.status_code == 409  # precisa estar apto antes
    r = api.patch(f"/api/hospital/internacoes/{target['id']}", json={"apto_alta": True, "destino": "domicilio",
                                                                     "version": target["version"]})
    assert r.status_code == 200
    stale = api.patch(f"/api/hospital/internacoes/{target['id']}", json={"apto_alta": False,
                                                                         "version": target["version"]})
    assert stale.status_code == 409
    task = api.post(f"/api/hospital/internacoes/{target['id']}/pendencias", json={
        "tipo": "transporte", "equipe": "transporte", "descricao": "Ambulância para o domicílio"}).json()
    detail = api.get(f"/api/hospital/internacoes/{target['id']}").json()
    assert detail["open_tasks"] == 1 and detail["lounge_ready"]  # transporte pode esperar na sala de alta
    assert api.patch(f"/api/hospital/internacoes/{target['id']}", json={"sala_de_alta": True}).status_code == 200
    enc = db.get(Encounter, target["id"])
    unit, bed = enc.unit_id.split(":")[1], db.get(HospitalBed, enc.bed_id)
    _send(db, demo.CODE, "A03", visit=enc.visit, unit=unit, bed=bed.code, disposition="domicilio")
    db.commit()
    assert api.get(f"/api/hospital/internacoes/{target['id']}").json()["tasks"][0]["status"] == "cancelada"
    assert task["lounge_ok"]


def test_regulation_request_accept_and_arrival(client, db, api):
    req = next(r for r in api.get("/api/hospital/aguardando").json()["requests"] if r["needed_kind"] == "pediatria")
    refuse = api.post(f"/api/hospital/solicitacoes/{req['id']}/decidir", json={"aceitar": False, "motivo": "não"})
    assert refuse.status_code == 422
    options = api.get("/api/hospital/sugestoes", params={"pedido": req["id"]}).json()["suggestions"]
    bed = next(o for o in options if o["status"] == "livre")
    ok = api.post(f"/api/hospital/solicitacoes/{req['id']}/decidir", json={"aceitar": True, "leito": bed["bed_id"]})
    assert ok.status_code == 200 and ok.json()["status"] == "aceito"
    assert db.get(HospitalBed, bed["bed_id"]).status == "reservado"
    action = db.scalar(select(HospitalAction).where(HospitalAction.request_id == req["id"]))
    assert action.target == "central_regulacao" and action.status == "pendente"
    assert api.post(f"/api/hospital/solicitacoes/{req['id']}/chegada",
                       json={"atendimento": "R1"}).status_code == 409  # integrado: chega pelo prontuário
    bed_row = db.get(HospitalBed, bed["bed_id"])
    _send(db, demo.CODE, "A01", visit="REG-NOVO-1", patient_id="777", sex="M", birth=date(2022, 1, 1),
          unit=bed["unit_code"], room=bed_row.room, bed=bed_row.code)
    db.commit()
    db.expire_all()
    request = db.get(BedRequest, req["id"])
    assert request.status == "internado"
    assert db.get(Encounter, request.encounter_id).origin == "regulacao"


def test_surgery_queue_suggestions_and_change_log(client, db, api):
    queue = api.get("/api/hospital/cirurgias/fila").json()
    assert queue["total"] > 50 and queue["breached"] > 0
    sessions = api.get("/api/hospital/cirurgias/salas", params={"dias": 42}).json()
    assert any(s["flag"] for s in sessions["sessions"])  # revisão 6-4-2
    target = next(s for s in sessions["sessions"] if s["free_minutes"] >= 120 and s["days_ahead"] > 3)
    sug = api.get(f"/api/hospital/cirurgias/salas/{target['id']}/sugestoes").json()
    assert all(c["preop"] == "apto" and c["specialty"] == target["specialty"] for c in sug["suggested"])
    used = sum(c["minutes"] for c in sug["suggested"]) + 30 * len(sug["suggested"])
    assert used <= target["free_minutes"] + 30
    priorities = [(c["priority"], -c["breach_ratio"]) for c in sug["suggested"]]
    assert priorities == sorted(priorities)
    if sug["suggested"]:
        ids = [c["id"] for c in sug["suggested"]]
        assert api.post(f"/api/hospital/cirurgias/salas/{target['id']}/agendar",
                           json={"casos": ids}).status_code == 200
        assert db.get(SurgeryCase, ids[0]).status == "agendado"
        log = db.scalar(select(HospitalAction).where(HospitalAction.case_id == ids[0],
                                                     HospitalAction.kind == "cirurgia_agendada"))
        assert log.target == "agenda_cirurgica" and log.status == "pendente"
        checked = api.post(f"/api/hospital/acoes/{log.id}/conferir", json={"situacao": "confirmado"})
        assert checked.status_code == 200 and checked.json()["status"] == "confirmado"
    waiting = next(c for c in queue["cases"] if c["status"] == "aguardando")
    assert api.post(f"/api/hospital/cirurgias/casos/{waiting['id']}/validar",
                       json={"retirar": True}).status_code == 422
    ok = api.post(f"/api/hospital/cirurgias/casos/{waiting['id']}/validar",
                     json={"retirar": True, "motivo": "Operado em outro serviço"})
    assert ok.status_code == 200 and ok.json()["status"] == "retirado"
    log = db.scalar(select(HospitalAction).where(HospitalAction.case_id == waiting["id"]))
    assert log.target == "lista_espera"  # vai para o registro de mudanças da equipe de qualidade de dados


def test_roster_float_suggestions(client, api):
    roster = api.get("/api/hospital/escala").json()
    current = [(u["code"], c) for u in roster["units"] for c in u["cells"] if c["current"]]
    assert any(code == "CM-B" and c["total_gap"] < 0 for code, c in current)
    day, shift = roster["current"]["day"], roster["current"]["shift"]
    staff = api.get("/api/hospital/escala/plantao", params={"dia": day, "turno": shift}).json()
    move = next(m for m in staff["moves"] if m["to_unit"] == "Clínica médica B")
    r = api.post(f"/api/hospital/escala/{move['shift_id']}/remanejar", json={"unidade": move["to_unit_id"]})
    assert r.status_code == 200 and r.json()["unit_id"] == move["to_unit_id"]


def test_roster_keeps_current_night_shift_after_midnight(client, api, monkeypatch):
    # Às 2h de Brasília o turno em curso ainda é a noite de ontem: ele precisa aparecer na escala.
    local = datetime.now(hl7.LOCAL_TZ).replace(hour=2, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(H, "now", lambda: local.astimezone(UTC))
    day, shift = P.shift_now()
    assert (day, shift) == (local.date() - timedelta(days=1), "N")
    roster = api.get("/api/hospital/escala").json()
    assert roster["current"] == {"day": day.isoformat(), "shift": "N"}
    for unit in roster["units"]:
        assert sum(1 for c in unit["cells"] if c["current"]) == 1


def test_hl7_endpoint_returns_ack_per_message(client, api):
    beds = api.get("/api/hospital/leitos").json()["units"]
    free = next(b for u in beds if u["kind"] == "enfermaria" for b in u["beds"] if b["status"] == "livre")
    msg1 = hl7.build_adt("A01", hospital=demo.CODE, visit="API-1", patient_id="9001", sex="F",
                         unit=free["id"].split(":")[1], room=free["room"], bed=free["code"], control="API1")
    msg2 = hl7.build_adt("A02", hospital=demo.CODE, visit="API-1", unit="NAO", bed="X", control="API2")
    r = api.post("/api/hospital/hl7", content="\x0b" + msg1 + "\x1c\r\x0b" + msg2 + "\x1c\r",
                    headers={"Content-Type": "text/plain"})
    assert r.status_code == 200
    assert "MSA|AA|API1" in r.text and "MSA|AE|API2" in r.text
    events = api.get("/api/hospital/eventos", params={"situacao": "erro"}).json()["events"]
    assert any(e["message_id"] == "API2" for e in events)


def test_network_only_aggregates(client, db, api):
    net = api.get("/api/saude-rede").json()
    assert len(net["hospitals"]) >= 4 and net["totals"]["enfermaria"]["total"] > 0
    small = api.post("/api/saude-rede/boletins", json={
        "hospital": "TST-REDE", "name": "Hospital pequeno", "kinds": {"uti": {"total": 5, "occupied": 5}},
        "waiting": {"uti": 2}})
    assert small.status_code == 201
    row = next(h for h in api.get("/api/saude-rede").json()["hospitals"] if h["hospital"] == "TST-REDE")
    assert row["waiting"] == {"uti": "<5"}
    leak = api.post("/api/saude-rede/boletins", json={"hospital": "X", "name": "X", "kinds": {},
                                                         "pacientes": [{"nome": "Fulano"}]})
    assert leak.status_code == 422
    own = api.post("/api/saude-rede/publicar").json()
    assert "patients" not in own and own["kinds"]["uti"]["total"] == 10


def test_subject_report_and_retention(client, db):
    hosp = _structure(db, "TST-LGPD")
    _send(db, "TST-LGPD", "A01", visit="L1", patient_id="CNS-1", name="Rita Alves", sex="F", unit="ENF",
          room="101", bed="101A", at=H.now() - timedelta(days=200))
    _send(db, "TST-LGPD", "A03", visit="L1", at=H.now() - timedelta(days=190))
    db.commit()
    _open_checkpoint(client)
    r = client.post("/api/hospital/titular", params={"hospital": "TST-LGPD"},
                    json={"tipo": "MR", "identificador": "CNS-1"})
    assert r.status_code == 200 and r.json()["encounters"][0]["name_stored"]
    assert client.post("/api/hospital/retencao", params={"hospital": "TST-LGPD"},
                       json={"dias": 180}).json()["names_removed"] == 1
    db.expire_all()
    enc = db.scalar(select(Encounter).where(Encounter.hospital == hosp.code, Encounter.visit == "L1"))
    assert enc.name_sealed == "" and enc.initials == ""


def test_edition_without_health_blocks_hospital_api(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "edicao", "defesa")
    r = client.get("/api/hospital/central")
    assert r.status_code == 403 and "Operação hospitalar" in r.json()["detail"]
    assert client.get("/api/saude-rede").status_code == 403
    monkeypatch.setattr(get_settings(), "edicao", "hospitais")
    assert client.get("/api/instalacao").json()["produtos"] == ["nucleo", "ia", "infra", "saude"]


def test_demo_counts_are_consistent(db, api):
    beds = db.scalars(select(HospitalBed).where(HospitalBed.hospital == demo.CODE)).all()
    occupied = {b.encounter_id for b in beds if b.status == "ocupado"}
    encs = {e.id for e in db.scalars(select(Encounter).where(Encounter.hospital == demo.CODE,
                                                              Encounter.bed_id.is_not(None),
                                                              Encounter.status.in_(("internado", "pronto_socorro",
                                                                                    "aguardando_leito"))))}
    assert occupied <= encs
    assert db.scalar(select(SurgerySession.id).where(SurgerySession.hospital == demo.CODE)) is not None
    assert not db.scalars(select(HospitalEvent).where(HospitalEvent.hospital == demo.CODE,
                                                      HospitalEvent.status == "erro",
                                                      HospitalEvent.simulated.is_(True))).all()
