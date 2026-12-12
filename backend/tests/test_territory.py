"""Contratos de dados para a integração entre o Núcleo e o Atlas."""

from datetime import UTC, datetime

import httpx
import respx
from sqlalchemy import select

from app.api import workspaces
from app.auth import User, current_user
from app.connectors import pncp
from app.main import app
from app.models import Event, Incident, IngestionRun, SourceRecord
from app.services import ingest, territory


def collect(db, key, **params):
    run = ingest.start_run(db, key, params, "teste")
    assert ingest.execute_run(run.id)
    db.expire_all()
    return db.get(IngestionRun, run.id)


def publication(key, day, price, revenue=False):
    return {"numeroControlePNCP": key, "dataPublicacaoPncp": day + "T23:59:59", "valorGlobal": price,
            "unidadeOrgao": {"ufSigla": "PA", "municipioNome": "Belém", "codigoIbge": 1501402},
            "receita": revenue, "niFornecedor": "privado", "objetoContrato": "privado"}


def page(number, rows, pages=1, total=None):
    return httpx.Response(200, json={"numeroPagina": number, "totalPaginas": pages,
                                   "totalRegistros": total or len(rows), "data": rows})


@respx.mock
def test_pncp_page_aggregation_and_revisions(db, client, monkeypatch):
    monkeypatch.setattr(pncp, "PAGE_SIZE", 2)
    monkeypatch.setattr(pncp.time, "sleep", lambda _: None)
    route = respx.get(pncp.URL)
    day = "2025-05-12"
    key = "pncp_contratos"
    a, b = publication("A", day, 0.1), publication("B", day, 0.2)
    receipt = publication("C", day, 876, True)
    route.side_effect = [page(1, [a, receipt], 2, 3), page(2, [b], 2, 3)]
    first = collect(db, key, data=day)
    assert first.status == "success", first.message
    assert first.stats["despesas"] == 2 and first.stats["receitas_excluidas"] == 1
    assert first.stats["paginas"] == 2 and first.stats["observacoes"] == 56
    assert [c.request.url.params["pagina"] for c in route.calls] == ["1", "2"]
    assert route.calls[-1].request.url.params["dataInicial"] == "20250512"
    endpoint = "/api/analytics/contracts"
    report = client.get(endpoint, params={"day": day}).json()
    assert report["valor_global"] == 0.3 and len(report["states"]) == 27
    assert report["origin"]["run_id"] == first.id and "pagina=1" in report["origin"]["url"]
    para = next(s for s in report["states"] if s["uf"] == "PA")
    assert para["municipios"] == [{"ibge": "1501402", "nome": "Belém", "registros": 2, "valor_global": 0.3}]
    records = db.scalars(select(SourceRecord).where(SourceRecord.run_id == first.id)).all()
    assert len(records) == 83
    assert "privado" not in str([r.snapshot for r in records]) + str(first.stats) + str(report)
    a["unidadeOrgao"] = {"ufSigla": "SP", "codigoIbge": 1501402, "municipioNome": "Belém"}
    route.side_effect = [page(1, [a])]
    second = collect(db, key, data=day)
    assert second.stats["sem_municipio"] == 1
    assert not client.get(f"/api/ingest/runs/{second.id}/records").json()["checks"][-1]["ok"]
    later = "2025-05-13"
    route.side_effect = [page(1, [publication("D", later, 153)])]
    assert collect(db, key, data=later).status == "success"
    params = {"indicator": "pncp.valor_global", "entity": "uf:PA", "day": day}
    revisions = client.get("/api/analytics/lineage", params=params).json()["revisions"]
    assert [(r["value"], r["previous_value"]) for r in revisions] == [(0, 0.3), (0.3, None)]
    filters = {"kind": "procurement", "start": day, "end": day}
    geo = client.get("/api/atlas/events.geojson", params=filters).json()
    assert len(geo["features"]) == 27
    assert all(f["geometry"] is None and f["properties"]["run_id"] == second.id for f in geo["features"])
    assert sum(f["properties"]["registros"] for f in geo["features"]) == 1
    monkeypatch.setattr(workspaces, "GEO_LIMIT", 4)
    assert client.get("/api/atlas/timeline", params=filters).json()["by_state"]["SP"] == 1
    assert client.get("/api/atlas/events.geojson", params=filters).status_code == 422


