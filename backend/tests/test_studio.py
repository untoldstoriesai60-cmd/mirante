"""Monitores por projeto, aplicativos e leitura de evidências."""

import json
from datetime import UTC, date, datetime

import respx

from app.auth import User, current_user
from app.main import app
from app.models import Event
from app.services import store, watch


def workspace(client, name):
    result = client.post("/api/projects", json={"name": name, "demo": True})
    assert result.status_code == 201
    return f"/api/projects/{result.json()['id']}"


PROFILE = {
    "name": "Unidade teste",
    "kind": "company",
    "uf": "PA",
    "lat": -1.45,
    "lon": -48.5,
    "radius": 20,
    "capacity": "1 equipe",
}


def test_workspace_permissions(client, monkeypatch):
    a, b = workspace(client, "Cadastro A"), workspace(client, "Cadastro B")
    company = client.post(a + "/facilities", json=PROFILE).json()
    asset = {**PROFILE, "name": "Veículo", "kind": "asset", "company": company["id"]}
    assert client.post(b + "/facilities", json=asset).status_code == 404
    item = client.post(a + "/facilities", json=asset).json()
    key = f"/facilities/{company['id']}?version={company['version']}"
    assert client.delete(a + key).status_code == 409
    assert client.put(a + key, json={**PROFILE, "capacity": "2 equipes"}).is_success
    assert client.put(a + key, json=PROFILE).status_code == 409
    assert client.put(b + key, json=PROFILE).status_code == 404
    body = {"name": "Teste", "rule": {"scope": {"uf": "PA"}, "facility": item["id"]}}
    assert client.post(b + "/watches", json=body).status_code == 404
    assert client.post(a + "/watches", json=body).is_success
    revision = client.get(a + "/revisions").json()[0]
    assert client.get(b + f"/revisions/{revision['id']}").status_code == 404
    assert client.delete(a + f"/facilities/{item['id']}?version={item['version']}").status_code == 409
    assert client.put(a + "/members", json={"username": "lia", "role": "viewer"}).is_success
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("lia", ["analyst"]))
    for path in ["/facilities", "/watches", "/revisions"]:
        assert client.get(a + path).is_success
        assert client.get(b + path).status_code == 404
    assert client.post(a + "/facilities", json=PROFILE).status_code == 403
    assert client.post(a + "/watches", json=body).status_code == 403
    assert client.post(a + f"/watches/{revision['watch_id']}/pause").status_code == 403
    note = {"status": "closed", "note": "Conferido", "version": 1}
    assert client.post(a + f"/revisions/{revision['id']}/review", json=note).status_code == 403


def test_monitor_radius_history_and_review(client, db):
    root = workspace(client, "Cobertura")
    facility = client.post(root + "/facilities", json=PROFILE).json()
    rule = {"scope": {"kind": "test.coverage", "uf": "PA"}, "facility": facility["id"], "term": "manutencao"}
    monitor = client.post(root + "/watches", json={"name": "Área", "rule": rule}).json()
    path = f"{root}/watches/{monitor['id']}/"
    revisions = root + "/revisions"
    (base,) = client.get(revisions).json()
    assert base["total"] == 0 and base["status"] == "base"

    for i, position in enumerate([(-1.46, -48.5), (-1.46, -47), (None, None), (-1.50, -48.5)]):
        db.add(
            Event(
                kind="test.coverage",
                id=f"test.coverage:{i}",
                title="MANUTENÇÃO",
                occurred_at=datetime(2025, 1, 1, tzinfo=UTC),
                source="teste",
                entity_id="uf:PA",
                lat=position[0],
                lon=position[1],
            )
        )
    db.commit()
    watch.sweep(force=True)
    assert client.post(path + "check").is_success
    (alert,) = client.get(revisions, params={"pending": True}).json()
    assert (alert["added"], alert["priority"]) == (2, "média")
    assert len(client.get(revisions).json()) == 2
    assert alert["area"]["radius"] == 20
    review = f"{revisions}/{alert['id']}/review"
    note = {"status": "seen", "note": "Em revisão", "version": alert["version"]}
    seen = client.post(review, json=note).json()
    assert client.post(review, json={**note, "status": "closed"}).status_code == 409
    note.update(status="closed", version=seen["version"], note="Conferido")
    done = client.post(review, json=note).json()
    assert [event["by"] for event in done["history"]] == ["local", "local"]
    assert client.get(revisions, params={"pending": True}).json() == []

    assert not client.post(path + "pause").json()["active"]
    db.get(Event, "test.coverage:0").title = "Manutenção preventiva"
    db.get(Event, "test.coverage:3").title = "Fora do termo"
    db.commit()
    watch.sweep(force=True)
    assert len(client.get(revisions).json()) == 2
    assert client.post(path + "resume").json()["active"]
    latest = client.get(revisions).json()[0]
    assert (latest["removed"], latest["changed"]) == (1, 1)
    url = f"{revisions}/{latest['id']}"
    assert {i["kind"] for i in client.get(url).json()["items"]} == {"removed", "changed"}
    (item,) = client.get(url, params={"previous": base["id"]}).json()["items"]
    assert item["kind"] == "added" and 1 < item["after"]["distance"] < 2
    assert client.get(url, params={"previous": latest["id"]}).status_code == 422
    times = {"start": base["at"], "end": latest["at"]}
    comparison = client.get(path + "compare", params=times).json()
    assert comparison["items"] == [item] and comparison["revision"]["id"] == latest["id"]
    assert client.get(path + "compare", params={**times, "start": "2000-01-01T00:00:00Z"}).status_code == 422
    assert client.get(path + "compare", params={**times, "start": latest["at"]}).status_code == 422


