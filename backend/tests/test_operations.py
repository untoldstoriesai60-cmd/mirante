import httpx
import pytest
import respx

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.services import ingest, operations


def root(client, name):
    project = client.post("/api/projects", json={"name": name, "demo": True}).json()
    return f"/api/projects/{project['id']}"


def save(client, project, steps):
    r = client.post(project + "/views", json={"kind": "pipeline", "name": "Revisão", "items": steps})
    assert r.status_code == 201, r.text
    return r.json()


def start(client, project, steps):
    view = save(client, project, steps)
    r = client.post(f"{project}/pipelines/{view['id']}/run?version=1")
    assert r.status_code == 202, r.text
    return r.json()


def review(client, project, run, **params):
    return client.post(f"{project}/pipelines/runs/{run['id']}/decision",
                       json={"version": run["version"], "approve": True, "note": "Revisado", **params})


CLAIM = {"type": "claim", "minimum": 0}
COLLECT = {"type": "collect", "connector": "ibge_ipca"}
GATE = {"type": "approval", "note": "Revisar a fonte"}
CHECK = {"type": "quality", "minimum": 1}
THRESHOLD = {"type": "threshold", "op": ">=", "indicator": "ibge.ipca_mensal", "value": 0.2}
SIDRA = [{"id": "63", "resultados": [{"series": [{"serie": {"202502": "0.12", "202503": "0.33"}}]}]}]


def test_dashboard_permissions_and_versions(client, monkeypatch):
    project = root(client, "Painéis protegidos")
    url = project + "/views"
    body = {"kind": "dashboard", "name": "Privado", "items": [{"type": "cases"}]}
    saved = client.post(url, json=body).json()
    assert not saved["shared"] and saved["owner"] == "local"
    path = f"{url}/{saved['id']}"
    updated = client.put(path, json={**body, "name": "Novo", "version": saved["version"]}).json()
    assert updated["version"] == 2
    assert client.put(path, json={**body, "version": 1}).status_code == 409
    assert client.delete(path + "?version=1").status_code == 409
    team = client.post(url, json={**body, "shared": True}).json()
    assert client.put(project + "/members", json={"username": "leo", "role": "viewer"}).is_success
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("leo", ["viewer"]))
    results = client.get(url + "?kind=dashboard").json()
    assert [v["id"] for v in results] == [team["id"]] and not results[0]["can_edit"]
    assert client.post(url, json=body).status_code == 201
    assert client.delete(path + "?version=2").status_code == 404
    assert client.post(url, json={**body, "shared": True}).status_code == 403
    assert client.post(url, json={**body, "kind": "pipeline", "items": [GATE]}).status_code == 403


def test_approval_is_not_an_automatic_claim(client):
    project = root(client, "Decisão assistida")
    run = start(client, project, [CLAIM])
    assert run["status"] == "pending" and run["proposal"]["case"]["demo"]
    case = f"/api/cases/{run['proposal']['case']['id']}"
    assert client.get(case).json()["assignee"] is None
    other = root(client, "Outro projeto protegido")
    assert review(client, other, run).status_code == 404
    assert review(client, project, run, note=" ").status_code == 422
    result = review(client, project, run).json()
    assert result["status"] == "success" and result["history"][0]["actor"] == "local"
    assert review(client, project, run).status_code == 409
    decision = client.get(case).json()
    assert decision["assignee"] == "local" and len(decision["history"]) == 2
    assert "Revisado" in decision["history"][-1]["note"]
    assert start(client, project, [CLAIM])["status"] == "blocked"


def test_stale_proposal_and_rejection(client):
    project = root(client, "Caso atualizado")
    run = start(client, project, [CLAIM])
    case = run["proposal"]["case"]
    path = f"/api/cases/{case['id']}"
    assert client.post(path + "/actions", json={"version": case["version"], "action": "comment", "note": "Novo"}).is_success
    assert review(client, project, run).status_code == 409
    assert review(client, project, run, approve=False).json()["status"] == "rejected"
    assert client.get(path).json()["assignee"] is None


