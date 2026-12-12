import json
from datetime import timedelta
from pathlib import Path

import pytest

from app.api import plans
from app.auth import User, current_user
from app.config import get_settings
from app.main import app
from app.models import Watch, WatchRevision
from app.services.municipal import profiles, territory
from app.services.territory import STATES


def project(client, name):
    created = client.post("/api/projects", json={"name": name, "demo": True}).json()
    return f"/api/projects/{created['id']}"


def draft(**fields):
    data = dict(
        title="Conferir a rede",
        note="Validar a referência com a equipe",
        due=str(plans.today() + timedelta(days=3)),
        assignee="local",
        priority="high",
        source={"kind": "manual"},
    )
    return {**data, **fields}


def test_municipal_coverage(client):
    path = "/api/atlas/municipalities"
    assert client.get(path + "?uf=XY").status_code == 422
    data = client.get(path + "?uf=pa").json()
    assert data["country"]["population"] == 214211951
    assert data["country"]["previous"] == 213421037
    assert data["total"]["count"] == 144 and data["total"]["without"] == 26
    belem = next(row for row in data["rows"] if row["id"] == "1501402")
    assert belem["population"] == 1396157 and belem["regionName"] == "Belém"
    assert profiles()["5101837"]["population"] == 5983
    assert data["total"]["basic10k"] == round(1763 * 10000 / 8756324, 3)
    assert sum(row["population"] for row in data["regions"].values()) == data["total"]["population"]


def test_map_references():
    path = Path(__file__).resolve().parents[2] / "frontend/public/municipios"
    total = set()
    for uf in STATES:
        data = json.loads((path / f"{uf}.geojson").read_bytes())
        ids = [f["properties"]["id"] for f in data["features"]]
        assert len(ids) == len(set(ids)) and total.isdisjoint(ids)
        assert set(ids) == {r["id"] for r in territory(uf)["rows"]}
        assert all(
            f["geometry"]["type"] in {"Polygon", "MultiPolygon"} and f["geometry"]["coordinates"]
            for f in data["features"]
        )
        total.update(ids)
    assert len(total) == 5571


def test_decision_and_history(client, monkeypatch):
    base = project(client, "Planos municipais")
    path = base + "/plans"
    assert (
        client.post(path, json=draft(source={"kind": "municipality", "code": "9999999"})).status_code == 422
    )
    assert client.post(path, json=draft(assignee="intruso")).status_code == 422
    assert client.post(path, json=draft(due="2020-05-08")).status_code == 422
    created = client.post(path, json=draft(source={"kind": "municipality", "code": "1501402"}))
    assert created.status_code == 201, created.text
    row = created.json()
    assert row["source"]["city"]["name"] == "Belém" and row["version"] == 1
    target = path + "/" + str(row["id"])
    today = plans.today()
    monkeypatch.setattr(plans, "today", lambda: today + timedelta(days=6))
    board = client.get(path + "?state=late&mine=true").json()
    assert board["items"][0]["late"] and board["counts"]["late"] == 1
    assert client.get(base + "/center").json()["plans"]["upcoming"][0]["id"] == row["id"]
    change = dict(version=1, action="move", state="done", note="Conferido")
    assert client.post(target, json=change).status_code == 409
    for i, state in enumerate(("doing", "review", "doing", "review", "done"), 1):
        updated = client.post(target, json={**change, "version": i, "state": state})
        assert updated.status_code == 200 and updated.json()["state"] == state
    assert client.post(target, json=change).status_code == 409
    assert client.get(path + "?state=late").json()["items"] == []
    assert not client.get(base + "/center").json()["plans"]["upcoming"]
    assert len(client.get(target).json()["history"]) == 6
    assert client.post(target, json={**change, "version": 6, "state": "doing"}).json()["late"]
    edit = dict(
        version=7,
        action="schedule",
        note="Novo prazo",
        schedule={"due": str(plans.today()), "priority": "urgent", "assignee": "local"},
    )
    assert not client.post(target, json=edit).json()["late"]
    assert (
        client.post(target, json={"version": 8, "action": "comment", "note": "Pronto"}).json()["version"] == 9
    )
    assert client.get(path + "?kind=manual").json()["items"] == []
    assert client.get(path + "?priority=urgent").json()["items"][0]["version"] == 9


def test_project_permissions(client, monkeypatch):
    base = project(client, "Planos restritos")
    path = base + "/plans"
    for name, role in [("ana", "analyst"), ("bia", "viewer")]:
        assert client.put(base + "/members", json={"username": name, "role": role}).is_success
    assert client.post(path, json=draft(assignee="bia")).status_code == 422
    row = client.post(path, json=draft(assignee="ana")).json()
    assert "no-store" in client.get(path).headers["cache-control"]
    for name, code in [("automacao", 403), ("fora", 404), ("bia", 200), ("ana", 200)]:
        monkeypatch.setitem(
            app.dependency_overrides,
            current_user,
            lambda: User(name, ["analyst"]),  # noqa: B023
        )
        result = client.get(path)
        assert result.status_code == code
        if code == 200:
            assert (result.json()["people"] == ["ana"]) == (name == "ana")
            assert bool(client.get(path + "?mine=true").json()["items"]) == (name == "ana")
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("bia", ["analyst"]))
    assert client.post(path, json=draft()).status_code == 403
    assert (
        client.post(
            path + "/" + str(row["id"]), json={"version": 1, "action": "comment", "note": "Teste"}
        ).status_code
        == 403
    )


