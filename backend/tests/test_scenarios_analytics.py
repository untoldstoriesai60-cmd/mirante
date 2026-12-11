import pytest


def test_macro_scenario(client):
    r = client.post("/api/scenarios/macro/run", json={"params": {
        "selic_delta_pp": 2, "cambio_pct": 20, "horizonte_meses": 12, "simulacoes": 200}}).json()
    res = r["result"]
    assert len(res["ipca"]["central"]) == 12
    assert set(res["referencias"]) == set(res["base"])
    assert res["referencias"]["pib_crescimento"] == {"indicator": "wb.pib_crescimento", "date": None}
    assert res["ipca"]["p10"][-1] <= res["ipca"]["p50"][-1] <= res["ipca"]["p90"][-1]
    # depreciação cambial forte eleva a inflação central no curto prazo
    assert res["ipca"]["central"][5] > res["base"]["ipca_12m"]
    assert client.get(f"/api/scenarios/{r['id']}").json()["kind"] == "macro"


def test_logistics_scenario(client):
    r = client.post("/api/scenarios/logistica/run", json={"params": {"remover": ["porto:santos"]}, "save": False})
    afetadas = {u["uf"]: u for u in r.json()["result"]["ufs_afetadas"]}
    assert "uf:SP" in afetadas and afetadas["uf:SP"]["porto_antes"] == "Porto de Santos"


def test_fire_scenario_runs_without_data(client, monkeypatch):
    monkeypatch.setattr("app.services.risk.ranking", lambda *args, **kwargs: [])
    r = client.post("/api/scenarios/queimadas/run", json={"params": {"simulacoes": 60}, "save": False}).json()
    assert r["result"]["simulacoes"] == 60
    assert r["result"]["ativos_acima_limiar_base"] is None
    assert r["result"]["aviso"] and not r["result"]["distribuicao"]


@pytest.mark.parametrize("sql", ["DROP TABLE events", "SELECT 1; DELETE FROM events",
                                 "SELECT * FROM read_csv('/etc/passwd')", "COPY events TO 'x.csv'"])
def test_sql_rejects_unsafe(client, sql):
    assert client.post("/api/analytics/sql", json={"sql": sql}).status_code == 400


def test_sql_select(client):
    r = client.post("/api/analytics/sql", json={
        "sql": "SELECT type, count(*) AS n FROM entities GROUP BY 1 ORDER BY 2 DESC"}).json()
    assert r["columns"] == ["type", "n"]
    assert dict(r["rows"])["uf"] == 27