@respx.mock
def test_pncp_refuses_incomplete_days_duplicates_and_future(db, client, monkeypatch):
    day = "2025-07-19"
    monkeypatch.setattr(pncp, "PAGE_SIZE", 1)
    monkeypatch.setattr(pncp.time, "sleep", lambda _: None)
    entry = publication("X", day, 24.81)
    route = respx.get(pncp.URL)
    for replies in [
        [page(1, [entry], 2, 2), page(2, [], 2, 2)],
        [page(1, [entry], 2, 2), page(2, [entry], 2, 2)],
        [page(1, [entry], 2, 2), page(2, [entry], 3, 3)],
        [page(1, [{**entry, "valorGlobal": None}])],
        [page(1, [{**entry, "dataPublicacaoPncp": "2025-08-01"}])],
        [httpx.Response(204)],
    ]:
        route.side_effect = replies
        run = collect(db, "pncp_contratos", data=day)
        assert run.status == "error"
        assert client.get(f"/api/ingest/runs/{run.id}/records").json()["items"] == []
    assert not client.get("/api/analytics/contracts", params={"day": day}).json()["states"]
    count = route.call_count
    assert collect(db, "pncp_contratos", data="2999-12-01").status == "error"
    assert route.call_count == count


@respx.mock
def test_inpe_monthly_fallback_filters_exact_days(client, db):
    respx.get(url__regex=r"https://dataserver-coids\.inpe\.br/.*/diario/.*").mock(return_value=httpx.Response(404))
    csv = "id,lat,lon,data_hora_gmt,estado,municipio,frp\n"
    for day in [1, 2, 4, 5]:
        csv += f"junho-{day},-3.20,-51.70,2025-06-{day:02} 10:00:00,PARÁ,ALTAMIRA,100\n"
    monthly = respx.get(url__regex=r".*/mensal/Brasil/focos_mensal_br_202506.csv").mock(
        return_value=httpx.Response(200, text=csv))
    run = collect(db, "inpe_queimadas", data_fim="2025-06-04", dias=3)
    assert run.status == "success", run.message
    assert monthly.call_count == 1 and run.stats["dias"] == ["2025-06-04", "2025-06-02"]
    assert run.stats["sem_cobertura"] == ["2025-06-03"]
    geo = client.get("/api/atlas/events.geojson", params={"start": "2025-06-01", "end": "2025-06-05", "uf": "PA"}).json()
    assert [f["id"] for f in geo["features"]] == ["inpe:junho-4", "inpe:junho-2"]
    assert geo["features"][0]["geometry"]["coordinates"] == [-51.7, -3.2]
    assert "/mensal/" in geo["features"][0]["properties"]["url"]


def test_scoped_cases_and_relative_dates(client, db, monkeypatch):
    pid = client.post("/api/projects", json={"name": "Casos reservados", "demo": True}).json()["id"]
    case = db.scalar(select(Incident).where(Incident.project_id == pid))
    key = case.evidence["evidencias"]["focos"][0]["id"]
    start = datetime(2001, 1, 1, tzinfo=UTC)
    db.add(Event(id=key, title="Foco de teste", kind="fire", source="teste", occurred_at=start, entity_id="uf:PA"))
    db.commit()
    monkeypatch.setattr(territory, "utcnow", lambda: datetime(2001, 1, 7, tzinfo=UTC))
    path = "/api/atlas/timeline"
    scope = {"kind": "fire", "days": 7, "uf": "PA"}
    params = {**scope, "project": pid}
    result = client.get(path, params=params).json()
    assert result["period"] == {"start": "2001-01-01", "end": "2001-01-07"}
    assert result["items"][0]["cases"][0]["id"] == case.id
    assert client.get(path, params=scope).json()["items"][0]["cases"] == []
    feature = client.get("/api/atlas/events.geojson", params=scope).json()["features"][0]
    assert "cases" not in feature["properties"]
    monkeypatch.setattr(territory, "utcnow", lambda: datetime(2001, 1, 8, tzinfo=UTC))
    assert not client.get(path, params=params).json()["total"]
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("intruso", ["viewer"]))
    assert client.get(path, params=params).status_code == 404


