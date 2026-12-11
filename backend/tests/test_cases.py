import time
from datetime import UTC, datetime, timedelta

import httpx
import respx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app import db as database
from app.auth import User, current_user
from app.db import SessionLocal, init_db
from app.main import app
from app.models import (
    Entity,
    EntityType,
    Event,
    Incident,
    IngestionRun,
    Project,
    QueueState,
    SourceRecord,
    utcnow,
)
from app.services import ingest


def project(client, **params):
    result = client.post("/api/projects", json=params)
    assert result.status_code == 201, result.text
    return result.json()["id"]


def test_access_and_decisions(client, db):
    before = db.scalar(select(func.count()).select_from(Event))
    pid = project(client, name="Simulação privada", demo=True)
    other = project(client, name="Outra equipe", demo=True)
    assert db.scalar(select(func.count()).select_from(Event)) == before
    root = f"/api/projects/{pid}"
    case = client.get(root + "/cases").json()[0]
    path = f"/api/cases/{case['id']}"
    assert case["count"] == 3
    assert client.put(root + "/members", json={"username": "ana", "role": "viewer"}).is_success
    assert client.put(f"/api/projects/{other}/members", json={"username": "bia", "role": "analyst"}).is_success
    action = {"action": "claim", "version": case["version"]}
    try:
        app.dependency_overrides[current_user] = lambda: User("bia", ["analyst"])
        assert [p["id"] for p in client.get("/api/projects").json()["projects"]] == [other]
        for url in [root + "/cases", path, path + "/export", f"/api/search?q=monte&project_id={pid}"]:
            assert client.get(url).status_code == 404
        assert client.post(path + "/actions", json=action).status_code == 404
        assert client.post("/api/ai/chat", json={"question": "Resumo", "case_id": case["id"]}).status_code == 404
        hits = client.get("/api/search?q=monte").json()["cases"]
        assert [row["project_id"] for row in hits] == [other]
        app.dependency_overrides[current_user] = lambda: User("ana", ["analyst"])
        assert client.get(path).json()["can_edit"] is False
        assert client.post(path + "/actions", json=action).status_code == 403
        assert client.put(root + "/members", json={"username": "ana", "role": "analyst"}).status_code == 403
        app.dependency_overrides.clear()
        assert client.put(root + "/members", json={"username": "ana", "role": "analyst"}).is_success
        app.dependency_overrides[current_user] = lambda: User("ana", ["viewer"])
        assert client.post(path + "/actions", json=action).status_code == 403
        app.dependency_overrides[current_user] = lambda: User("ana", ["analyst"])
        claimed = client.post(path + "/actions", json=action).json()
        assert claimed["assignee"] == "ana" and claimed["status"] == "investigating"
        assert client.post(path + "/actions", json=action).status_code == 409
        message = {"action": "comment", "note": "Verifiquei os focos", "version": claimed["version"]}
        commented = client.post(path + "/actions", json=message).json()
        with respx.mock:
            respx.post("http://ollama.test/api/chat").mock(side_effect=httpx.ConnectError("offline"))
            response = client.post("/api/ai/chat", json={"case_id": case["id"], "question": "Resuma"})
            assert "Simulação" in response.text and "Verifiquei os focos" in response.text
            assert "Modelo indisponível" in response.text and path.removeprefix("/api") in response.text
        decision = {"action": "dismiss", "version": commented["version"], "note": " "}
        assert client.post(path + "/actions", json=decision).status_code == 422
        decision["note"] = "Exercício concluído"
        assert client.post(path + "/actions", json=decision).json()["status"] == "dismissed"
        archive = client.get(path + "/export").json()
        assert [row["action"] for row in archive["history"]] == ["create", "claim", "comment", "dismiss"]
        assert client.post(path + "/actions", json={**message, "version": archive["version"]}).status_code == 409
        app.dependency_overrides.clear()
        assert client.delete(root + "/members/ana").is_success
        app.dependency_overrides[current_user] = lambda: User("ana", ["analyst"])
        assert client.get(path + "/export").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_pipeline_atomicity(client, db):
    before = db.scalar(select(func.count()).select_from(IngestionRun))
    response = client.post("/api/pipelines/run", json={"connectors": ["inpe_queimadas", "datasus"]})
    assert response.status_code == 400
    assert db.scalar(select(func.count()).select_from(IngestionRun)) == before


