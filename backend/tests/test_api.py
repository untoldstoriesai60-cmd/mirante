def test_health_and_status(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    st = client.get("/api/status").json()
    assert st["entity_counts"]["uf"] == 27
    assert st["llm"]["online"] is False


def test_ontology_types(client):
    types = {t["key"]: t for t in client.get("/api/ontology/types").json()}
    assert {"uf", "usina", "porto", "corredor", "bioma"} <= set(types)
    assert types["uf"]["count"] == 27


def test_search_is_accent_insensitive(client):
    r = client.get("/api/search", params={"q": "sao paulo"}).json()
    assert r["entities"][0]["id"] == "uf:SP"
    r = client.get("/api/search", params={"q": "itaipu"}).json()
    assert any(e["id"] == "usina:itaipu" for e in r["entities"])


def test_entity_crud_and_validation(client):
    bad = client.post("/api/entities", json={"type": "usina", "name": "Sem tipo"})
    assert bad.status_code == 422  # 'tipo' é obrigatório no esquema da ontologia
    ok = client.post("/api/entities", json={
        "type": "usina", "name": "Usina Teste", "properties": {"tipo": "UFV", "potencia_mw": "120"},
        "lat": -10.0, "lon": -40.0})
    assert ok.status_code == 201
    eid = ok.json()["id"]
    det = client.get(f"/api/entities/{eid}").json()
    assert det["properties"]["potencia_mw"] == 120.0
    rel = client.post("/api/relations", json={"source_id": eid, "target_id": "uf:BA", "kind": "localizado_em"})
    assert rel.status_code == 201
    det = client.get(f"/api/entities/{eid}").json()
    assert det["relations"][0]["other_name"] == "Bahia"
    risk = client.post(f"/api/entities/{eid}/actions/calcular_risco").json()
    assert risk["nivel"] == "sem dados" and risk["score"] is None
    assert client.delete(f"/api/entities/{eid}").status_code == 200


def test_graph_endpoints(client):
    nb = client.get("/api/graph/neighborhood/uf:SP").json()
    ids = {n["data"]["id"] for n in nb["nodes"]}
    assert {"uf:SP", "porto:santos", "regiao:SE"} <= ids
    m = client.get("/api/graph/metrics").json()
    assert m["components"] == 1 and m["betweenness"]
    path = client.get("/api/graph/path", params={"a": "uf:MT", "b": "porto:santos"}).json()["path"]
    assert path[0]["id"] == "uf:MT" and path[-1]["id"] == "porto:santos"


def test_geo(client):
    fc = client.get("/api/geo/entities", params={"types": "porto"}).json()
    assert len(fc["features"]) == 12
    lines = client.get("/api/geo/logistics").json()
    assert any(f["properties"]["id"] == "corredor:madeira" for f in lines["features"])


def test_audit_log_records_writes(client):
    client.post("/api/workflows/webhook/teste", json={"a": 1})
    audit = client.get("/api/governance/audit").json()
    assert any(a["path"] == "/api/workflows/webhook/teste" and a["username"] == "local" for a in audit)
