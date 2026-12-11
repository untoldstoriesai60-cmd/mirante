import json

import httpx
import respx

from app.models import Agent
from app.services import agents


@respx.mock
def test_agent_tool_loop(db):
    calls = []

    def ollama(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            assert any(t["function"]["name"] == "buscar_entidades" for t in body["tools"])
            return httpx.Response(200, json={"message": {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "buscar_entidades", "arguments": {"consulta": "Santos"}}}]}})
        tool_msg = body["messages"][-1]
        assert tool_msg["role"] == "tool" and "porto:santos" in tool_msg["content"]
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "O Porto de Santos fica em SP."}})

    respx.post("http://ollama.test/api/chat").mock(side_effect=ollama)
    agent = Agent(name="t", system_prompt="teste", tools=["buscar_entidades"])
    out = agents.run_agent(db, agent, "Onde fica o porto de Santos?")
    assert out["engine"] == "langgraph"
    assert out["answer"] == "O Porto de Santos fica em SP."
    assert out["trace"][0]["tool"] == "buscar_entidades"


@respx.mock
def test_agent_blocks_disabled_tool(db):
    responses = iter([
        {"message": {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "consulta_sql", "arguments": {"sql": "SELECT 1"}}}]}},
        {"message": {"role": "assistant", "content": "ok"}},
    ])
    respx.post("http://ollama.test/api/chat").mock(side_effect=lambda r: httpx.Response(200, json=next(responses)))
    out = agents.run_agent(db, Agent(name="t2", system_prompt="x", tools=["buscar_entidades"]), "x")
    assert "não habilitada" in out["trace"][0]["result_preview"]


@respx.mock
def test_copilot_streams_sse(client):
    lines = "\n".join(json.dumps({"message": {"content": p}, "done": False}) for p in ["Olá", ", Brasil"])
    lines += "\n" + json.dumps({"message": {"content": ""}, "done": True})
    respx.post("http://ollama.test/api/chat").mock(return_value=httpx.Response(200, text=lines))
    r = client.post("/api/ai/chat", json={"question": "Fale sobre o Porto de Santos"})
    assert "event: refs" in r.text and "porto:santos" in r.text
    tokens = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: \"")]
    assert "".join(tokens) == "Olá, Brasil"


def test_copilot_offline_evidence(client):
    with respx.mock:
        respx.post("http://ollama.test/api/chat").mock(side_effect=httpx.ConnectError("offline"))
        r = client.post("/api/ai/chat", json={"question": "Porto de Santos"})
    assert "Modelo indisponível" in r.text and "[1]" in r.text and "porto:santos" in r.text
    with respx.mock:
        empty = client.post("/api/ai/chat", json={"question": "xyz999semregistro"})
    assert "Não encontrei registros" in empty.text


def test_agent_editor_validation(client):
    agent = {"name": "Agente local", "system_prompt": "Resuma os resultados."}
    created = client.post("/api/agents", json=agent)
    assert created.status_code == 201
    path = f"/api/agents/{created.json()['id']}"
    assert client.post("/api/agents", json={**agent, "name": " Agente local "}).status_code == 409
    assert client.put(path, json={**agent, "tools": ["inexistente"]}).status_code == 400
    assert client.put(path, json={**agent, "name": " "}).status_code == 422
    assert client.put(path, json={**agent, "name": "Agente atualizado"}).status_code == 200
    assert client.delete(path).is_success
