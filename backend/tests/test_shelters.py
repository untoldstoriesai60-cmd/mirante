from itertools import pairwise

import pytest
from pydantic import ValidationError

from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.services.shelters import Plan, digest, exercise, simulate

ENTRY = dict(site="B", step=2, modules=2, packs=2, reason="demand")
OTHER = dict(site="A", step=3, modules=1, packs=1, reason="stock")


def data(*entries):
    return dict(format="mirante.abrigo/v1", fingerprint=exercise()["fingerprint"], entries=list(entries))


def test_ledger_and_unknowns():
    source = exercise()
    base = simulate(Plan(**data()))
    plan = simulate(Plan(**data(ENTRY)))
    assert (base["peak"], base["shortage"]) == (61, 74)
    assert (plan["peak"], plan["shortage"], plan["modules"], plan["packs"]) == (41, 54, 3, 6)
    assert plan["absent"] == 2
    assert plan["frames"][:2] == base["frames"][:2]
    f = plan["frames"][2]
    assert (f["gap"], f["missing"], f["reported"]) == (7, 3, 4)
    assert f["rows"][2]["gap"] is None and f["rows"][2]["people"] is None
    assert f["rows"][2]["given"] == 6
    assert f["rows"][1]["stock"] == 5
    assert plan["frames"][3]["rows"][1]["stock"] == 0
    for i, s in enumerate(source["sites"]):
        series = [t["rows"][i] for t in plan["frames"]]
        extra = 20 if s["id"] == "B" else 0
        assert (
            sum(r["given"] for r in series) + series[-1]["stock"] == s["opening"] + sum(s["receipts"]) + extra
        )
        assert sum(r["missing"] + r["given"] for r in series) == sum(s["requests"])
        assert all(b["capacity"] >= a["capacity"] for a, b in pairwise(series))
        assert series[-1]["capacity"] == s["beds"] + extra


@pytest.mark.parametrize(
    "changes",
    [
        {"fingerprint": "1" * 64},
        {"format": "sim"},
        {"author": "qualquer"},
        {"result": 1},
        *[
            {"entries": [ENTRY | {field: value}]}
            for field, value in [
                ("site", "F"),
                ("step", 9),
                ("step", True),
                ("packs", -1),
                ("modules", 1.5),
                ("reason", "livre"),
                ("name", "nome"),
                ("modules", 4),
                ("packs", 9),
                ("packs", False),
                ("lat", 1),
            ]
        ],
        {"entries": [ENTRY, ENTRY]},
        {"entries": [ENTRY, ENTRY | {"step": 3}]},
        {"entries": [ENTRY | {"packs": 7}, OTHER | {"packs": 2}]},
        {"entries": [ENTRY | {"modules": 3}, OTHER | {"modules": 2}, OTHER | {"site": "D"}]},
        {"entries": [ENTRY | {"modules": 0, "packs": 0}]},
    ],
)
def test_integrity(changes):
    with pytest.raises(ValidationError):
        Plan(**(data(ENTRY) | changes))


def create(client, name):
    project = client.post("/api/projects", json={"name": name, "demo": True}).json()
    return "/api/projects/" + str(project["id"])


def test_handover(client, monkeypatch):
    a, b = create(client, "Treino Cedro"), create(client, "Outro treino")
    for name in ["ana", "bia", "leitor"]:
        assert client.put(
            a + "/members", json={"username": name, "role": "viewer" if name == "leitor" else "analyst"}
        ).is_success
    path = a + "/shelter-plans"
    foreign = b + "/shelter-plans"
    sample = {"plan": data(ENTRY, OTHER)}
    other = client.post(foreign, json=sample).json()["id"]
    monkeypatch.setattr(get_settings(), "auth_enabled", True)

    def login(name):
        monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(name, ["analyst"]))

    login("ana")
    assert client.get(path + "/scenario").json() == exercise()
    assert client.post(path, json={"plan": data()}).status_code == 422
    assert client.post(path, json=sample | {"parent": other}).status_code == 404
    saved = client.post(path, json=sample)
    assert saved.status_code == 201
    item = saved.json()
    assert item["digest"] == digest(sample["plan"])
    assert client.post(path, json={"plan": data(OTHER, ENTRY)}).status_code == 409
    assert client.get(path + "/" + str(other)).status_code == 404
    assert client.get(foreign).status_code == 404
    detail = path + "/" + str(item["id"])
    assert client.get(detail).json()["result"] == simulate(Plan(**sample["plan"]))
    confirm = dict(checked_gaps=True, version=1)
    review = confirm | {"decision": "accepted"}
    assert client.post(detail + "/receive", json=confirm).status_code == 409
    assert client.post(detail + "/review", json=review).status_code == 403
    login("leitor")
    assert "no-store" in client.get(detail).headers["cache-control"]
    assert client.post(path, json=sample).status_code == 403
    assert client.post(detail + "/review", json=review).status_code == 403
    login("automacao")
    assert client.get(path).status_code == 403
    login("bia")
    assert client.post(detail + "/review", json=review | {"checked_gaps": False}).status_code == 422
    assert client.post(detail + "/review", json=review | {"version": 3}).status_code == 409
    accepted = client.post(detail + "/review", json=review).json()
    assert accepted["version"] == 2 and accepted["review"]["independent"]
    assert client.post(detail + "/review", json=review).status_code == 409
    assert client.post(detail + "/receive", json=confirm | {"version": 2}).status_code == 403
    login("ana")
    assert client.post(detail + "/receive", json=confirm).status_code == 409
    received = client.post(detail + "/receive", json=confirm | {"version": 2}).json()
    assert received["receipt"]["by"] == "ana" and received["version"] == 3
    assert client.post(detail + "/receive", json=confirm | {"version": 3}).status_code == 409
    new = client.post(path, json={"plan": data(ENTRY), "parent": item["id"]}).json()
    assert new["parent"] == item["id"] and new["review"] is None
    assert len(client.get(path, params={"before": new["id"]}).json()["items"]) == 1


def test_returned_plan_and_local_review(client):
    path = create(client, "Simulação individual") + "/shelter-plans"
    for entry, decision in [(OTHER, "stock"), (ENTRY, "accepted")]:
        record = client.post(path, json={"plan": data(entry)}).json()
        detail = path + "/" + str(record["id"])
        r = client.post(detail + "/review", json=dict(version=1, checked_gaps=True, decision=decision))
        assert not r.json()["review"]["independent"]
        follow = client.post(detail + "/receive", json=dict(version=2, checked_gaps=True))
        assert follow.status_code == (409 if decision == "stock" else 200)
