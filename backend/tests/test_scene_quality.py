"""Triagem da observação da Terra com catálogo e máscaras em memória."""

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest
import respx
from rasterio.errors import NotGeoreferencedWarning
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from shapely.geometry import box, mapping

from app.config import get_settings
from app.services import cop, scene_quality

BASE = get_settings().stac_url
ITEM = "S2A_MSIL2A_20240508T132241_N0510_R038_T22JDM_20240508T201952"
SCL = "https://data.inpe.br/bdc/data/S2_L2A/v001/22/J/DM/2024/05/S2A_SCL.tif"
AREA = mapping(box(-51.3, -30.1, -51.1, -29.9))
DATE = datetime(2024, 5, 8, 13, 22, 41, tzinfo=UTC)


def feature(key=ITEM, collection="S2_L2A-1", geom=AREA, cloud=72.339511):
    return {"id": key, "collection": collection, "geometry": geom,
            "properties": {"eo:cloud_cover": cloud, "datetime": DATE.isoformat()},
            "assets": {"SCL": {"href": SCL}}}


def area_id(client):
    r = client.post("/api/cop/areas", json={"name": "Guaíba", "kind": "aoi", "geometry": AREA})
    assert r.status_code == 201
    return r.json()["id"]


def mask_bytes(rows):
    grid = np.array(rows, dtype="uint8")
    h, w = grid.shape
    with MemoryFile() as buf:
        with buf.open(driver="GTiff", count=1, dtype="uint8", height=h, width=w, crs="EPSG:4326",
                      transform=from_bounds(-51.3, -30.1, -51.1, -29.9, w, h)) as dst:
            dst.write(grid, 1)
        return buf.read()


def test_coverage_and_local_mask():
    assert scene_quality.coverage(AREA, None) == (None, None)
    assert scene_quality.coverage(AREA, mapping(box(-51, -31, -50, -30)))[0] == 0
    hole = box(-51.3, -30.1, -51.1, -29.9).difference(box(-51.25, -30.05, -51.15, -29.95))
    assert scene_quality.coverage(AREA, mapping(hole))[0] == pytest.approx(75, abs=0.01)
    raw = mask_bytes([[0, 3, 8, 9], [10, 4, 6, 5]])
    result = scene_quality.measure(raw, AREA)
    assert result["pixels"] == 7 and result["pixels_nuvens"] == 3
    assert result["nuvens"] == pytest.approx(300 / 7)
    assert result["sombra"] == pytest.approx(100 / 7)
    assert result["dados_pct"] == pytest.approx(87.5)
    with pytest.raises(ValueError):
        scene_quality.measure(mask_bytes([[0]]), AREA)


@respx.mock
def test_acervo_guaiba_and_pagination(client):
    # Borda sul aproximada do bloco 22JDN. A passagem traz dois blocos no mesmo instante.
    strip = mapping(box(-51.4, -29.91764, -51.0, -29.85))
    partial = feature(ITEM.replace("JDM", "JDN"), geom=strip, cloud=1.92)
    first = {"features": [partial, feature("igual", "landsat-2", cloud=None)], "context": {"matched": 4},
             "links": [{"rel": "next", "method": "POST", "href": BASE + "/search",
                        "body": {"page": 2, "intersects": {}}}]}
    second = {"features": [partial, feature(), feature("igual", "sentinel-1-grd-bundle-1", cloud=None)]}
    search = respx.post(BASE + "/search").mock(side_effect=[httpx.Response(200, json=f) for f in (first, second)])
    aid = area_id(client)
    result = client.get("/api/cop/observacao/cenas", params={"area_id": aid, "ate": "2024-05-15"}).json()
    sent = json.loads(search.calls.last.request.content)
    assert sent["page"] == 2 and sent["intersects"]["type"] == "Polygon"
    assert sent["datetime"] == "2024-05-01T00:00:00Z/2024-05-15T23:59:59Z"
    assert len(result["cenas"]) == result["encontradas"] == 4 and not result["parcial"]
    small, missing, full, radar = result["cenas"]
    assert small["cobertura"] == pytest.approx(8.82, abs=0.02) and small["triagem"] == "parcial"
    assert small["recorte"]["type"] == "Polygon"
    assert not missing["util"] and missing["triagem"] == "incerta"
    assert radar["triagem"] == "revisar"
    assert full["tem_scl"] and full["cobertura"] == 100 and full["triagem"] == "incerta"
    respx.get(f"{BASE}/collections/S2_L2A-1/items/{ITEM}").respond(json=feature())
    # 471 pixels de nuvem em 10.000, sem usar a rede nem armazenar imagens do catálogo no teste.
    raw = mask_bytes(np.where(np.arange(10000).reshape(100, 100) < 471, 9, 6))
    respx.get(SCL).respond(content=raw)
    measured = client.post("/api/cop/observacao/medir", json={"area_id": aid, "item_id": ITEM}).json()
    assert measured["scl"]["nuvens"] == 4.71 and measured["nuvens"] == 72.339511 and measured["util"]
    assert measured["scl"]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert measured["scl"]["previa_png"].startswith("iVBOR")
    assert datetime.fromisoformat(measured["consultada_em"]) > DATE


