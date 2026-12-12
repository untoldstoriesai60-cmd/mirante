"""Contratos das extensões e isolamento dos cenários e dados de projeto."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from app.auth import User, current_user
from app.connectors import sectors
from app.connectors.base import IngestContext
from app.main import app
from app.seed.loader import load_ontology

ROOT = Path(__file__).resolve().parents[2]


def example(filename):
    return json.loads((ROOT / "biblioteca" / filename).read_text(encoding="utf-8"))


def project(client, name):
    res = client.post("/api/projects", json={"name": name, "demo": True})
    assert res.status_code == 201
    return "/api/projects/" + str(res.json()["id"])


def unit(client, path, name, **opts):
    row = dict(name=name, sector="saude", capacity=100, demand=80, note="Exemplo sintético") | opts
    res = client.post(path + "/twins", json=row)
    assert res.status_code == 201, res.text
    return res.json()


def test_ontology(client, db, monkeypatch):
    path = "/api/ontology/types/clinica"
    data = example("clinica.type.json")
    assert client.put(path + "?create=true", json=data).is_success
    assert client.put(path + "?create=true", json=data).status_code == 409
    assert client.put(path, json=data | {"actions": ["shell"]}).status_code == 422
    ent = {"type": "clinica", "name": "Clínica de teste"}
    assert client.post("/api/entities", json=ent).status_code == 422
    props = {"codigo_cnes": "0012", "salas": "4"}
    bad = ent | {"properties": props | {"salas": 1.2}}
    assert client.post("/api/entities", json=bad).status_code == 422
    obj = client.post("/api/entities", json=ent | {"properties": props}).json()["id"]
    assert client.patch("/api/entities/" + obj, json={"properties": {"codigo_cnes": ""}}).status_code == 422
    change = dict(data, properties_schema={"nova": {"type": "number", "required": True}})
    assert client.put(path, json=change).status_code == 409
    rule = example("atende.link.json")
    assert client.post("/api/ontology/links", json=rule).status_code == 201
    assert client.post("/api/ontology/links", json=rule).status_code == 409
    assert client.delete(path).status_code == 409
    rel = {"kind": rule["key"], "source_id": obj, "target_id": "uf:PA"}
    assert client.post("/api/relations", json=rel).status_code == 422
    town = client.post(
        "/api/entities", json={"type": "clinica", "name": "Segunda", "properties": props}
    ).json()
    rule = dict(rule, key="parceria", end="clinica")
    assert client.post("/api/ontology/links", json=rule).is_success
    assert client.post("/api/relations", json=dict(rel, kind="parceria", target_id=town["id"])).is_success
    assert client.get("/api/entities/" + obj).json()["relations"][0]["other_id"] == town["id"]
    load_ontology(db)
    assert client.get("/api/entities/" + obj).json()["properties"]["salas"] == 4
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("ana", ["analyst"]))
    assert client.put(path, json=data).status_code == 403
    assert client.post("/api/ontology/links", json=rule).status_code == 403


def test_library(client):
    root = project(client, "Biblioteca")
    another = project(client, "Outra biblioteca")
    path = root + "/solutions"
    public = client.get(path).json()
    assert len(public) == 7
    for item in public:
        manifest = item["manifest"]
        assert client.get(root + "/sector-data/" + manifest["key"]).is_success
        assert client.post(path + "/validate", json=manifest).is_success
        assert client.post(path, json=manifest).status_code == 409
    custom = example("ambulatorio.json")
    for bad in (
        {"script": "x"},
        {"actions": ["pause"]},
        {"items": [{"type": "events", "uf": "ZZ"}]},
        {"items": [{"type": "script"}]},
        {"format": "v0"},
    ):
        assert client.post(path + "/validate", json=custom | bad).status_code == 422
    assert client.post(path, json=custom).status_code == 201
    assert client.post(path, json=custom).status_code == 409
    assert client.post(another + "/solutions/ambulatorio/app").status_code == 404
    assert client.post(path + "/ambulatorio/app").status_code == 201
    app_view = client.get(root + "/views?kind=application").json()[0]
    assert not app_view["shared"] and app_view["items"][1]["sector"] == "ambulatorio"
    twin = unit(client, root, "Testando", sector="ambulatorio")
    pause = {"action": "pause", "version": 1, "note": "Turno"}
    assert client.post(root + f"/twins/{twin['id']}/actions?commit=true", json=pause).status_code == 403
    assert client.get(path).json()[-1]["manifest"] == custom


def test_shelter_exercise(client):
    root = project(client, "Treinamento")
    path = root + "/solutions"
    model = example("abrigos.json")
    inputs = model["exercise"]
    for bad in (
        {"exercise": inputs | {"start": 8}},
        {"exercise": inputs | {"capacity": -1}},
        {"exercise": inputs | {"address": "teste"}},
        {"actions": ["measure", "transfer"]},
        {"source": "saude"},
    ):
        assert client.post(path + "/validate", json=model | bad).status_code == 422
    assert client.post(path, json=model).status_code == 201
    assert client.get(root + "/twins").json() == []
    data = dict(name="Treino", sector=model["key"], capacity=80, demand=70, note="Fictício")
    assert client.post(root + "/twins", json=data | {"entity": "uf:PA"}).status_code == 422
    twin = unit(client, root, **data)
    assert twin["context"]["exercise"]
    endpoint = root + f"/twins/{twin['id']}/simulate"
    args = {k: inputs[k] for k in ("growth", "days", "start", "addition")}
    res = client.post(endpoint, json=dict(args, version=1, outage=0)).json()
    assert (res["baseline"], res["peak"], res["critical"]) == (19, 2, 1)
    assert [r["demand"] for r in res["days"]] == [74, 78, 82, 86, 90, 94, 99]
    plan = dict(
        priority="high",
        title="Registro de teste",
        note="Não misturar com dados reais",
        assignee="Teste",
        due="2027-01-14",
        source=dict(kind="twin", id=twin["id"], version=1),
    )
    blocked = client.post(root + "/plans", json=plan)
    assert blocked.status_code == 422 and "fictícios" in blocked.text


def test_transfers(client):
    a, b = project(client, "Operações"), project(client, "Outro projeto")
    start = unit(client, a, "Origem", entity="uf:PA", demand=110)
    assert start["context"]["entity"] == "uf:PA"
    dest = unit(client, a, "Destino")
    wrong = unit(client, a, "Fábrica", sector="industria")
    external = unit(client, b, "Externa")
    path = a + f"/twins/{start['id']}"
    tx = {
        "version": 1,
        "action": "transfer",
        "target": dest["id"],
        "target_version": 1,
        "amount": 12,
        "note": "Teste",
    }
    commit = path + "/actions?commit=true"
    for fields, status in [
        ({"target": external["id"]}, 404),
        ({"target": wrong["id"]}, 422),
        ({"target_version": 2}, 409),
        ({"amount": 21}, 422),
        ({"amount": 0}, 422),
    ]:
        assert client.post(commit, json=tx | fields).status_code == status
    change = client.post(path + "/actions", json=tx).json()
    assert not change["committed"]
    assert len(client.get(path + "/records").json()) == 1
    assert client.post(commit, json=tx).json()["after"] == change["after"]
    assert client.post(commit, json=tx).status_code == 409
    rows = client.get(a + "/twins?sector=saude").json()
    assert [(r["demand"], r["version"]) for r in rows] == [(92, 2), (98, 2)]
    for row in rows:
        entry = client.get(a + f"/twins/{row['id']}/records").json()[0]
        assert entry["kind"] == "transfer" and entry["after"] == change["after"] and entry["actor"] == "local"
    for version, action in enumerate(["pause", "resume"], 2):
        res = client.post(commit, json=dict(version=version, action=action, note="Turno")).json()
        assert res["after"][0]["active"] == (action == "resume")


def test_facility_twin(client):
    root = project(client, "Unidades")
    other = project(client, "Segunda organização")
    profile = dict(name="Matriz", kind="company", uf="PA", lat=-1.45, lon=-48.5, radius=12)
    row = client.post(root + "/facilities", json=profile).json()
    facility = row["id"]
    body = dict(name="Teste", sector="energia", capacity=3, demand=1, note="Exemplo", facility=facility)
    assert client.post(other + "/twins", json=body).status_code == 404
    twin = client.post(root + "/twins", json=body).json()
    assert twin["context"]["origin"] == "Matriz" and twin["context"]["uf"] == "PA"
    assert client.delete(root + f"/facilities/{facility}?version={row['version']}").status_code == 409


def test_scenario_and_access(client, monkeypatch):
    a, b = project(client, "Simulação"), project(client, "Privado")
    twin = unit(client, a, "Unidade", demand=100)
    path = a + f"/twins/{twin['id']}"
    data = dict(version=1, days=3, start=2, growth=10, outage=10, addition=50, name="Teste")
    save = path + "/simulate?save=true"
    result = client.post(save, json=data).json()
    assert result["peak"] == 20 and result["critical"] == 1 and result["baseline"] == 34
    assert result["days"][1]["capacity"] == 140
    assert client.get(a + "/twins").json() == [twin]
    assert client.get(path + "/records").json()[0]["scenario"] == result
    assert client.post(save, json=dict(data, days=1)).status_code == 422
    assert client.put(a + "/members", json={"username": "lia", "role": "viewer"}).is_success
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("lia", ["analyst"]))
    for suffix in ("/twins", "/health-batches", "/solutions", "/sector-data/energia"):
        assert client.get(b + suffix).status_code == 404
        assert client.get(a + suffix).is_success
    assert client.post(path + "/simulate", json=data).is_success
    assert client.post(save, json=data).status_code == 403
    assert (
        client.post(path + "/actions", json=dict(action="pause", version=1, note="Teste")).status_code == 403
    )
    assert client.post(a + "/solutions", json=example("ambulatorio.json")).status_code == 403


def test_health(client):
    a, b = project(client, "Indicadores"), project(client, "Particular")
    path = a + "/health-batches"
    rows = client.get(a + "/sector-data/saude").json()["rows"]
    assert len(rows) == 5571
    assert sum(r["values"]["unidades"] for r in rows) == 479574
    assert sum(len(r["hospitals"]) for r in rows) == 6574
    assert sum(r["values"]["ubs"] for r in rows) == 43596
    assert sum(r["values"]["gerais"] for r in rows) == 5530
    rows = client.get(a + "/sector-data/saude?year=2015").json()["rows"]
    assert len(rows) == 5570 and sum(r["values"]["unidades"] for r in rows) == 360177
    batch = dict(
        period="2025-02",
        source="Exemplo",
        csv="municipio;leitos;gastos;populacao\n1501402;10;52,17;5000\n5101837;0;;",
    )
    for csv in [
        "municipio;nome\n150140;Fulano",
        "municipio;leitos\n150140;1\n1501402;2",
        "municipio;leitos\n1501400;3",
        "municipio;leitos;leitos_sus\n150140;20;30",
        "municipio;leitos\n150140;-1",
    ]:
        assert client.post(path, json=dict(batch, csv=csv)).status_code == 422
    sample = client.post(path, json=batch).json()
    assert sample["count"] == 2 and not client.get(path).json()
    assert sample["sample"][0]["values"]["cobertura"] == 2
    assert sample["sample"][1]["values"] == {"leitos": 0}
    item = client.post(path + "?commit=true", json=batch).json()
    assert item["checksum"] == sample["checksum"]
    assert client.post(path + "?commit=true", json=batch).status_code == 409
    endpoint = f"/sector-data/saude?batch={item['id']}"
    assert client.get(a + endpoint).json()["rows"] == sample["sample"]
    assert client.get(b + endpoint).status_code == 404


@respx.mock
def test_sector_connectors(client, db):
    root = project(client, "Séries")
    series = [{"localidade": {"id": uf}, "serie": {"2024": "1"}} for uf in sectors.STATES]
    series[0]["serie"]["2024"] = "..."
    result = {"classificacoes": [{"id": "81", "categoria": {"2713": "soja"}}], "series": series}
    soy = respx.get(url__startswith=sectors.IBGE + "/v3/agregados/1612")
    soy.respond(json=[{"id": "214", "resultados": [result]}])
    data = [
        {"id": k, "res": [{"localidade": "150140", "res": {"2005": "-", "2009": "14"}}]} for k in sectors.AMS
    ]
    respx.get(url__startswith=sectors.IBGE + "/v1/pesquisas").respond(json=data)
    index = {
        "classificacoes": [{"id": "544", "categoria": {"129314": "indústria"}}],
        "series": [{"localidade": {"id": "15"}, "serie": {"202601": "102.5"}}],
    }
    respx.get(url__startswith=sectors.IBGE + "/v3/agregados/8888").respond(
        json=[{"id": "12606", "resultados": [index]}]
    )
    with httpx.Client() as http:
        context = IngestContext(db, http)
        assert sectors.soy(context, {})["observacoes"] == 26
        assert sectors.ams(context, {"municipio": "1501402"})["observacoes"] == 8
        assert sectors.industry(context, {})["observacoes"] == 1
        db.commit()
        assert client.get(root + "/sector-data/industria").json()["rows"][0]["values"]["value"] == 102.5
        assert client.get(root + "/sector-data/saude?year=2009").json()["rows"][0]["values"]["leitos"] == 14
        with pytest.raises(ValueError):
            sectors.industry(context, {"periodo": "2024123"})
        with pytest.raises(ValueError):
            sectors.ams(context, {"municipio": "1501405"})


def test_sdk(client, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "sdk" / "python"))
    from mirante import Mirante

    project_id = int(project(client, "SDK").split("/")[-1])

    def dispatch(request):
        response = client.request(
            request.method, str(request.url), content=request.content, headers=dict(request.headers)
        )
        return httpx.Response(response.status_code, content=response.content)

    with Mirante("http://testserver", project_id, transport=httpx.MockTransport(dispatch)) as sdk:
        assert len(sdk.solutions()) == 7
        assert sdk.save_view(example("coleta-soja.json"))["shared"]
        assert sdk.install(sdk.validate(example("ambulatorio.json")))["key"] == "ambulatorio"
        assert sdk.create_app("ambulatorio")["id"]
        twin = sdk.create_twin(name="Consultas", capacity=40, demand=48, note="Teste", sector="ambulatorio")
        assert sdk.simulate(twin, addition=8)["peak"] == 0
        assert not sdk.action(twin, "measure", "Conferência", capacity=48, demand=48)["committed"]
        assert len(sdk.records(twin)) == 1