def test_saved_territories_private_shared_and_validation(client, monkeypatch):
    pid = client.post("/api/projects", json={"name": "Território", "demo": True}).json()["id"]
    root = f"/api/projects/{pid}"
    path = root + "/views"
    assert client.put(root + "/members", json={"username": "lia", "role": "viewer"}).is_success
    payload = {"kind": "territory", "name": "Recorte", "items": [{"uf": "PA", "days": 30}]}
    for invalid in [{"uf": "XX"}, {"days": 1}, {"start": "2025-01-01", "days": 30}, {"project": 1}]:
        assert client.post(path, json={**payload, "items": [invalid]}).status_code == 422
        for endpoint in ["/api/atlas/timeline", "/api/atlas/events.geojson"]:
            if "project" not in invalid:
                assert client.get(endpoint, params=invalid).status_code == 422
    assert client.post(path, json=payload).status_code == 201
    shared = client.post(path, json={**payload, "shared": True}).json()
    assert client.get("/api/analytics/lineage?indicator=pncp.contratos").is_success
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("lia", ["viewer"]))
    views = client.get(path, params={"kind": "territory"}).json()
    assert len(views) == 1 and views[0]["id"] == shared["id"] and not views[0]["can_edit"]
    assert client.post(path, json={**payload, "shared": True}).status_code == 403
    assert client.post(path, json=payload).status_code == 201
    assert client.delete(f"{path}/{shared['id']}?version=1").status_code == 403
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User("intruso", ["viewer"]))
    assert client.get(path, params={"kind": "territory"}).status_code == 404


@respx.mock
def test_bid_updates_privacy_and_rollback(db, client, monkeypatch):
    monkeypatch.setattr(pncp, "utcnow", lambda: datetime(2026, 6, 10, 19, tzinfo=UTC))
    route = respx.get(pncp.BIDS_URL)
    control = "11111111000122-1-000123/2026"
    row = {**publication(control, "2026-06-01", 100), "modalidadeId": 6, "situacaoCompraId": 1,
           "dataAberturaProposta": "2026-06-09T08:00:00", "dataEncerramentoProposta": "2026-06-10T17:00:00",
           "objetoCompra": "Manutenção 000.111.222-33 nome@teste.invalid", "valorTotalEstimado": 1000}
    suspended = {**row, "situacaoCompraId": 4}
    route.side_effect = [page(1, [row]), page(1, [suspended]), page(1, [row, row])]
    first = collect(db, "pncp_editais", uf="PA", dias=10)
    assert first.status == "success", first.message
    assert first.stats["em_prazo"] == 1
    checks = client.get(f"/api/ingest/runs/{first.id}/records").json()["checks"]
    assert len(checks) == 2 and all(result["ok"] for result in checks)
    event = db.get(Event, "pregao:" + control)
    assert event.title == "Manutenção … …"
    assert event.url.endswith("11111111000122/2026/123")
    assert event.properties["encerramento"].endswith("-03:00")
    assert collect(db, "pncp_editais", uf="PA").stats["em_prazo"] == 0
    assert collect(db, "pncp_editais", uf="PA").status == "error"
    assert event.properties["situacao"] == "Suspensa"
    assert collect(db, "pncp_editais", uf="PA", dias=0).status == "error"
    result = client.get("/api/atlas/timeline", params={"kind": "bid", "uf": "PA"}).json()
    assert result["items"][0]["situacao"] == "Suspensa"
