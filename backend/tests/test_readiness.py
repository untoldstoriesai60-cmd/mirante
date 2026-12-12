import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.services import llm


def project(client):
    return "/api/projects/" + str(
        client.post("/api/projects", json={"name": "Continuidade "+uuid4().hex[:10], "demo": True}).json()["id"]
    )


def open_room(client, path, mode="health", units=()):
    group = path + "/readiness"
    response = client.post(group, json=dict(mode=mode, title="Quadro conjunto", units=units))
    assert response.status_code == 201, response.text
    return group + "/" + str(response.json()["id"])


def correct(frame):
    return [{k: r[k] for k in ("ref", "key", "state", "gap")} for r in frame["rows"]]


def test_director_and_concurrent_notes(client, monkeypatch):
    path = project(client)
    other = project(client)
    for name in ["ana", "bruno", "leitor"]:
        assert client.put(
            path + "/members", json={"username": name, "role": "viewer" if name == "leitor" else "analyst"}
        ).is_success

    def login(name):
        monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(name, ["analyst"]))

    monkeypatch.setattr(get_settings(), "auth_enabled", True)
    login("ana")
    url = open_room(client, path)
    first = client.get(url)
    assert "no-store" in first.headers["cache-control"]
    data = first.json()
    assert len(data["frames"]) == 1 and "A fila de prontuários" not in first.text
    assert data["owner_controls"]
    assert client.get(url.replace(path, other)).status_code == 404
    assert client.get(url + "?known=1").json()["unchanged"]
    rows = correct(data["frames"][0])
    submit = {"frame": 1, "rows": rows}
    args = {"frame": 1, "action": "advance", "version": 1}
    for name, status in [("automacao", 403), ("fora", 404)]:
        login(name)
        assert client.get(url).status_code == status
    login("leitor")
    assert not client.get(url).json()["writable"]
    assert client.post(url + "/ack", json={"frame": 1}).status_code == 403
    login("bruno")
    assert client.post(url + "/control", json=args).status_code == 403
    assert client.post(url + "/notes", json={"frame": 1, "ref": "C2.3", "text": "X"}).status_code == 422
    assert client.get(url).json()["version"] == 1

    def add(i):
        return client.post(url + "/notes", json={"frame": 1, "ref": "C1.2", "text": "Checagem " + str(i)})

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(a.is_success for a in pool.map(add, range(6)))
    notes = client.get(url).json()["events"][1:]
    assert {n["text"] for n in notes} == {"Checagem " + str(i) for i in range(6)}
    assert client.post(url + "/ack", json={"frame": 1}).is_success
    assert client.post(url + "/ack", json={"frame": 1}).status_code == 409
    saved = client.post(url + "/reports", json=submit).json()
    assert saved["evaluation"]["score"] == 100
    review = dict(frame=1, report=saved["id"], decision="accepted", text="Conferido")
    assert client.post(url + "/reviews", json=review).status_code == 403
    login("ana")
    assert client.post(url + "/reviews", json=review).is_success
    assert client.post(url + "/reviews", json=review).status_code == 409
    assert client.post(url + "/control", json=args).status_code == 409
    assert client.post(url + "/control", json=args | {"action": "pause", "version": 10}).is_success
    assert client.post(url + "/reports", json=submit).status_code == 409
    assert client.post(url + "/control", json=args | {"action": "resume", "version": 11}).is_success
    assert client.post(url + "/control", json=args | {"version": 12}).is_success
    assert client.post(url + "/reports", json=submit).status_code == 409
    last = client.get(url).json()
    assert len(last["frames"]) == 2 and last["frames"][0] == data["frames"][0]
    assert len(last["graphs"][0]["links"]) == 8 + 6 + 4 + 1
    assert len(last["graphs"][1]["links"]) == 8
    assert client.post(url + "/control", json={"frame": 2, "version": 13, "action": "close"}).is_success
    assert client.post(url + "/ack", json={"frame": 2}).status_code == 409


def test_structured_claims(client, monkeypatch):
    url = open_room(client, project(client), "industry")
    first = client.get(url).json()["frames"][0]
    rows = correct(first)
    assert rows[2]["gap"] is None
    wrong = [rows[0] | {"ref": "C1.4"}, rows[1], rows[2] | {"gap": 0, "state": "ok"}]
    data = {"rows": wrong, "frame": 1}
    score = client.post(url + "/evaluate", json=data).json()
    assert score["score"] == 25
    assert "Quantidade sem evidência" in score["checks"][2]["errors"]
    assert score["checks"][3]["errors"] == ["Serviço omitido"]
    for changes in [
        {"rows": [rows[0], rows[0]]},
        {"score": 100},
        {"rows": [rows[0] | {"gap": True}]},
        {"rows": [rows[0] | {"key": "s8"}]},
    ]:
        assert client.post(url + "/reports", json=data | changes).status_code == 422
    report = client.post(url + "/reports", json=data).json()
    assert report["evaluation"] == score
    review = dict(frame=1, report=report["id"], decision="accepted", text="Li")
    assert client.post(url + "/reviews", json=review).status_code == 409
    assert client.post(url + "/reviews", json=review | {"decision": "returned"}).is_success

    def fake(messages, **kw):
        facts = json.loads(messages[1]["content"])
        assert set(facts[0]) == {"ref", "key", "capacity", "demand"}
        assert kw["json_mode"]
        return {"content": json.dumps({"rows": wrong})}

    monkeypatch.setattr(llm, "chat", fake)
    assert client.post(url + "/suggest", json={"frame": 1}).json()["evaluation"] == score
    monkeypatch.setattr(llm, "chat", lambda *a, **kw: {"content": "texto inválido"})
    assert client.post(url + "/suggest", json={"frame": 1}).status_code == 502

    def offline(*args, **kwargs):
        raise llm.LLMUnavailable()

    monkeypatch.setattr(llm, "chat", offline)
    assert client.post(url + "/suggest", json={"frame": 1}).status_code == 503
    assert client.get(url).json()["version"] == 3


def test_project_updates(client):
    path = project(client)
    other = project(client)
    payload = dict(name="Clínica", sector="saude", capacity=40, demand=65, note="Aferição")
    item = client.post(path + "/twins", json=payload).json()
    unit = item["id"]
    for project_path, mode, units in [
        (other, "project", [unit]),
        (path, "project", [unit, unit]),
        (path, "health", [unit]),
    ]:
        assert (
            client.post(
                project_path + "/readiness", json=dict(title="Teste", mode=mode, units=units)
            ).status_code
            == 422
        )
    url = open_room(client, path, "project", [unit])
    args = dict(frame=1, version=1, action="advance")
    assert client.post(url + "/control", json=args).status_code == 409
    action = client.post(
        path + "/twins/" + str(unit) + "/actions?commit=true",
        json=dict(action="measure", version=1, capacity=87, demand=61, note="Consolidação"),
    )
    assert action.is_success, action.text
    assert client.post(url + "/control", json=args).is_success
    a, b = client.get(url).json()["frames"]
    assert a["rows"][0]["gap"] == 25 and b["rows"][0]["gap"] == 0
    assert b["rows"][0]["version"] == 2