@respx.mock
def test_queue_recovery_and_lineage(client, db):
    inpe = "inpe_queimadas"
    day = "2024-09-10"
    pid = project(client, name="Histórico PA", uf="PA", reference_date=day)
    other = project(client, name="Histórico SP", uf="SP", reference_date=day)
    cases = f"/api/projects/{pid}/cases"
    params = {"data_fim": day, "dias": 1}
    response = client.post(f"/api/connectors/{inpe}/run", json={"params": params})
    assert response.status_code == 202
    rid = response.json()["id"]
    assert ingest.start_run(db, inpe, params, "teste").id == rid
    assert ingest.claim()[0] == rid
    assert ingest.claim() is None
    with SessionLocal() as expired:
        expired.get(QueueState, 1).expires_at = utcnow() - timedelta(seconds=1)
        expired.commit()
    header = "id,lat,lon,data_hora_gmt,estado,municipio,frp\n"
    row = f"hist-1,-3.20,-51.70,{day} 10:00:00,PARÁ,ALTAMIRA,100\n"
    route = respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*20240910.csv")
    route.mock(return_value=httpx.Response(200, text=header + row + row))
    assert ingest.execute_run()
    run = client.get(f"/api/ingest/runs/{rid}").json()
    assert run["status"] == "success" and "Retomada" in run["message"]
    assert run["stats"]["focos"] == 1
    assert not ingest.execute_run(rid)
    case = client.get(cases).json()[0]
    path = f"/api/cases/{case['id']}"
    assert client.get(f"/api/projects/{other}/cases").json() == []
    evidence = client.get(path).json()["evidence"]
    fire = evidence["evidencias"]["focos"][0]
    assert fire["origin"]["run_id"] == rid and fire["origin"]["original_id"] == "hist-1"
    assert "20240910.csv" in fire["origin"]["url"] and fire["origin"]["fact_date"].startswith(day)
    records = f"/api/ingest/runs/{rid}/records"
    batch = client.get(records, params={"kind": "event"}).json()
    assert batch["next"] is None and batch["counts"]["event"] == 1
    assert batch["items"][0]["original_id"] == "hist-1"
    assert batch["items"][0]["snapshot"]["magnitude"] == 100
    assert all(check["ok"] for check in batch["checks"])
    first = client.get(records, params={"limit": 1}).json()
    rest = client.get(records, params={"after": first["next"]}).json()
    assert len(rest["items"]) == sum(first["counts"].values()) - 1
    assert all(item["id"] > first["next"] for item in rest["items"])
    assert client.get(records, params={"kind": "case"}).status_code == 422
    assert client.get(records, params={"limit": -1}).status_code == 422
    assert client.get("/api/ingest/runs/999999/records").status_code == 404
    assert fire["dist_km"] > 0
    route.mock(return_value=httpx.Response(200, text=header + row + row.replace("hist-1", "hist-2")))
    ingest.start_run(db, inpe, params, "teste")
    assert ingest.execute_run()
    amended = client.get(path).json()
    assert amended["count"] == 2 and amended["history"][-1]["previous_evidence"] == evidence
    versions = client.get("/api/provenance", params={"kind": "observation", "key": f"inpe.focos|uf:PA|{day}"}).json()
    assert [v["snapshot"]["value"] for v in versions] == [2, 1]
    assert versions[0]["previous_value"] == 1
    decision = {"action": "close", "note": "Vistoria concluída", "version": amended["version"]}
    assert client.post(path + "/actions", json=decision).is_success
    ingest.start_run(db, inpe, params, "teste")
    assert ingest.execute_run()
    assert [r["status"] for r in client.get(cases).json()] == ["closed"]
    init_db()
    assert client.get(path).json()["status"] == "closed"
    assert db.scalar(select(func.count()).select_from(Project).where(Project.name == "Brasil")) == 1


@respx.mock
def test_aneel_origin_and_merge(client, db):
    plant = {"SigUFPrincipal": "PA", "CodCEG": "TEST-PA", "MdaPotenciaOutorgadaKw": "11233000",
             "NumCoordNEmpreendimento": "-3,126", "NumCoordEEmpreendimento": "-51,775",
             "NomEmpreendimento": "UHE Belo Monte", "DatGeracaoConjuntoDados": "2024-09-10"}
    respx.get(url__regex=r"https://dadosabertos\.aneel\.gov\.br/.*").mock(
        return_value=httpx.Response(200, json={"result": {"records": [plant]}}))
    for _ in range(2):
        run = ingest.start_run(db, "aneel_usinas", {"tipos": "UHE"}, "teste")
        assert ingest.execute_run(run.id)
    versions = client.get("/api/provenance", params={"kind": "entity", "key": "usina:belo_monte"}).json()
    assert len(versions) == 2 and versions[0]["original_id"] == "TEST-PA"
    assert versions[0]["run_id"] == run.id and "datastore_search" in versions[0]["url"]
    assert versions[0]["fact_date"] == "2024-09-10"


@respx.mock
def test_failed_batch_rolls_back_and_does_not_mark_source_fresh(client, db):
    before = ingest.freshness(db, "inpe_queimadas")
    now = datetime.now(UTC)
    data = f"id,lat,lon,data_hora_gmt\nrollback,-3,-51,{now:%Y-%m-%d} 10:00:00\ninvalid,-3,-51,broken\n"
    respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*").mock(
        return_value=httpx.Response(200, text=data))
    run = ingest.start_run(db, "inpe_queimadas", {"dias": 1}, "teste")
    assert ingest.execute_run(run.id)
    assert client.get(f"/api/ingest/runs/{run.id}").json()["status"] == "error"
    assert db.get(Event, "inpe:rollback") is None
    assert db.scalar(select(SourceRecord).where(SourceRecord.run_id == run.id)) is None
    assert ingest.freshness(db, "inpe_queimadas") == before


