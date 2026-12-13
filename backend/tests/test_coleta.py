"""Pedidos de observação: plano de passagens por pergunta, evidências, cenas do STAC do INPE e ciclo do pedido."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from fastapi import HTTPException

from app.config import get_settings
from app.connectors import tempo_real
from app.models import Event, IngestionRun
from app.platform_models import Track
from app.services import coleta, cop, ingest, orbits

ISS = {"OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "EPOCH": "2019-12-09T16:38:29.363424",
       "MEAN_MOTION": 15.50103472, "ECCENTRICITY": 0.0007417, "INCLINATION": 51.6439, "RA_OF_ASC_NODE": 211.2001,
       "ARG_OF_PERICENTER": 17.6667, "MEAN_ANOMALY": 85.6398, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U",
       "NORAD_CAT_ID": 25544, "ELEMENT_SET_NO": 999, "REV_AT_EPOCH": 20248, "BSTAR": 3.8792e-05,
       "MEAN_MOTION_DOT": 1.764e-05, "MEAN_MOTION_DDOT": 0}
BRASILIA = {"type": "Polygon", "coordinates": [[[-48.5, -16.3], [-47.3, -16.3], [-47.3, -15.3], [-48.5, -15.3],
                                                [-48.5, -16.3]]]}
NOW = datetime(2019, 12, 9, 16, 38, tzinfo=UTC)
SEARCH = f"{get_settings().stac_url}/search"


def _seed_satellites(db):
    # Elementos orbitais da ISS com fichas de sensores diferentes: o que importa aqui é a lógica de utilidade.
    for norad, info in ((39634, orbits.CATALOG[39634]), (25994, orbits.CATALOG[25994])):
        db.merge(Track(id=f"satelite:{norad}", kind="satelite", label=info["nome"], source="teste", live={},
                       markings=[], static={**info, "norad": norad, "omm": ISS}))
    db.merge(Event(id="foco:teste-df", kind="fire", title="Foco de calor de teste", lat=-15.8, lon=-47.9,
                   occurred_at=NOW - timedelta(days=2), source="teste"))
    db.commit()


def _area(client, name="Área de observação"):
    r = client.post("/api/cop/areas", json={"name": name, "kind": "aoi", "geometry": BRASILIA})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_plan_picks_sensors_by_question(client, db, monkeypatch):
    _seed_satellites(db)
    monkeypatch.setattr(cop, "now", lambda: NOW)
    area = _area(client)
    fire = client.post("/api/cop/observacao/planejar", json={"area_id": area, "pergunta": "fogo", "horas": 48})
    assert fire.status_code == 200, fire.text
    p = fire.json()
    names = {o["satelite"] for o in p["oportunidades"]}
    assert "Terra" in names and "Sentinel-1A" not in names  # radar não responde a foco de calor
    night = [o for o in p["oportunidades"] if o["elevacao_sol"] <= 10]
    assert night and all(o["util"] and "térmicas" in o["motivo"] for o in night)
    assert p["evidencias"]["eventos"] == {"fire": 1} and p["evidencias"]["ultimo_evento"]["id"] == "foco:teste-df"
    assert p["primeira_util"]["termico"]["satelite"] == "Terra" and p["catalogos"]
    day = p["primeira_util"]["optico"]
    assert day is None or day["elevacao_sol"] > 10  # o primeiro óptico útil é sempre de dia

    flood = client.post("/api/cop/observacao/planejar",
                        json={"area_id": area, "pergunta": "alagamento", "horas": 48}).json()
    radar = [o for o in flood["oportunidades"] if o["satelite"] == "Sentinel-1A"]
    assert radar and all(o["util"] for o in radar)
    optical_night = [o for o in flood["oportunidades"] if o["satelite"] == "Terra" and o["elevacao_sol"] <= 10]
    assert all(not o["util"] for o in optical_night)  # sem pergunta térmica, óptico à noite não serve

    ships = client.post("/api/cop/observacao/planejar",
                        json={"area_id": area, "pergunta": "embarcacoes", "horas": 24}).json()
    assert ships["evidencias"]["trilhas"]["tipo"] == "embarcacao"
    assert client.post("/api/cop/observacao/planejar", json={"area_id": 999999, "pergunta": "fogo"}).status_code == 404


def _stac_item(item_id, collection, cloud=None):
    props = {"datetime": "2026-12-11T13:57:49Z"}
    if cloud is not None:
        props["eo:cloud_cover"] = cloud
    return {"type": "Feature", "id": item_id, "collection": collection, "properties": props,
            "assets": {"thumbnail": {"href": f"https://data.inpe.br/bdc/data/{item_id}.png"}},
            "links": [{"rel": "self", "href": f"https://data.inpe.br/bdc/stac/v1/collections/{collection}/items/{item_id}"}]}


@respx.mock
def test_request_lifecycle_with_stac_deliveries(client, db, monkeypatch):
    monkeypatch.setattr(cop, "now", lambda: datetime(2026, 12, 11, 12, tzinfo=UTC))
    _seed_satellites(db)
    area = _area(client, "Área do pedido")
    r = client.post("/api/cop/pedidos", json={"area_id": area, "pergunta": "desmatamento", "horas": 24,
                                              "nuvens_max": 50, "nota": "Conferir alerta DETER recente."})
    assert r.status_code == 201, r.text
    req = r.json()
    assert req["status"] == "planejado" and req["plano"]["pergunta"] == "desmatamento" and req["history"]

    route = respx.post(SEARCH).mock(return_value=httpx.Response(200, json={"context": {"matched": 3}, "features": [
        _stac_item("S2C_MSIL2A_20261211T135749_N0513_R067_T22MCB", "S2_L2A-1", cloud=91.5),
        _stac_item("S1D_IW_GRDH_1SDV_20261213T090606", "sentinel-1-grd-bundle-1"),
        _stac_item("CBERS_4A_WPM_20261207_216_117_L2", "CB4A-WPM-L2-DN-1")]}))
    monkeypatch.setattr(cop, "now", lambda: datetime(2026, 12, 11, 14, tzinfo=UTC))
    c = client.post(f"/api/cop/pedidos/{req['id']}/conferir")
    assert c.status_code == 200, c.text
    out = c.json()
    sent = json.loads(route.calls.last.request.content)
    assert sent["intersects"] == BRASILIA and "sentinel-1-grd-bundle-1" in sent["collections"]
    assert out["novas"] == 3 and out["pedido"]["status"] == "planejado"
    by_id = {d["id"]: d for d in out["pedido"]["entregas"]}
    s2 = by_id["S2C_MSIL2A_20261211T135749_N0513_R067_T22MCB"]
    assert s2["satelite"] == "Sentinel-2C" and s2["nuvens"] == 91.5 and s2["util"] is False
    assert by_id["S1D_IW_GRDH_1SDV_20261213T090606"]["satelite"] == "Sentinel-1D"
    assert by_id["CBERS_4A_WPM_20261207_216_117_L2"]["resolucao_m"] == 8
    assert client.post(f"/api/cop/pedidos/{req['id']}/conferir").json()["novas"] == 0  # sem duplicar

    bad = client.post(f"/api/cop/pedidos/{req['id']}/entregas",
                      json={"satelite": "Drone", "data": "2026-12-12T10:00:00Z", "link": "http://x.test"})
    assert bad.status_code == 422
    manual = client.post(f"/api/cop/pedidos/{req['id']}/entregas",
                         json={"satelite": "Sobrevoo", "tipo": "aereo", "data": "2026-12-12T10:00:00Z",
                               "link": "https://exemplo.gov.br/relatorio", "nota": "Fotos do sobrevoo."}).json()
    assert manual["entregas"][-1]["fonte"] == "registro manual" and manual["entregas"][-1]["id"] == "manual:4"

    assert manual["status"] == "planejado"
    review = {"status": "atendido", "version": manual["version"]}
    url = f"/api/cop/pedidos/{req['id']}/transicao"
    assert client.post(url, json=review).status_code == 422
    reviewed = client.post(url, json={**review, "note": "Corte confirmado no sobrevoo."}).json()
    assert reviewed["status"] == "atendido"
    v = reviewed["version"]
    assert client.post(f"/api/cop/pedidos/{req['id']}/transicao",
                       json={"status": "encerrado", "version": v - 1}).status_code == 409
    assert client.post(f"/api/cop/pedidos/{req['id']}/transicao",
                       json={"status": "cancelado", "version": v}).status_code == 422
    done = client.post(f"/api/cop/pedidos/{req['id']}/transicao",
                       json={"status": "encerrado", "version": v, "note": "Corte confirmado."})
    assert done.status_code == 200 and done.json()["status"] == "encerrado"
    assert any(p["id"] == req["id"] for p in client.get("/api/cop/pedidos", params={"status": "encerrado"}).json())

    respx.post(SEARCH).mock(return_value=httpx.Response(503))
    other = client.post("/api/cop/pedidos", json={"area_id": area, "pergunta": "mudanca", "horas": 12}).json()
    assert client.post(f"/api/cop/pedidos/{other['id']}/conferir").status_code == 502
    assert coleta.check_open(db) == 0  # a rotina registra a falha e segue


@respx.mock
def test_celestrak_by_name_and_profiles(client, db):
    assert orbits.describe(0, "SENTINEL-2C")["tipo"] == "optico"
    assert orbits.describe(0, "SENTINEL-1B")["tipo"] == "inativo"
    assert orbits.describe(0, "SENTINEL-1C")["tipo"] == "radar"
    assert orbits.describe(0, "OBJETO X")["tipo"] == "outro"
    assert orbits.describe(39634, "SENTINEL-1A")["nome"] == "Sentinel-1A"
    s2c = {**ISS, "OBJECT_NAME": "SENTINEL-2C", "NORAD_CAT_ID": 60989, "OBJECT_ID": "2024-157A"}
    s1a = {**ISS, "OBJECT_NAME": "SENTINEL-1A", "NORAD_CAT_ID": 39634, "OBJECT_ID": "2014-016A"}
    respx.get(tempo_real.CELESTRAK).mock(return_value=httpx.Response(200, json=[s2c, s1a]))
    run = ingest.start_run(db, "celestrak_satelites", {"nomes": "SENTINEL", "pausa": 0}, "teste")
    assert ingest.execute_run(run.id)
    db.expire_all()
    res = db.get(IngestionRun, run.id)
    assert res.status == "success", res.message
    assert res.stats["satelites"] == 2
    assert db.get(Track, "satelite:60989").static["resolucao_m"] == 10
    assert db.get(Track, "satelite:39634").label == "Sentinel-1A"


def test_question_catalog(client):
    q = client.get("/api/cop/observacao/perguntas").json()
    assert set(q) == set(coleta.QUESTIONS) and "termico" in q["fogo"]["sensores"]
    assert coleta.capabilities(orbits.CATALOG[37849]) == {"optico", "termico"}
    with pytest.raises(HTTPException):
        coleta.plan(None, None, None, "desconhecida")  # type: ignore[arg-type]
