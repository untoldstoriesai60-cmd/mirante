"""Fontes de sistemas do cliente gravando no lake.

Endereços e credenciais ficam no servidor (`MIRANTE_SOURCE_SECRETS`), por nome. A interface escolhe a
conexão pelo nome e informa só a consulta, o caminho ou a subpasta. Tipos:
- sql: consulta somente leitura com cursor incremental (ex.: coluna de atualização).
- rest: API JSON paginada (página, próximo link ou sem paginação), com cabeçalho de autenticação.
- pasta: arquivos CSV, JSON, NDJSON ou Parquet deixados numa subpasta monitorada.
- envio: o sistema externo envia `[{"value": {...}}]` com um token próprio da fonte.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from ..config import get_settings
from ..platform_models import DatasetTransaction, Source
from . import lake

KINDS = {"sql", "rest", "pasta", "envio"}
MAX_ROWS = 200_000
MAX_PAGES = 200
MAX_PUSH = 5_000
FILE_TYPES = {".csv", ".json", ".ndjson", ".parquet"}


def _dig(obj: Any, path: str) -> Any:
    for part in [p for p in (path or "").split(".") if p]:
        if isinstance(obj, dict):
            obj = obj.get(part)
        elif isinstance(obj, list) and part.isdigit():
            obj = obj[int(part)] if int(part) < len(obj) else None
        else:
            return None
    return obj


def _secret(name: str) -> dict[str, str]:
    secret = get_settings().source_secrets.get(name)
    if not secret:
        raise lake.LakeError(f"Conexão '{name}' não publicada no servidor.")
    return secret


def validate(kind: str, config: dict[str, Any]) -> None:
    if kind not in KINDS:
        raise lake.LakeError("Tipo de fonte desconhecido")
    if kind == "sql":
        _secret(config.get("conexao", ""))
        q = str(config.get("consulta", "")).strip()
        if not re.match(r"^(SELECT|WITH)\b", q, re.IGNORECASE) or lake.FORBIDDEN.search(q) or ";" in q.rstrip(";"):
            raise lake.LakeError("A consulta deve ser um único SELECT de leitura.")
    elif kind == "rest":
        _secret(config.get("conexao", ""))
        path = str(config.get("caminho", "/"))
        if not path.startswith("/") or "://" in path or ".." in path:
            raise lake.LakeError("Informe apenas o caminho relativo da API, começando por /.")
    elif kind == "pasta":
        sub = str(config.get("subpasta", ""))
        if not re.fullmatch(r"[a-zA-Z0-9_\-]{1,60}", sub):
            raise lake.LakeError("Subpasta deve ter letras, números, hífen ou sublinhado.")


def create(db: Session, name: str, kind: str, dataset: str, config: dict[str, Any], *, mode: str = "append",
           markings: list[str] | None = None, schedule_minutes: int | None = None, description: str = "",
           primary_key: str | None = None, user: str = "system") -> tuple[Source, str | None]:
    if not lake.NAME.fullmatch(name):
        raise lake.LakeError("Nome da fonte inválido")
    if db.get(Source, name):
        raise lake.LakeError("Já existe uma fonte com esse nome")
    if mode not in {"append", "snapshot"}:
        raise lake.LakeError("Modo deve ser append ou snapshot")
    validate(kind, config)
    lake.ensure(db, dataset, description=f"Fonte {name}", markings=markings, primary_key=primary_key,
                created_by=user)
    token = None
    src = Source(name=name, kind=kind, dataset=dataset, config=config, mode=mode, markings=sorted(set(markings or [])),
                 schedule_minutes=schedule_minutes, description=description, created_by=user)
    if kind == "envio":
        token = secrets.token_urlsafe(24)
        src.token_hash = hashlib.sha256(token.encode()).hexdigest()
    db.add(src)
    db.commit()
    return src, token


def _sql_rows(src: Source) -> tuple[list[dict], dict]:
    cfg = src.config
    url = make_url(_secret(cfg["conexao"])["url"])
    args: dict[str, Any] = {}
    if url.drivername.startswith("sqlite"):
        if not url.database or not url.database.startswith("/"):
            raise lake.LakeError("Use caminho absoluto para SQLite.")
        url = url.set(database="file:" + url.database, query={"mode": "ro", "uri": "true"})
    elif url.drivername.startswith("postgresql"):
        args = {"connect_timeout": 10, "options": "-c default_transaction_read_only=on -c statement_timeout=120000"}
    engine = create_engine(url, connect_args=args)
    cursor_col = cfg.get("cursor_coluna")
    params = {"cursor": src.cursor.get("valor")} if cursor_col else {}
    try:
        with engine.connect() as conn:
            if url.drivername.startswith("sqlite"):
                conn.exec_driver_sql("PRAGMA query_only=ON")
            result = conn.execute(text(cfg["consulta"]), params)
            cols = list(result.keys())
            rows = [dict(zip(cols, r, strict=True)) for r in result.fetchmany(MAX_ROWS + 1)]
    finally:
        engine.dispose()
    if len(rows) > MAX_ROWS:
        raise lake.LakeError(f"A consulta retornou mais de {MAX_ROWS} linhas. Use o cursor incremental.")
    cursor = dict(src.cursor)
    if cursor_col and rows:
        values = [r.get(cursor_col) for r in rows if r.get(cursor_col) is not None]
        if values:
            cursor["valor"] = str(max(values))
    return rows, cursor


def _rest_rows(src: Source, http: httpx.Client | None = None) -> tuple[list[dict], dict]:
    cfg, secret = src.config, _secret(src.config["conexao"])
    base = secret["url"].rstrip("/")
    if not base.startswith("https://") and not secret.get("permitir_http"):
        raise lake.LakeError("A conexão REST precisa usar HTTPS.")
    headers = {"Accept": "application/json", "User-Agent": get_settings().user_agent}
    if secret.get("token"):
        headers[secret.get("header", "Authorization")] = (secret.get("prefixo", "Bearer") + " " + secret["token"]).strip()
    pag = cfg.get("paginacao") or {"tipo": "nenhuma"}
    params: dict[str, Any] = dict(cfg.get("parametros") or {})
    if cfg.get("cursor_param") and src.cursor.get("valor"):
        params[cfg["cursor_param"]] = src.cursor["valor"]
    client = http or httpx.Client(timeout=30, follow_redirects=False)
    rows: list[dict] = []
    url = base + cfg.get("caminho", "/")
    page = int(pag.get("inicio", 1))
    try:
        for _ in range(min(int(cfg.get("max_paginas", 50)), MAX_PAGES)):
            q = dict(params)
            if pag.get("tipo") == "pagina":
                q[pag.get("parametro", "page")] = page
                if pag.get("tamanho_param"):
                    q[pag["tamanho_param"]] = pag.get("tamanho", 100)
            r = client.get(url, params=q, headers=headers)
            r.raise_for_status()
            body = r.json()
            items = _dig(body, cfg.get("registros", "")) if cfg.get("registros") else body
            if not isinstance(items, list):
                raise lake.LakeError("O caminho dos registros não aponta para uma lista.")
            rows += [i for i in items if isinstance(i, dict)]
            if len(rows) > MAX_ROWS:
                raise lake.LakeError("Limite de linhas por sincronização excedido.")
            if pag.get("tipo") == "pagina":
                if not items:
                    break
                page += 1
            elif pag.get("tipo") == "proximo":
                nxt = _dig(body, pag.get("proximo", "next"))
                if not nxt:
                    break
                nxt = str(nxt)
                if not nxt.startswith(base):  # nunca segue links para outro servidor
                    nxt = base + "/" + nxt.lstrip("/") if not nxt.startswith("http") else ""
                if not nxt:
                    break
                url, params = nxt, {}
            else:
                break
    except httpx.HTTPError as exc:
        raise lake.LakeError(f"A API respondeu com erro: {exc}") from exc
    finally:
        if http is None:
            client.close()
    cursor = dict(src.cursor)
    field = cfg.get("cursor_campo")
    if field and rows:
        values = [r.get(field) for r in rows if r.get(field) is not None]
        if values:
            cursor["valor"] = str(max(values))
    return rows, cursor


def folder(src: Source) -> Path:
    base = Path(get_settings().source_folder_root).resolve()
    path = (base / src.config["subpasta"]).resolve()
    if not path.is_relative_to(base):
        raise lake.LakeError("Subpasta fora da raiz permitida")
    path.mkdir(parents=True, exist_ok=True)
    return path


def sync(db: Session, src: Source, user: str = "system", http: httpx.Client | None = None) -> list[DatasetTransaction]:
    kind = "SNAPSHOT" if src.mode == "snapshot" else "APPEND"
    txs: list[DatasetTransaction] = []
    origin = {"fonte": src.name, "tipo": src.kind}
    try:
        if src.kind == "sql":
            rows, cursor = _sql_rows(src)
            txs.append(lake.write(db, src.dataset, rows=rows, kind=kind, origin=origin, created_by=user))
            src.cursor = cursor
        elif src.kind == "rest":
            rows, cursor = _rest_rows(src, http)
            txs.append(lake.write(db, src.dataset, rows=rows, kind=kind, origin=origin, created_by=user))
            src.cursor = cursor
        elif src.kind == "pasta":
            done = set(src.cursor.get("arquivos", []))
            for f in sorted(folder(src).iterdir()):
                if f.name in done or f.suffix.lower() not in FILE_TYPES or not f.is_file():
                    continue
                o = {**origin, "arquivo": f.name}
                if f.suffix.lower() == ".csv":
                    tx = lake.write(db, src.dataset, csv_path=str(f), csv_options=src.config.get("csv") or {},
                                    kind="APPEND", origin=o, created_by=user)
                elif f.suffix.lower() == ".parquet":
                    tx = lake.write(db, src.dataset, sql="SELECT * FROM read_parquet('" + str(f).replace("'", "''") + "')", kind="APPEND",
                                    origin=o, created_by=user)
                else:
                    raw = f.read_text(encoding="utf-8")
                    data = [json.loads(line) for line in raw.splitlines() if line.strip()] \
                        if f.suffix.lower() == ".ndjson" else json.loads(raw)
                    if isinstance(data, dict):
                        data = _dig(data, src.config.get("registros", "")) or []
                    tx = lake.write(db, src.dataset, rows=[d for d in data if isinstance(d, dict)], kind="APPEND",
                                    origin=o, created_by=user)
                txs.append(tx)
                done.add(f.name)
                src.cursor = {**src.cursor, "arquivos": sorted(done)}
        else:
            raise lake.LakeError("Fontes de envio recebem dados pela rota de envio.")
        src.last_status, src.last_message = "sucesso", f"{sum(t.rows for t in txs)} linhas em {len(txs)} transação(ões)"
    except Exception as exc:
        db.rollback()
        src = db.get(Source, src.name)
        src.last_status, src.last_message = "erro", str(exc)[:1000]
        src.last_sync_at = datetime.now(UTC)
        db.commit()
        raise
    src.last_sync_at = datetime.now(UTC)
    db.commit()
    return txs


def push(db: Session, name: str, token: str, payload: Any) -> DatasetTransaction:
    src = db.get(Source, name)
    if src is None or src.kind != "envio" or not src.token_hash:
        raise lake.LakeError("Fonte de envio inexistente")
    if not secrets.compare_digest(hashlib.sha256(token.encode()).hexdigest(), src.token_hash):
        raise PermissionError("Token inválido")
    records = payload.get("records") if isinstance(payload, dict) else payload
    if not isinstance(records, list) or not records:
        raise lake.LakeError('Envie uma lista no formato [{"value": {...}}].')
    if len(records) > MAX_PUSH:
        raise lake.LakeError(f"Envie no máximo {MAX_PUSH} registros por requisição.")
    rows = []
    for r in records:
        value = r.get("value") if isinstance(r, dict) and "value" in r else r
        if not isinstance(value, dict):
            raise lake.LakeError("Cada registro deve ser um objeto JSON.")
        rows.append(value)
    tx = lake.write(db, src.dataset, rows=rows, kind="APPEND", origin={"fonte": name, "tipo": "envio"},
                    created_by=f"fonte:{name}")
    src.last_sync_at, src.last_status, src.last_message = datetime.now(UTC), "sucesso", f"{len(rows)} registros recebidos"
    db.commit()
    return tx


def due(db: Session) -> list[Source]:
    now = datetime.now(UTC)
    out = []
    for s in db.scalars(select(Source).where(Source.schedule_minutes.is_not(None), Source.kind != "envio")):
        last = s.last_sync_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        if last is None or now - last >= timedelta(minutes=s.schedule_minutes):
            out.append(s)
    return out


def run_due() -> None:
    from ..db import SessionLocal

    with SessionLocal() as db:
        for src in due(db):
            try:
                sync(db, src, "agendamento")
            except Exception:  # o erro fica registrado na própria fonte
                pass


def source_dict(s: Source) -> dict[str, Any]:
    return {"name": s.name, "kind": s.kind, "description": s.description, "dataset": s.dataset, "mode": s.mode,
            "config": s.config, "cursor": {k: v for k, v in s.cursor.items() if k != "arquivos"},
            "files_processed": len(s.cursor.get("arquivos", [])), "markings": s.markings,
            "schedule_minutes": s.schedule_minutes, "last_sync_at": s.last_sync_at.isoformat() if s.last_sync_at else None,
            "last_status": s.last_status, "last_message": s.last_message, "created_by": s.created_by,
            "push_url": f"/api/fontes/{s.name}/envio" if s.kind == "envio" else None}


def connections() -> list[dict[str, str]]:
    out = []
    for name, secret in get_settings().source_secrets.items():
        url = secret.get("url", "")
        kind = "rest" if url.startswith("http") else "sql"
        out.append({"name": name, "kind": kind, "driver": url.split(":", 1)[0]})
    return out


def write_sample_folder(sub: str, name: str, content: str) -> Path:
    """Utilitário de demonstração e testes: grava um arquivo na subpasta monitorada."""
    base = Path(get_settings().source_folder_root).resolve() / sub
    base.mkdir(parents=True, exist_ok=True)
    path = base / name
    with tempfile.NamedTemporaryFile("w", dir=base, delete=False, encoding="utf-8") as f:
        f.write(content)
    Path(f.name).replace(path)
    return path