@respx.mock
def test_delivery_review_and_replanning(client, monkeypatch):
    clock = DATE - timedelta(hours=1)
    monkeypatch.setattr(cop, "now", lambda: clock)
    params = {"area_id": area_id(client), "pergunta": "alagamento", "cobertura_min": 75, "horas": 24}
    assert client.post("/api/cop/pedidos", json={**params, "cobertura_min": 101}).status_code == 422
    req = client.post("/api/cop/pedidos", json=params).json()
    url = f"/api/cop/pedidos/{req['id']}"
    assert client.post(url + "/medir", json={"item_id": ITEM}).status_code == 404
    clock += timedelta(hours=30)
    earlier = feature("anterior")
    earlier["properties"]["datetime"] = (DATE - timedelta(hours=2)).isoformat()
    late = feature("fora")
    late["properties"]["datetime"] = clock.isoformat()
    search = respx.post(BASE + "/search").respond(json={"features": [earlier, feature(), late]})
    assert client.post(url + "/conferir").json()["novas"] == 1
    stac = respx.get(f"{BASE}/collections/S2_L2A-1/items/{ITEM}")
    bad = feature()
    bad["assets"]["SCL"]["href"] = "https://outro.invalid/mascara.tif"
    stac.respond(json=bad)
    assert client.post(url + "/medir", json={"item_id": ITEM}).status_code == 502
    stac.respond(json=feature())
    respx.get(SCL).respond(content=mask_bytes([[6, 6], [0, 8]]))
    result = client.post(url + "/medir", json={"item_id": ITEM}).json()
    assert result["status"] == "planejado" and result["entregas"][0]["util"]
    assert result["history"][-1]["acao"] == "medição SCL"
    assert client.post(url + "/conferir").json()["pedido"]["entregas"][0]["scl"]["pixels"] == 3
    assert client.post(url + "/replanejar").json()["cobertura_min"] == 75
    client.post(url + "/conferir")
    assert json.loads(search.calls.last.request.content)["datetime"].startswith(clock.strftime("%Y-%m-%dT%H:%M:%SZ"))


@respx.mock
def test_disabled_catalog_and_incomplete_pages(client, monkeypatch):
    aid = area_id(client)
    endpoint = "/api/cop/observacao/cenas"
    page = {"features": [feature()], "links": [{"rel": "next", "body": {"page": 2}}]}
    route = respx.post(BASE + "/search").respond(json=page)
    partial = client.get(endpoint, params={"area_id": aid}).json()
    assert partial["parcial"] and len(partial["cenas"]) == 1 and route.call_count == 2
    monkeypatch.setattr(get_settings(), "stac_url", "")
    assert client.get(endpoint, params={"area_id": aid}).status_code == 409
    assert client.post("/api/cop/observacao/medir", json={"area_id": aid, "item_id": ITEM}).status_code == 409
    assert route.call_count == 2


TCI = SCL.replace("S2A_SCL", "S2A_TCI_20240508")


def _setup_color():
    item = feature()
    item["assets"]["TCI"] = {"href": TCI}
    respx.get(f"{BASE}/collections/S2_L2A-1/items/{ITEM}").respond(json=item)
    respx.get(SCL).respond(content=mask_bytes([[4, 6], [9, 8]]))
    return respx.get(TCI)


def _rgb(request):
    assert request.headers["range"] == "bytes=0-262143"
    with MemoryFile() as buf:
        with buf.open(driver="GTiff", count=3, dtype="uint8", height=4, width=4, crs="EPSG:4326",
                      transform=from_bounds(-51.3, -30.1, -51.1, -29.9, 4, 4)) as dst:
            dst.write(np.full((3, 4, 4), 110, dtype="uint8"))
        data = buf.read()
    return httpx.Response(206, content=data, headers={"Content-Range": f"bytes 0-{len(data) - 1}/{len(data)}"})


