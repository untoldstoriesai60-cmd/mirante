"""Infraestrutura comum dos conectores de dados públicos."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.request import getproxies

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings


@dataclass
class ConnectorInfo:
    key: str
    name: str
    provider: str
    description: str
    homepage: str
    license: str
    category: str
    status: str = "ready"  # ready | requires_key | planned
    params: dict[str, str] = field(default_factory=dict)
    schedule_hint: str = ""


@dataclass
class Connector:
    info: ConnectorInfo
    run: Callable[[IngestContext, dict[str, Any]], dict[str, Any]] | None = None


@dataclass
class IngestContext:
    db: Session
    http: httpx.Client
    log: list[str] = field(default_factory=list)

    def note(self, msg: str) -> None:
        self.log.append(msg)

    def get_json(self, url: str, *, retries: int = 3, backoff: float = 2.0,
                 allow_empty: bool = False, parse_float: Callable = float, **kwargs) -> Any:
        """GET com novas tentativas para falhas transitórias (rede, 429, 5xx, resposta não-JSON)."""
        last: Exception | None = None
        for attempt in range(retries):
            try:
                r = self.http.get(url, **kwargs)
                if r.status_code == 429:
                    raise RateLimited(f"{url.split('/')[2]} limitou as requisições (429): {r.text[:160]}")
                r.raise_for_status()
                self.db.info["source_url"] = str(r.request.url)
                if allow_empty and r.status_code == 204:
                    return None
                return r.json(parse_float=parse_float)
            except (httpx.TransportError, httpx.HTTPStatusError, ValueError, RateLimited) as exc:
                last = exc
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                time.sleep(backoff * (attempt + 1))
        raise last  # type: ignore[misc]


class RateLimited(RuntimeError):
    pass


def make_http_client() -> httpx.Client:
    s = get_settings()
    # Um transporte explícito desativa a seleção automática de proxy e NO_PROXY pelo HTTPX.
    proxies = getproxies()
    use_proxy = any(proxies.get(scheme) for scheme in ("http", "https", "all"))
    return httpx.Client(
        transport=None if use_proxy else httpx.HTTPTransport(retries=3),
        timeout=s.http_timeout,
        headers={"User-Agent": s.user_agent, "Accept": "application/json, text/csv, */*"},
        follow_redirects=True,
    )


def br_float(v: Any) -> float | None:
    """Converte números no formato brasileiro ("1.234,56") ou internacional."""
    if v is None:
        return None
    if isinstance(v, int | float):
        return float(v)
    s = str(v).strip()
    if not s or s in {"-", "...", "X"}:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None
