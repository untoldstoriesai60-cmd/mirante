"""Cliente mínimo para o Ollama (IA 100% local). Sem dependências além do httpx."""

import json
from collections.abc import Iterator
from typing import Any

import httpx

from ..config import get_settings


class LLMUnavailable(RuntimeError):
    pass


def _client(timeout: float | None = None) -> httpx.Client:
    s = get_settings()
    return httpx.Client(base_url=s.ollama_url, timeout=timeout or s.llm_timeout)


def status() -> dict[str, Any]:
    s = get_settings()
    try:
        with _client(5) as c:
            tags = c.get("/api/tags").raise_for_status().json()
        models = [m["name"] for m in tags.get("models", [])]
        def tagged(name: str) -> str:
            return name if ":" in name.rsplit("/", 1)[-1] else name + ":latest"

        return {"online": True, "url": s.ollama_url, "models": models, "chat_model": s.ollama_model,
                "embed_model": s.ollama_embed_model,
                "chat_model_ready": any(tagged(m) == tagged(s.ollama_model) for m in models)}
    except Exception as exc:
        return {"online": False, "url": s.ollama_url, "error": str(exc), "models": [],
                "chat_model": s.ollama_model, "embed_model": s.ollama_embed_model}


def chat(messages: list[dict[str, Any]], *, model: str | None = None, tools: list[dict] | None = None,
         temperature: float = 0.2, json_mode: bool = False) -> dict[str, Any]:
    """Chamada não-streaming. Retorna a mensagem do assistente (pode conter tool_calls)."""
    payload: dict[str, Any] = {"model": model or get_settings().ollama_model, "messages": messages,
                               "stream": False, "options": {"temperature": temperature}}
    if json_mode:
        payload["format"] = "json"
    if tools:
        payload["tools"] = tools
    try:
        with _client() as c:
            r = c.post("/api/chat", json=payload)
            r.raise_for_status()
            return r.json()["message"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise LLMUnavailable(f"Ollama indisponível em {get_settings().ollama_url}: {exc}") from exc


def chat_stream(messages: list[dict[str, Any]], *, model: str | None = None,
                temperature: float = 0.3) -> Iterator[str]:
    payload = {"model": model or get_settings().ollama_model, "messages": messages, "stream": True,
               "options": {"temperature": temperature}}
    try:
        with _client() as c, c.stream("POST", "/api/chat", json=payload) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if chunk.get("error"):
                    raise LLMUnavailable(chunk["error"])
                piece = chunk.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if chunk.get("done"):
                    break
    except httpx.HTTPError as exc:
        raise LLMUnavailable(f"Ollama indisponível em {get_settings().ollama_url}: {exc}") from exc


def embed(texts: list[str], model: str | None = None) -> list[list[float]]:
    try:
        with _client() as c:
            r = c.post("/api/embed", json={"model": model or get_settings().ollama_embed_model, "input": texts})
            r.raise_for_status()
            return r.json()["embeddings"]
    except httpx.HTTPError as exc:
        raise LLMUnavailable(f"Falha ao gerar embeddings: {exc}") from exc