@respx.mock
def test_historical_workflow_with_worker(client):
    pid = project(client, name="Recorte da semana", uf="PA", reference_date="2024-09-17")
    plant = {"SigUFPrincipal": "PA", "CodCEG": "TEST-PA", "MdaPotenciaOutorgadaKw": "11233000",
             "NumCoordNEmpreendimento": "-3,126", "NumCoordEEmpreendimento": "-51,775",
             "NomEmpreendimento": "UHE Belo Monte", "DatGeracaoConjuntoDados": "2024-09-17"}

    def plants(request):
        records = [plant] if "UHE" in request.url.params["filters"] else []
        return httpx.Response(200, json={"result": {"records": records}})

    def csv(request):
        day = datetime.strptime(request.url.path[-12:-4], "%Y%m%d").date()
        return httpx.Response(200, text="id,lat,lon,data_hora_gmt,estado,frp\n"
                             f"replay-{day},-3.20,-51.70,{day} 10:00:00,PARÁ,123\n")

    respx.get(url__regex=r"https://dadosabertos\.aneel\.gov\.br/.*").mock(side_effect=plants)
    respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*").mock(side_effect=csv)
    root = f"/api/projects/{pid}"
    runs = client.post(root + "/collect").json()["runs"]
    assert client.post(root + "/collect").json()["runs"] == runs
    with ingest.worker(True):
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            status = [client.get(f"/api/ingest/runs/{rid}").json()["status"] for rid in runs]
            if all(s not in ingest.ACTIVE for s in status):
                break
            time.sleep(0.1)
        assert status == ["success", "success"]
    case = client.get(root + "/cases").json()[0]
    item = client.get(f"/api/cases/{case['id']}").json()
    assert item["count"] == 7
    assert item["evidence"]["origin"]["run_id"] == runs[0]
    assert all(fire["origin"]["run_id"] == runs[1] for fire in item["evidence"]["evidencias"]["focos"])
    projects = client.get("/api/projects").json()
    assert next(p for p in projects["projects"] if p["id"] == pid)["covered_days"] == 7
    assert projects["sources"]["inpe_queimadas"]["run_id"] != runs[1]


def test_old_database_upgrade(monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "capabilities", database.Capabilities())
    database.Base.metadata.create_all(engine, tables=[EntityType.__table__, Entity.__table__, Event.__table__])
    with Session(engine) as db:
        db.add(EntityType(key="usina", label="Usina"))
        db.add(Entity(id="usina:antiga", type_key="usina", name="Cadastro antigo", lat=-3, lon=-51,
                      properties={"uf": "PA"}))
        db.add(Event(id="inpe:antigo", kind="fire", title="Foco", source="INPE", occurred_at=utcnow(),
                     lat=-3.01, lon=-51.01))
        db.commit()
    init_db()
    init_db()
    with Session(engine) as db:
        incident = db.scalars(select(Incident)).one()
        assert incident.asset_name == "Cadastro antigo"
        assert incident.evidence["evidencias"]["focos"][0]["origin"] is None
        assert db.get(Event, "inpe:antigo") is not None


@respx.mock
def test_partial_batch_and_run_filters(client, db):
    key = "inpe_queimadas"
    params = {"data_fim": "2024-08-10", "dias": 2}
    route = respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*\.csv")
    csv = "id,lat,lon,data_hora_gmt,estado,municipio,frp\n"
    route.mock(side_effect=[httpx.Response(200, text=csv), httpx.Response(404), httpx.Response(404)])
    rid = ingest.start_run(db, key, params, "teste").id
    assert ingest.execute_run(rid)
    batch = client.get(f"/api/ingest/runs/{rid}/records").json()
    assert batch["checks"][-1] == {"name": "Arquivos diários do INPE", "ok": False, "detail": "1 de 2"}
    invalid = csv + "invalid,999,-51.7,2024-08-10 10:00:00,PARÁ,ALTAMIRA,100\n"
    route.mock(return_value=httpx.Response(200, text=invalid))
    failed = ingest.start_run(db, key, params, "teste").id
    assert ingest.execute_run(failed)
    runs = "/api/ingest/runs"
    assert client.get(runs, params={"status": "error", "connector": key, "limit": 1}).json()[0]["id"] == failed
    assert client.get(runs, params={"before": failed, "limit": 1}).json()[0]["id"] == rid
    assert client.get(runs, params={"status": "invalid"}).status_code == 422
    assert client.get(f"{runs}/{failed}/records").json()["items"] == []
    try:
        app.dependency_overrides[current_user] = lambda: User("leitor", ["viewer"])
        assert client.get(f"{runs}/{rid}/records").status_code == 200
        assert client.post(f"/api/connectors/{key}/run", json={"params": params}).status_code == 403
    finally:
        app.dependency_overrides.clear()