def test_series_threshold_and_limits(client, db, monkeypatch):
    root = workspace(client, "Série revisada")
    key = "test.serie"
    store.ensure_indicator(db, key, "Teste")
    day = date(2025, 6, 1)
    store.upsert_observations(db, key, [("uf:PA", day, 12)])
    db.commit()
    rule = {"entity": "uf:PA", "indicator": key, "minimum": 2}
    assert (
        client.post(root + "/watches", json={"name": "Inválido", "rule": {**rule, "scope": {}}}).status_code
        == 422
    )
    m = client.post(root + "/watches", json={"name": "Teste", "rule": rule}).json()
    check = root + f"/watches/{m['id']}/check"
    store.upsert_observations(db, key, [("uf:PA", day, 20), ("uf:SP", day, 108)])
    db.commit()
    assert client.post(check).is_success
    info, base = client.get(root + "/revisions").json()
    assert info["status"] == "info" and info["changed"] == 1 and base["total"] == 1
    (delta,) = client.get(root + f"/revisions/{info['id']}").json()["items"]
    assert (delta["before"]["value"], delta["after"]["value"]) == (12, 20)
    monkeypatch.setattr(watch, "MAX_RESULTS", 1)
    store.upsert_observations(db, key, [("uf:PA", date(2025, 6, 2), 45)])
    db.commit()
    assert client.post(check).json()["error"]
    assert len(client.get(root + "/revisions").json()) == 2


def test_application_shared_and_private(client, monkeypatch):
    root = workspace(client, "Aplicativos")
    body = {
        "kind": "application",
        "name": "Equipe",
        "items": [{"type": "events", "uf": "PA"}, {"type": "alerts"}],
    }
    assert client.post(root + "/views", json=body).is_success
    shared = {**body, "shared": True}
    assert client.post(root + "/views", json=shared).is_success
    for item in [
        {"type": "script"},
        {"type": "events", "uf": "ZZ"},
        {"type": "alerts", "url": "https://test"},
    ]:
        assert client.post(root + "/views", json={**body, "items": [item]}).status_code == 422
    assert client.put(root + "/members", json={"username": "rai", "role": "viewer"}).is_success
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("rai", ["viewer"]))
    (view,) = client.get(root + "/views?kind=application").json()
    assert view["shared"] and not view["can_edit"]
    assert client.post(root + "/views", json=shared).status_code == 403
    assert client.post(root + "/views", json=body).is_success


@respx.mock
def test_document_citation_validation(client, monkeypatch):
    path = "/api/ai/document"
    body = {"question": "Qual o prazo?", "passages": [{"page": 44, "text": "Atendimento em até 24 horas."}]}
    model = respx.post("http://ollama.test/api/chat")
    answer = {"answer": "24 horas", "quote": "em até 24 horas", "index": 1}
    for reply in [answer, {**answer, "quote": "em até 48 horas"}, {**answer, "index": 2}, {}]:
        model.respond(200, json={"message": {"content": json.dumps(reply)}})
        result = client.post(path, json=body)
        if reply == answer:
            assert result.json()["page"] == 44
            assert json.loads(model.calls.last.request.content)["format"] == "json"
        else:
            assert result.status_code == 422
    model.respond(500)
    assert client.post(path, json=body).status_code == 503
    assert client.post(path, json={**body, "passages": body["passages"] * 7}).status_code == 422
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("rai", ["viewer"]))
    assert client.post(path, json=body).status_code == 403