@respx.mock
def test_natural_color_is_optional_and_restricted(client):
    route = _setup_color()
    params = {"area_id": area_id(client), "item_id": ITEM}
    url = "/api/cop/observacao/medir"
    assert client.post(url, json={**params, "revisao": "0" * 64}).status_code == 409
    assert "rgb" not in client.post(url, json=params).json()["scl"]
    assert not route.called
    params["com_cor"] = True
    for response in [httpx.Response(200), httpx.Response(302, headers={"Location": "https://example.org/tif"}),
                     httpx.Response(206, headers={"Content-Range": "bytes 0-99/100"}, content=b"short")]:
        route.mock(return_value=response)
        scl = client.post(url, json=params).json()["scl"]
        assert "rgb_error" in scl and scl["nuvens"] == 50 and "rgb" not in scl
    route.mock(side_effect=_rgb)
    rgb = client.post(url, json=params).json()["scl"]["rgb"]
    data = base64.b64decode(rgb["png"])
    assert hashlib.sha256(data).hexdigest() == rgb["sha256"]
    with MemoryFile(data) as mem, pytest.warns(NotGeoreferencedWarning), mem.open() as ds:
        assert ds.read()[:, 255, 255].tolist() == [110, 110, 110, 255]


@respx.mock
def test_handover_sources_access_and_notes(client, db):
    from fastapi import HTTPException

    from app.auth import User
    from app.models import Project, ProjectMember
    from app.platform_models import AreaOfInterest
    from app.services import observation_briefs

    route = _setup_color().mock(side_effect=_rgb)
    area = client.post("/api/cop/areas", json={"name": "Plantão RS", "kind": "aoi", "geometry": AREA}).json()
    scl = client.post("/api/cop/observacao/medir", json={
        "area_id": area["id"], "item_id": ITEM, "com_cor": True,
    }).json()["scl"]
    scene = {"item_id": ITEM, "sha256": scl["sha256"], "cor_sha256": scl["rgb"]["sha256"]}
    body = {"area_id": area["id"], "revisao": area["revision"], "pergunta": "alagamento",
            "cenas": [scene], "nota": "Conferir com outra data."}
    url = "/api/cop/plantao"
    assert client.post(url, json={**body, "revisao": "0" * 64}).status_code == 409
    assert client.post(url, json={**body, "cenas": [scene, scene]}).status_code == 422
    for field in ("sha256", "cor_sha256"):
        assert client.post(url, json={**body, "cenas": [{**scene, field: "0" * 64}]}).status_code == 409
    private = client.post(url, json=body)
    assert private.status_code == 201, private.text[:300]
    project = Project(name="Grupo de hidrologia")
    db.add(project)
    db.flush()
    db.add_all([ProjectMember(project_id=project.id, username="ana", role="viewer"),
                ProjectMember(project_id=project.id, username="jose", role="analyst")])
    db.commit()
    shared = client.post(url, json={**body, "projeto": project.id}).json()
    key = shared["id"]
    path = f"{url}/{key}"
    calls = route.call_count
    ana, jose, other = [User(name, ["analyst"]) for name in ("ana", "jose", "clara")]
    assert [b["id"] for b in observation_briefs.recent(db, ana)] == [key]
    assert observation_briefs.recent(db, other) == []
    assert not observation_briefs.detail(db, ana, key)["pode_editar"]
    for user, brief_id in [(ana, private.json()["id"]), (other, key)]:
        with pytest.raises(HTTPException) as error:
            observation_briefs.detail(db, user, brief_id)
        assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        observation_briefs.detail(db, ana, key, "Leitura apenas", 1)
    assert error.value.status_code == 403
    result = observation_briefs.detail(db, jose, key, "Análise conferida", 1)
    assert result["versao"] == 2 and result["notas"][-1]["autor"] == "jose"
    assert client.post(path + "/notas", json={"versao": 1, "nota": "Nota antiga"}).status_code == 409
    old = db.get(AreaOfInterest, area["id"])
    old.name = "Área editada"
    db.commit()
    reopened = client.get(path).json()
    assert reopened["area_alterada"] and reopened["area"]["name"] == "Plantão RS"
    assert reopened["cenas"] == shared["cenas"] and len(reopened["notas"]) == 2
    assert route.call_count == calls
    old.markings = ["RESERVADO"]
    db.commit()
    assert observation_briefs.recent(db, jose) == []
    with pytest.raises(HTTPException) as error:
        observation_briefs.detail(db, jose, key, "Tentativa sem acesso", 2)
    assert error.value.status_code == 404
    old.markings = []
    old.project_id = project.id
    db.commit()
    assert client.post(url, json={**body, "revisao": cop.area_revision(old)}).status_code == 409
    assert client.get(f'{url}/{private.json()["id"]}').status_code == 404
    assert route.call_count == calls
