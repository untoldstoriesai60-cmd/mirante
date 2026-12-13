"""Cenário do posto de comando sem internet, pela API, sem modelo de linguagem (regra de realocação)."""

import httpx
import respx


def _by_id(objs, eid):
    return next(o for o in objs if o["id"] == eid)


@respx.mock
def test_command_post_scenario_end_to_end(client):
    respx.get("http://ollama.test/api/tags").mock(side_effect=httpx.ConnectError("sem modelo"))
    r = client.post("/api/posto-demo/criar")
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["existe"] and st["carga_inicial"]["recebidos"] >= 7
    posto_ids = {o["id"] for o in st["posto"]["objetos"]}
    assert "abrigo:canoas-ulbra" in posto_ids and "trecho_viario:br116-km258" in posto_ids
    assert "cadastro_familias:canoas" not in posto_ids  # dados pessoais ficam na central
    assert client.post("/api/posto-demo/criar").status_code == 409

    # Sem rede, o posto segue operando: a regra propõe, a coordenação aprova, a mudança fica na fila.
    assert client.post("/api/posto-demo/conexao", json={"conexao": False}).json()["conexao"] is False
    plan = client.post("/api/posto-demo/planejar").json()
    assert plan["motor"].startswith("regra de realocação")
    prop = plan["propostas"][0]
    assert prop["parameters"] == {"origem": "abrigo:canoas-ulbra", "destino": "abrigo:canoas-sesi", "familias": 72}
    assert client.post(f"/api/posto-demo/propostas/{prop['id']}/aprovar", json={"nota": "ok"}).json()["status"] == \
        "aprovada"
    st = client.get("/api/posto-demo").json()
    assert _by_id(st["posto"]["objetos"], "abrigo:canoas-sesi")["propriedades"]["ocupacao"] == 168
    assert st["posto"]["no"]["pendentes"] >= 3  # abrigos, registro da ação, proposta e execução da IA
    assert client.post("/api/posto-demo/sincronizar").status_code == 409

    # A central registra a chegada de famílias no mesmo abrigo.
    st = client.post("/api/posto-demo/central/atualizar").json()
    assert _by_id(st["central"]["objetos"], "abrigo:canoas-sesi")["propriedades"]["ocupacao"] == 126

    client.post("/api/posto-demo/conexao", json={"conexao": True})
    out = client.post("/api/posto-demo/sincronizar").json()
    assert out["conflitos"] == 1 and out["enviados"] >= 3
    st = client.get("/api/posto-demo").json()
    conflict = next(c for c in st["posto"]["conflitos"] if c["status"] == "aberto")
    assert conflict["campo"] == "properties.ocupacao" and conflict["valor_anterior"] == 96
    assert st["central"]["acoes_do_posto"] and st["central"]["ia_do_posto"]
    run = st["central"]["ia_do_posto"][0]
    assert run["markings"] == [] and run["proposals"] and isinstance(run["redacted"], int)
    detail = client.get(f"/api/ia/execucoes/{run['id']}").json()
    assert detail["steps"][0]["tool"] == "ler_abrigos" and detail["read_ids"] == []
    assert st["central"]["propostas_do_posto"][0]["status"] == "aprovada"
    assert _by_id(st["central"]["objetos"], "abrigo:canoas-ulbra")["propriedades"]["ocupacao"] == 320

    # Somar as duas mudanças: 96 + 72 (posto) + 30 (central) = 198, nos dois lados.
    done = client.post(f"/api/posto-demo/conflitos/{conflict['id']}/resolver", json={"decisao": "somar"}).json()
    assert done["status"] == "somado"
    client.post("/api/posto-demo/sincronizar")
    st = client.get("/api/posto-demo").json()
    assert _by_id(st["posto"]["objetos"], "abrigo:canoas-sesi")["propriedades"]["ocupacao"] == 198
    assert _by_id(st["central"]["objetos"], "abrigo:canoas-sesi")["propriedades"]["ocupacao"] == 198
    assert all(c["status"] != "aberto" for c in st["central"]["conflitos"] if c["objeto"] == "abrigo:canoas-sesi")

    # Sem rede de novo: a fila vai por pacote assinado (pendrive).
    client.post("/api/posto-demo/conexao", json={"conexao": False})
    media = client.post("/api/posto-demo/pendrive").json()
    assert media["importacao"]["status"] == "aplicado"

    assert client.post("/api/posto-demo/recomecar").json()["ok"] is True
    assert client.get("/api/posto-demo").json()["existe"] is False