def test_independent_review_and_no_machine_approval(client, monkeypatch):
    project = root(client, "Separação de funções")
    for username in ("criador", "revisor", "automacao"):
        assert client.put(project + "/members", json={"username": username, "role": "analyst"}).is_success
    monkeypatch.setattr(get_settings(), "auth_enabled", True)
    for name in ("criador", "automacao", "revisor"):
        monkeypatch.setitem(app.dependency_overrides, current_user, lambda name=name: User(name, ["analyst"]))
        if name == "criador":
            run = start(client, project, [GATE])
            assert not run["can_decide"]
        assert review(client, project, run).status_code == (200 if name == "revisor" else 403)


@respx.mock
def test_flow_batch_quality_condition_and_resume(client):
    project = root(client, "Fluxo com revisão")
    runs = project + "/pipelines/runs"
    respx.get(url__regex=r"https://servicodados.ibge.gov.br/.*").mock(return_value=httpx.Response(200, json=SIDRA))
    run = start(client, project, [COLLECT, CHECK, THRESHOLD, GATE, COLLECT])
    assert run["status"] == "running"
    assert ingest.execute_run(run["batch_id"])
    operations.resume_ready()
    operations.resume_ready()
    pending = client.get(runs + "?pending=true").json()
    assert len(pending) == 1 and pending[0]["history"][2]["value"] == 0.33
    resumed = review(client, project, pending[0]).json()
    assert resumed["status"] == "running" and resumed["batch_id"] != run["batch_id"]
    assert ingest.execute_run(resumed["batch_id"])
    operations.resume_ready()
    assert client.get(runs).json()[0]["status"] == "success"
    assert start(client, project, [{**THRESHOLD, "value": 100}, COLLECT])["status"] == "blocked"
    assert not ingest.execute_run()


@respx.mock
def test_failed_and_short_batches_stop_execution(client):
    project = root(client, "Interrupção por qualidade")
    route = respx.get(url__regex=r"https://servicodados.ibge.gov.br/.*")
    for data, status in [([], "error"), (SIDRA, "blocked")]:
        route.mock(return_value=httpx.Response(200, json=data))
        run = start(client, project, [COLLECT, {**CHECK, "minimum": 50}, GATE])
        assert ingest.execute_run(run["batch_id"])
        operations.resume_ready()
        assert client.get(project + "/pipelines/runs").json()[0]["status"] == status
        assert client.get(project + "/pipelines/runs?pending=true").json() == []


@pytest.mark.parametrize("steps", [[CHECK], [CLAIM, GATE], [{"type": "bad"}],
                                    [{**COLLECT, "connector": "datasus"}], [{**COLLECT, "params": {"endpoint": "x"}}]])
def test_invalid_flow_blocks(client, steps):
    base = client.get("/api/projects").json()["projects"][0]["id"]
    body = {"kind": "pipeline", "items": steps, "name": "Inválido"}
    assert client.post(f"/api/projects/{base}/views", json=body).status_code == 422


@respx.mock
def test_changed_indicator_requires_a_new_review(client):
    project = root(client, "Alteração antes da revisão")
    route = respx.get(url__regex=r"https://servicodados.ibge.gov.br/.*")
    route.mock(return_value=httpx.Response(200, json=SIDRA))
    run = start(client, project, [COLLECT, THRESHOLD, GATE])
    assert ingest.execute_run(run["batch_id"])
    operations.resume_ready()
    pending = client.get(project + "/pipelines/runs?pending=true").json()[0]
    assert pending["history"][1]["batch_id"] == run["batch_id"]
    route.mock(return_value=httpx.Response(200, json=[
        {"id": "63", "resultados": [{"series": [{"serie": {"202503": "0.10"}}]}]},
    ]))
    next_run = start(client, project, [COLLECT])
    assert ingest.execute_run(next_run["batch_id"])
    operations.resume_ready()
    assert review(client, project, pending).status_code == 409
    assert review(client, project, pending, approve=False).json()["status"] == "rejected"
