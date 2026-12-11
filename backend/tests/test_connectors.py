from datetime import UTC, datetime

import httpx
import respx
from sqlalchemy import select

from app.models import Entity, Event, IngestionRun, Observation
from app.services import ingest

NOW = datetime.now(UTC)


def _run(db, key, params=None):
    run = ingest.start_run(db, key, params or {}, "teste")
    ingest.execute_run(run.id)
    db.expire_all()
    return db.get(IngestionRun, run.id)


@respx.mock
def test_usgs(db):
    respx.get(url__regex=r"https://earthquake\.usgs\.gov/.*").mock(return_value=httpx.Response(200, json={
        "features": [{"id": "us7000abc", "properties": {"mag": 5.6, "place": "Peru", "time": int(NOW.timestamp() * 1000),
                                                       "title": "M 5.6 - Peru", "url": "https://x"},
                      "geometry": {"type": "Point", "coordinates": [-75.0, -10.0, 30.0]}}]}))
    run = _run(db, "usgs_terremotos")
    assert run.status == "success", run.message
    ev = db.get(Event, "usgs:us7000abc")
    assert ev.magnitude == 5.6 and ev.lat == -10.0


@respx.mock
def test_bcb_with_retry(db, monkeypatch):
    monkeypatch.setattr("app.connectors.base.time.sleep", lambda s: None)
    route = respx.get(url__regex=r"https://api\.bcb\.gov\.br/.*bcdata\.sgs\.432/.*")
    route.side_effect = [httpx.Response(200, text="<html>erro</html>"),
                         httpx.Response(200, json=[{"data": "01/12/2026", "valor": "13.75"},
                                                   {"data": "02/12/2026", "valor": "13.50"}])]
    run = _run(db, "bcb_sgs", {"series": "432"})
    assert run.status == "success", run.message
    vals = sorted(o.value for o in db.scalars(select(Observation).where(Observation.indicator == "bcb.selic")))
    assert vals == [13.5, 13.75]


@respx.mock
def test_inpe_csv(db):
    csv = ("id,lat,lon,data_hora_gmt,satelite,municipio,estado,pais,municipio_id,estado_id,pais_id,"
           "numero_dias_sem_chuva,precipitacao,risco_fogo,bioma,frp\n"
           f"abc-1, -3.20, -51.70,{NOW:%Y-%m-%d %H:%M:%S},GOES-19,ALTAMIRA,PARÁ,Brasil,1,15,33,4,0.0,0.9,Amazônia,120.5\n"
           f"abc-2, -3.21, -51.71,{NOW:%Y-%m-%d %H:%M:%S},GOES-19,ALTAMIRA,PARÁ,Brasil,1,15,33,4,0.0,0.9,Amazônia,80\n")
    respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*").mock(
        side_effect=lambda req: httpx.Response(200, text=csv) if NOW.strftime("%Y%m%d") in str(req.url)
        else httpx.Response(404))
    run = _run(db, "inpe_queimadas", {"dias": 1})
    assert run.status == "success", run.message
    ev = db.get(Event, "inpe:abc-1")
    assert ev.entity_id == "uf:PA" and ev.properties["bioma"] == "Amazônia"
    # Belo Monte fica a poucos km: o score de risco deve refletir os focos
    risk = db.get(Entity, "usina:belo_monte")
    from app.services.risk import score_one
    result = score_one(db, risk.id)
    assert result["evidencias"]["focos_proximos"] == 2
    assert result["score"] > 0 and result["nivel"] != "sem dados"
    assert score_one(db, "porto:santos")["score"] is None


@respx.mock
def test_ibge_municipios(db):
    respx.get(url__regex=r".*/localidades/estados/AC/municipios").mock(return_value=httpx.Response(200, json=[
        {"id": 1200401, "nome": "Rio Branco", "microrregiao": {"nome": "Rio Branco", "mesorregiao": {
            "UF": {"sigla": "AC"}}}},
        {"id": 1200999, "nome": "Novo Município", "microrregiao": None,
         "regiao-imediata": {"regiao-intermediaria": {"UF": {"sigla": "AC"}}}},
    ]))
    run = _run(db, "ibge_municipios", {"uf": "AC"})
    assert run.status == "success", run.message
    assert db.get(Entity, "municipio:1200999").properties["uf"] == "AC"


def test_planned_connector_is_rejected(client):
    r = client.post("/api/connectors/datasus/run", json={})
    assert r.status_code == 400


def test_connector_catalog(client):
    cat = {c["key"]: c for c in client.get("/api/connectors").json()}
    assert cat["inpe_queimadas"]["status"] == "ready"
    assert cat["transparencia"]["status"] == "requires_key"


@respx.mock
def test_siconfi_pages_and_unique_municipalities(db):
    route = respx.get(url__regex=r"https://apidatalake\.tesouro\.gov\.br/.*")
    belem = {"esfera": "M", "uf": "PA", "cod_ibge": 1501402}
    route.side_effect = [
        httpx.Response(200, json={"items": [belem, {"esfera": "E", "uf": "PA", "cod_ibge": 15}], "hasMore": True}),
        httpx.Response(200, json={"items": [belem, {"esfera": "M", "uf": "RJ", "cod_ibge": 3304557}], "hasMore": False}),
    ]
    run = _run(db, "tesouro_entes")
    assert run.status == "success", run.message
    assert route.calls[1].request.url.params["offset"] == "2"
    rows = db.scalars(select(Observation).where(Observation.indicator == "tesouro.municipios_siconfi"))
    assert {row.entity_id: row.value for row in rows} == {"uf:PA": 1, "uf:RJ": 1, "pais:BR": 2}


@respx.mock
def test_feriados_repeat_and_wrong_year(db):
    route = respx.get("https://brasilapi.com.br/api/feriados/v1/2026")
    day = {"date": "2026-01-01", "name": "Confraternização Universal", "type": "national"}
    route.mock(return_value=httpx.Response(200, json=[day, day]))
    for _ in range(2):
        run = _run(db, "brasilapi_feriados", {"ano": "2026"})
        assert run.status == "success" and run.stats["feriados"] == 1
    event = db.get(Event, "brasilapi:2026-01-01")
    assert event.entity_id == "pais:BR" and event.properties["data"] == day["date"]
    route.mock(return_value=httpx.Response(200, json=[{**day, "date": "2025-01-01"}]))
    assert _run(db, "brasilapi_feriados", {"ano": "2026"}).status == "error"
    assert db.get(Event, "brasilapi:2025-01-01") is None
