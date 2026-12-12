import pytest

from app.auth import User, current_user
from app.config import get_settings
from app.main import app

SAMPLE = {
    "format": "mirante.kits/v1",
    "opening": 90,
    "demand": [30, 40, 45, 50, 45, 40, 30],
    "receipts": [0, 0, 0, 90, 0, 60, 0],
    "extra": 40,
    "day": 3,
}


def create(client, name):
    res = client.post("/api/projects", json={"name": name, "demo": True})
    return "/api/projects/" + str(res.json()["id"])


def test_week(client):
    path = create(client, "Oficina") + "/relief-exercises"
    res = client.post(path, json=SAMPLE)
    assert res.status_code == 201
    saved = res.json()
    series = saved["result"]
    assert [d["balance"] for d in series["days"]] == [60, 20, 15, 55, 10, 30, 0]
    assert series["baseline"] == 40 and series["shortage"] == 0 and series["balance"] == 0
    later = client.post(path, json=SAMPLE | {"day": 4}).json()["result"]
    assert (later["shortage"], later["balance"]) == (25, 25)
    assert client.post(path, json=dict(reversed(SAMPLE.items()))).status_code == 409
    assert "no-store" in client.get(path).headers["cache-control"]
    step = path + f"/{saved['id']}/review"
    body = {"version": 1, "finding": "reproduced"}
    assert client.post(step, json=body | {"version": 2}).status_code == 409
    reviewed = client.post(step, json=body).json()
    assert not reviewed["review"]["independent"] and reviewed["version"] == 2
    assert client.post(step, json=body).status_code == 409
    assert not client.get(path + "?before=" + str(saved["id"])).json()["items"]


@pytest.mark.parametrize(
    "changes",
    [
        {"day": 0},
        {"day": 8},
        {"day": True},
        {"opening": -2},
        {"demand": [3] * 8},
        {"receipts": [1.1] * 7},
        {"extra": 100001},
        {"format": "foo"},
        {"result": {}},
        {"name": "abc"},
    ],
)
def test_exercise_schema(client, changes, request):
    path = create(client, "Treino " + request.node.name) + "/relief-exercises"
    assert client.post(path, json=SAMPLE | changes).status_code == 422
    assert not client.get(path).json()["items"]


def test_peer_review(client, monkeypatch):
    a, b = create(client, "Oficina A"), create(client, "Oficina B")
    for name in ("ana", "bia", "leitor"):
        role = "viewer" if name == "leitor" else "analyst"
        assert client.put(a + "/members", json={"username": name, "role": role}).is_success
    path = a + "/relief-exercises"
    other = b + "/relief-exercises"
    foreign = client.post(other, json=SAMPLE).json()
    monkeypatch.setattr(get_settings(), "auth_enabled", True)

    def login(name):
        monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(name, ["analyst"]))

    login("ana")
    saved = client.post(path, json=SAMPLE).json()
    assert saved["id"] != foreign["id"]
    step = path + f"/{saved['id']}/review"
    body = {"version": 1, "finding": "check_receipts"}
    assert client.post(step, json=body).status_code == 403
    assert client.get(other).status_code == 404
    login("leitor")
    assert client.get(path).status_code == 200
    assert client.post(step, json=body).status_code == 403
    login("automacao")
    assert client.get(path).status_code == 403
    login("bia")
    assert client.post(path + f"/{foreign['id']}/review", json=body).status_code == 404
    review = client.post(step, json=body).json()["review"]
    assert review["independent"] and review["reviewer"] == "bia"
    assert client.get(path).json()["items"][0]["review"] == review
