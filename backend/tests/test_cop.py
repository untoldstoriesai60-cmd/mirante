"""Quadro operacional: geometria, trilhas, geocercas, exercício, satélites, rotas, DETER e fluxo ao vivo."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select

from app.auth import User
from app.connectors import tempo_real
from app.models import Entity, Event, IngestionRun
from app.platform_models import CopAlert, Route, Track
from app.services import cop, environment, exercise, geo, identity, ingest, orbits

ISS = {"OBJECT_NAME": "ISS (ZARYA)", "OBJECT_ID": "1998-067A", "EPOCH": "2019-12-09T16:38:29.363424",
       "MEAN_MOTION": 15.50103472, "ECCENTRICITY": 0.0007417, "INCLINATION": 51.6439, "RA_OF_ASC_NODE": 211.2001,
       "ARG_OF_PERICENTER": 17.6667, "MEAN_ANOMALY": 85.6398, "EPHEMERIS_TYPE": 0, "CLASSIFICATION_TYPE": "U",
       "NORAD_CAT_ID": 25544, "ELEMENT_SET_NO": 999, "REV_AT_EPOCH": 20248, "BSTAR": 3.8792e-05,
       "MEAN_MOTION_DOT": 1.764e-05, "MEAN_MOTION_DDOT": 0}
SQUARE = {"type": "Polygon", "coordinates": [[[-50, -12], [-48, -12], [-48, -10], [-50, -10], [-50, -12]]]}


def collect(db, key, **params):
    run = ingest.start_run(db, key, params, "teste")
    assert ingest.execute_run(run.id)
    db.expire_all()
    return db.get(IngestionRun, run.id)


def test_geometry_helpers():
    assert 355 < geo.haversine((-23.55, -46.63), (-22.91, -43.17)) < 362  # São Paulo–Rio
    assert geo.geohash(42.6, -5.6, 5) == "ezs42"
    assert geo.contains(SQUARE, -11, -49) and not geo.contains(SQUARE, -9, -49)
    one_degree = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}
    assert 12200 < geo.area_km2(one_degree) < 12500
    assert geo.centroid(SQUARE) == pytest.approx((-11, -49), abs=1e-6)
    line = [(-10.0, -50.0 + i * 0.01) for i in range(200)]
    assert len(geo.simplify(line, 0.5)) == 2
    lat, lon = geo.destination((0, 0), 90, 111.2)
    assert abs(lat) < 1e-6 and lon == pytest.approx(1.0, abs=0.01)
    assert geo.distance_to_line((-11, -49), [(-12, -50), (-10, -50)]) == pytest.approx(109, abs=2)
    with pytest.raises(ValueError):
        geo.validate_polygon({"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [0, 0]]]})


def test_observations_geofence_squawk_history_and_snapshot(client, db):
    area = client.post("/api/cop/areas", json={"name": "Área restrita de teste", "kind": "exclusao", "geometry": SQUARE,
                                                "rules": {"alertar_entrada": True, "alertar_saida": True}})
    assert area.status_code == 201, area.text
    t0 = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    obs = [{"id": "aeronave:teste01", "label": "TST01", "t": (t0 + timedelta(minutes=i)).isoformat(),
            "lat": -9.5 - i * 0.6, "lon": -49.0, "speed": 600, "heading": 180,
            "live": {"squawk": "7700" if i == 3 else "2000"}} for i in range(6)]
    r = client.post("/api/cop/observacoes", json=obs)
    assert r.status_code == 201 and r.json()["observacoes"] == 6
    alerts = [a for a in db.scalars(select(CopAlert)) if "aeronave:teste01" in a.track_ids]
    kinds = {a.kind for a in alerts}
    assert {"geocerca_entrada", "geocerca_saida", "squawk"} <= kinds
    # Reenviar a mesma observação não duplica pontos nem alertas.
    client.post("/api/cop/observacoes", json=obs)
    hist = client.get("/api/cop/trilhas/aeronave:teste01/historico",
                      params={"inicio": t0.isoformat(), "fim": (t0 + timedelta(hours=1)).isoformat()}).json()
    assert len(hist["points"]) == 6
    snap = client.get("/api/cop/instante", params={"t": (t0 + timedelta(minutes=2, seconds=30)).isoformat()}).json()
    me = next(s for s in snap if s["id"] == "aeronave:teste01")
    assert me["lat"] == pytest.approx(-11.0, abs=0.01) and len(me["trail"]) >= 3
    found = client.get("/api/cop/busca", params={"q": "TST01"}).json()
    assert found["trilhas"][0]["id"] == "aeronave:teste01"
    inside = client.get(f"/api/cop/areas/{area.json()['id']}/conteudo",
                        params={"inicio": t0.isoformat(), "fim": (t0 + timedelta(hours=1)).isoformat()}).json()
    assert inside["area"]["area_km2"] > 40000
    first = next(a for a in alerts if a.kind == "geocerca_entrada")
    bad = client.post(f"/api/cop/alertas/{first.id}", json={"status": "resolvido", "version": first.version})
    assert bad.status_code == 422
    ok = client.post(f"/api/cop/alertas/{first.id}",
                     json={"status": "resolvido", "version": first.version, "note": "Voo autorizado pelo controle"})
    assert ok.status_code == 200 and ok.json()["history"][-1]["acao"] == "resolvido"
    stale = client.post(f"/api/cop/alertas/{first.id}", json={"status": "novo", "version": first.version})
    assert stale.status_code == 409
    client.delete(f"/api/cop/areas/{area.json()['id']}")


def test_exercise_generates_labeled_alerts(client, db):
    r = client.post("/api/cop/exercicio", params={"minutos": 30})
    assert r.status_code == 201, r.text
    begin = cop.parse_time(r.json()["inicio"])
    for minute in range(31, 81):
        exercise.tick(db, begin + timedelta(minutes=minute))
    out = cop.periodic_alerts(db, begin + timedelta(minutes=80))
    assert out["lacunas"] >= 1 and out["encontros"] >= 1
    alerts = [a for a in db.scalars(select(CopAlert).where(CopAlert.simulated.is_(True)))]
    kinds = {a.kind for a in alerts}
    assert {"squawk", "geocerca_entrada", "lacuna_ais", "encontro"} <= kinds
    assert all(a.title.startswith("[EXERCÍCIO]") for a in alerts)
    live = client.get("/api/cop/trilhas", params={"idade_min": 10080}).json()
    assert any(t["simulated"] for t in live)
    real_only = client.get("/api/cop/trilhas", params={"idade_min": 10080, "simuladas": False}).json()
    assert not any(t["simulated"] for t in real_only)
    state = client.get("/api/cop/estado").json()
    assert state["exercicio"]["ativo"] is True
    stopped = client.delete("/api/cop/exercicio").json()
    assert stopped["trilhas"] == len(exercise.PLANS)
    assert db.scalar(select(CopAlert).where(CopAlert.simulated.is_(True))) is None


def test_satellite_position_footprint_and_passes(client, db):
    db.merge(Track(id="satelite:25544", kind="satelite", label="ISS", source="teste", live={}, markings=[],
                   static={**orbits.CATALOG[25544], "norad": 25544, "omm": ISS}))
    db.commit()
    r = client.get("/api/cop/satelites", params={"t": "2019-12-09T16:38:29Z", "orbita_min": 90}).json()
    iss = next(s for s in r["satelites"] if s["norad"] == 25544)
    assert iss["lat"] == pytest.approx(49.876, abs=0.05) and iss["lon"] == pytest.approx(-5.579, abs=0.05)
    assert 400 < iss["alt_km"] < 440 and iss["cobertura"]["type"] == "Polygon" and len(iss["orbita"]) > 80
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(cop, "now", lambda: datetime(2019, 12, 9, 16, 38, tzinfo=UTC))
        p = client.get("/api/cop/satelites/25544/passagens", params={"lat": -15.8, "lon": -47.9, "horas": 24}).json()
    assert p["passagens"] and {"inicio", "fim", "elevacao_sol", "imagem_util"} <= set(p["passagens"][0])
    assert 49 < orbits.sun_elevation(-15.8, -47.9, datetime(2026, 6, 21, 15, tzinfo=UTC)) < 52


def test_routes_analysis_and_four_eyes(client, db):
    area = client.post("/api/cop/areas", json={"name": "Restrita rota", "kind": "exclusao", "geometry": SQUARE}).json()
    db.add(Event(id="fire:teste-rota", kind="fire", title="Foco de teste", lat=-11.0, lon=-49.02,
                 occurred_at=cop.now(), source="teste", properties={}))
    db.commit()
    body = {"name": "Transporte de kits", "mode": "aereo", "buffer_km": 20, "departure": cop.now().isoformat(),
            "waypoints": [{"lat": -15.8, "lon": -47.9, "nome": "Brasília"},
                          {"lat": -11.0, "lon": -49.0, "nome": "Apoio", "permanencia_min": 30},
                          {"lat": -3.1, "lon": -60.0, "nome": "Manaus"}]}
    r = client.post("/api/cop/rotas", json=body)
    assert r.status_code == 201, r.text
    route = r.json()
    a = route["analysis"]
    assert 2000 < a["distancia_km"] < 2400 and len(a["pernas"]) == 2
    assert any(x["kind"] == "exclusao" for x in a["areas"])
    assert any(h["id"] == "fire:teste-rota" for h in a["ameacas"])
    rid = route["id"]
    route = client.post(f"/api/cop/rotas/{rid}/transicao", json={"status": "em_revisao", "version": route["version"]}).json()
    no_note = client.post(f"/api/cop/rotas/{rid}/transicao", json={"status": "aprovada", "version": route["version"]})
    assert no_note.status_code == 422
    skip = client.post(f"/api/cop/rotas/{rid}/transicao", json={"status": "concluida", "version": route["version"]})
    assert skip.status_code == 422
    ok = client.post(f"/api/cop/rotas/{rid}/transicao", json={
        "status": "aprovada", "version": route["version"], "note": "Autorização de sobrevoo nº 12/2026"})
    assert ok.status_code == 200 and ok.json()["reviewed_by"] == "local"
    pos = client.get(f"/api/cop/rotas/{rid}/posicao",
                     params={"t": (cop.parse_time(body["departure"]) + timedelta(minutes=30)).isoformat()}).json()
    assert pos["fase"] == "perna 1"
    # Quatro olhos para usuários com conta: quem criou não aprova.
    ana, bia = User("ana", ["analyst"]), User("bia", ["analyst"])
    data = {**body, "name": "Rota da Ana", "waypoints": body["waypoints"][:1] + body["waypoints"][2:]}
    mine = cop.save_route(db, ana, data)
    mine = cop.transition_route(db, ana, mine, "em_revisao", mine.version, "")
    with pytest.raises(Exception) as exc:
        cop.transition_route(db, ana, mine, "aprovada", mine.version, "Autorização de sobrevoo")
    assert exc.value.status_code == 403
    approved = cop.transition_route(db, bia, db.get(Route, mine.id), "aprovada", mine.version, "Conferida por Bia")
    assert approved.reviewed_by == "bia"
    client.delete(f"/api/cop/areas/{area['id']}")


@respx.mock
def test_deter_reference_layers_and_environmental_alerts(client, db):
    ti = {"type": "Feature", "properties": {"terrai_cod": 999, "terrai_nom": "TI Teste", "etnia_nome": "Etnia",
                                            "fase_ti": "Regularizada"},
          "geometry": {"type": "MultiPolygon", "coordinates": [[[[-56, -2], [-55, -2], [-55, -1], [-56, -1],
                                                                 [-56, -2]]]]}}
    deter_feat = {"type": "Feature", "id": "deter_amz.1", "properties": {
        "gid": "t1", "classname": "DESMATAMENTO_CR", "view_date": (cop.now() - timedelta(days=1)).date().isoformat(),
        "sensor": "AWFI", "satellite": "AMAZONIA-1", "areatotalkm": 0.5, "municipality": "obidos", "uf": "PA"},
        "geometry": {"type": "MultiPolygon", "coordinates": [[[[-55.52, -1.52], [-55.48, -1.52], [-55.48, -1.48],
                                                               [-55.52, -1.48], [-55.52, -1.52]]]]}}

    def wfs(request):
        layer = request.url.params["typeName"]
        feats = [ti] if "indigenous" in layer else [deter_feat] if "deter" in layer else []
        return httpx.Response(200, json={"type": "FeatureCollection", "features": feats})

    respx.get(tempo_real.TERRABRASILIS).mock(side_effect=wfs)
    ref = collect(db, "camadas_referencia", camada="terras_indigenas", regiao="amazonia_legal")
    assert ref.status == "success", ref.message
    assert ref.stats["poligonos"] == 1
    ent = db.get(Entity, "terra_indigena:999")
    assert ent.lat == pytest.approx(-1.5, abs=0.01) and ent.properties["etnia"] == "Etnia"
    d = collect(db, "deter", bioma="amazonia", dias=7)
    assert d.status == "success", d.message
    assert d.stats["alertas_deter"] == 1 and d.stats["cruzamento_alertas"] == 1
    alert = db.scalar(select(CopAlert).where(CopAlert.kind == "ambiental", CopAlert.dedup.like("amb:deter:%")))
    assert "TI Teste" in alert.title and alert.severity == "alta"
    geojson = client.get("/api/cop/eventos", params={"tipos": "deter", "dias": 7}).json()
    feat = next(f for f in geojson["features"] if f["id"] == "deter:amazonia:t1")
    assert feat["geometry"]["type"] in {"Polygon", "MultiPolygon"} and feat["properties"]["areas"][0]["name"] == "TI Teste"
    # Rodar de novo não duplica o alerta.
    assert environment.cross_events(db)["alertas"] == 0


@respx.mock
def test_live_connectors_opensky_celestrak_and_ais(client, db):
    now = int(cop.now().timestamp())
    respx.get(tempo_real.OPENSKY).mock(return_value=httpx.Response(200, json={"time": now, "states": [
        ["e48a3f", "TST7700 ", "Brazil", now, now, -47.9, -15.8, 10000.0, False, 230.0, 45.0, 0.0, None, 10100.0,
         "7700", False, 0, 4],
        ["e48a40", "", "Brazil", None, now, None, None, None, True, 0, 0, 0, None, None, None, False, 0]]}))
    r = collect(db, "opensky_estados")
    assert r.status == "success", r.message
    assert r.stats["aeronaves"] == 1
    tr = db.get(Track, "aeronave:e48a3f")
    assert tr.label == "TST7700" and tr.speed == pytest.approx(828.0) and tr.live["squawk"] == "7700"
    assert db.scalar(select(CopAlert).where(CopAlert.dedup.like("sq:aeronave:e48a3f:%"))) is not None

    respx.get(tempo_real.CELESTRAK).mock(return_value=httpx.Response(200, json=[ISS]))
    s = collect(db, "celestrak_satelites", catnr="25544")
    assert s.status == "success", s.message
    assert identity.lookup(db, "norad", "25544") == "satelite:25544"
    assert db.get(Entity, "satelite:25544").properties["periodo_min"] == pytest.approx(92.9, abs=0.1)

    items = tempo_real.ais_messages([
        {"MessageType": "ShipStaticData", "MetaData": {"MMSI": 710000001},
         "Message": {"ShipStaticData": {"Name": "NAVIO TESTE ", "CallSign": "PPXX", "ImoNumber": 9000001}}},
        {"MessageType": "PositionReport", "MetaData": {"MMSI": 710000001, "ShipName": "NAVIO TESTE",
                                                       "time_utc": "2026-12-13 10:00:00.123456 +0000 UTC"},
         "Message": {"PositionReport": {"Latitude": -23.9, "Longitude": -46.3, "Sog": 10.0, "TrueHeading": 511,
                                        "Cog": 120.0, "NavigationalStatus": 0}}}])
    assert items[0]["static"]["imo"] == 9000001 and items[0]["heading"] == 120.0
    assert items[0]["speed"] == pytest.approx(18.5) and items[0]["t"].minute == 0


def test_stream_once_and_layers(client):
    r = client.get("/api/cop/fluxo", params={"uma_vez": True})
    assert r.status_code == 200 and r.text.startswith("event: atualizacao")
    layers = client.get("/api/cop/camadas").json()
    assert layers["imagens"][0]["url"].startswith("https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/")
    assert "{z}" in layers["imagens"][0]["url"]