@pytest.mark.parametrize("key", ["nova", "corrigida", "removida"])
def test_alert_to_plan(client, db, key):
    a = project(client, "Monitor " + key)
    b = project(client, "Outro monitor " + key)

    def version(project):
        watch = Watch(
            project_id=int(project.split("/")[-1]), name="Revisão pública", owner="local", config={}
        )
        db.add(watch)
        db.flush()
        rows = []
        for i, fields in enumerate(
            [{"corrigida": 1, "removida": 2, "fixa": 5}, {"corrigida": 4, "nova": 3, "fixa": 5}], 1
        ):
            row = WatchRevision(
                watch_id=watch.id,
                sequence=i,
                snapshot={k: {"title": k, "value": n} for k, n in fields.items()},
                summary={},
                status="open",
            )
            db.add(row)
            rows.append(row)
        db.commit()
        return [row.id for row in rows]

    before, after = version(a)
    other, _ = version(b)
    src = dict(kind="monitor", revision=after, previous=before, record=key)
    assert client.post(b + "/plans", json=draft(source=src)).status_code == 404
    assert client.post(a + "/plans", json=draft(source={**src, "previous": other})).status_code == 404
    assert client.post(a + "/plans", json=draft(source={**src, "record": "fixa"})).status_code == 422
    res = client.post(a + "/plans", json=draft(source=src))
    assert res.status_code == 201, res.text
    row = res.json()
    assert client.get(b + "/plans/" + str(row["id"])).status_code == 404
    assert row["source"]["before"] != row["source"]["after"]
    assert client.post(a + "/plans/preview", json=src).json() == row["source"]
    assert client.post(b + "/plans/preview", json=src).status_code == 404
    assert client.post(a + "/plans", json=draft(source=src)).status_code == 409


def test_unit_snapshot(client):
    a, b = project(client, "Plano unidade"), project(client, "Plano sem unidade")
    t = client.post(
        a + "/twins", json=dict(sector="saude", name="Teste", demand=28, capacity=24, note="Conferência")
    ).json()
    src = dict(kind="twin", id=t["id"], version=t["version"])
    assert client.post(b + "/plans", json=draft(source=src)).status_code == 404
    assert client.post(a + "/plans", json=draft(source={**src, "version": 99})).status_code == 409
    row = client.post(a + "/plans", json=draft(source=src)).json()
    assert row["source"]["demand"] == 28 and row["source"]["capacity"] == 24


def test_pilot_results(client, monkeypatch):
    base = project(client, "Acompanhamento do piloto")
    path = base + "/plans"
    for name in ("ana", "bia"):
        assert client.put(base + "/members", json={"username": name, "role": "analyst"}).is_success
    row = client.post(path, json=draft(source={"kind": "municipality", "code": "1501402"})).json()
    target = path + "/" + str(row["id"])
    assert client.get(path + "/results").json()["periods"][0]["median_hours"] is None
    monkeypatch.setattr(get_settings(), "auth_enabled", True)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("ana", ["analyst"]))

    def move(v, state):
        return client.post(
            target, json=dict(action="move", state=state, version=v, note="Justificativa interna")
        )

    assert move(1, "doing").is_success and move(2, "review").is_success
    assert move(3, "done").status_code == 403
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("bia", ["analyst"]))
    assert move(3, "done").is_success
    res = client.get(path + "/results")
    assert "Justificativa" not in res.text and "bia" not in res.text and "Belém" not in res.text
    latest, old = res.json()["periods"]
    assert latest["created"] == latest["completed"] == latest["on_time"] == latest["linked"] == 1
    assert latest["median_hours"] is not None and old["completed"] == 0
    assert move(4, "doing").is_success
    assert client.get(path + "/results").json()["periods"][0]["completed"] == 0
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("fora", ["analyst"]))
    assert client.get(path + "/results").status_code == 404


def test_public_snapshot_matches_app():
    root = Path(__file__).resolve().parents[2]
    atlas = root / "site/atlas/dados"
    assert json.loads((atlas / "estados.json").read_bytes()) == STATES
    for uf in STATES:
        assert json.loads((atlas / f"{uf}.json").read_bytes()) == territory(uf)
        assert (atlas / f"{uf}.geojson").read_bytes() == (
            root / f"frontend/public/municipios/{uf}.geojson"
        ).read_bytes()
    example = json.loads((root / "biblioteca/para-sem-hospitais.json").read_bytes())
    rows = [r for r in territory("PA")["rows"] if r["hospitals"] == 0]
    assert example["format"] == "mirante.municipios/v2"
    assert example["ids"] == sorted(r["id"] for r in rows)
    assert set(example["ids"]) == set(example["values"])
    for row in rows:
        assert example["values"][row["id"]] == {
            key: row[key] for key in ("population", "previous", "units", "general", "specialized", "basic")
        }
