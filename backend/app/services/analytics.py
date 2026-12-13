"""Analytics com DuckDB: o usuário escreve SQL analítico sobre um snapshot em memória das tabelas."""

import csv
import os
import re
import tempfile
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import duckdb
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Entity, Event, Indicator, IngestionRun, Observation, Relation
from .provenance import iso

_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|COPY|EXPORT|IMPORT|INSTALL|LOAD|PRAGMA|SET|CALL)\b"
    r"|read_csv|read_parquet|read_json|read_text|read_blob|glob\(|http",
    re.IGNORECASE,
)

SCHEMA_DOC = {
    "observations": "indicator, entity_id, date, value",
    "indicators": "key, label, unit, source, frequency",
    "entities": "id, type, name, lat, lon, source, uf, potencia_mw",
    "events": "id, kind, title, lat, lon, occurred_at, magnitude, entity_id, source, bioma",
    "relations": "source_id, target_id, kind",
}

EXAMPLES = [
    ("Focos de calor por UF (7 dias)",
     "SELECT entity_id AS uf, count(*) AS focos FROM events WHERE kind = 'fire' "
     "AND occurred_at >= now() - INTERVAL 7 DAY GROUP BY 1 ORDER BY 2 DESC"),
    ("Focos por bioma", "SELECT bioma, count(*) AS focos, round(avg(magnitude),1) AS frp_medio FROM events "
                        "WHERE kind='fire' GROUP BY 1 ORDER BY 2 DESC"),
    ("Selic média por ano", "SELECT year(date) AS ano, round(avg(value),2) AS selic FROM observations "
                            "WHERE indicator='bcb.selic' GROUP BY 1 ORDER BY 1"),
    ("Capacidade instalada por UF (MW)", "SELECT uf, count(*) AS usinas, round(sum(potencia_mw)) AS mw "
                                         "FROM entities WHERE type='usina' GROUP BY 1 ORDER BY 3 DESC"),
    ("Maiores sismos do período", "SELECT title, magnitude, occurred_at FROM events WHERE kind='earthquake' "
                                  "ORDER BY magnitude DESC LIMIT 20"),
]


_cache: dict[str, Any] = {"at": 0.0, "con": None}
_lock = threading.Lock()
SNAPSHOT_TTL_S = 60


def _load(con: duckdb.DuckDBPyConnection, table: str, columns: dict[str, str], rows) -> None:
    """Carrega linhas via CSV temporário + read_csv (muito mais rápido que executemany)."""
    cols = ", ".join(f"{k} {v}" for k, v in columns.items())
    con.execute(f"CREATE TABLE {table} ({cols})")
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        n = 0
        for r in rows:
            w.writerow(["" if v is None else (v.isoformat() if hasattr(v, "isoformat") else v) for v in r])
            n += 1
        path = f.name
    try:
        if n:
            spec = "{" + ", ".join(f"'{k}': '{v}'" for k, v in columns.items()) + "}"
            con.execute(f"INSERT INTO {table} SELECT * FROM read_csv(?, header=false, columns={spec}, "
                        "nullstr='', quote='\"', escape='\"')", [path])
    finally:
        os.unlink(path)


def invalidate_snapshot() -> None:
    with _lock:
        _cache["at"] = 0.0


def _get_snapshot(db: Session) -> duckdb.DuckDBPyConnection:
    with _lock:
        if _cache["con"] is None or time.monotonic() - _cache["at"] > SNAPSHOT_TTL_S:
            if _cache["con"] is not None:
                _cache["con"].close()
            _cache["con"] = _snapshot(db)
            _cache["at"] = time.monotonic()
        return _cache["con"].cursor()


def _snapshot(db: Session) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    _load(con, "observations", {"indicator": "VARCHAR", "entity_id": "VARCHAR", "date": "DATE", "value": "DOUBLE"},
          db.execute(select(Observation.indicator, Observation.entity_id, Observation.date, Observation.value)))
    _load(con, "indicators", {"key": "VARCHAR", "label": "VARCHAR", "unit": "VARCHAR", "source": "VARCHAR",
                              "frequency": "VARCHAR"},
          db.execute(select(Indicator.key, Indicator.label, Indicator.unit, Indicator.source, Indicator.frequency)))
    _load(con, "entities", {"id": "VARCHAR", "type": "VARCHAR", "name": "VARCHAR", "lat": "DOUBLE", "lon": "DOUBLE",
                            "source": "VARCHAR", "uf": "VARCHAR", "potencia_mw": "DOUBLE"},
          ((e.id, e.type_key, e.name, e.lat, e.lon, e.source,
            (e.properties or {}).get("uf") or (e.properties or {}).get("sigla"), (e.properties or {}).get("potencia_mw"))
           for e in db.scalars(select(Entity).where(Entity.marking_key == ""))))
    _load(con, "events", {"id": "VARCHAR", "kind": "VARCHAR", "title": "VARCHAR", "lat": "DOUBLE", "lon": "DOUBLE",
                          "occurred_at": "TIMESTAMPTZ", "magnitude": "DOUBLE", "entity_id": "VARCHAR",
                          "source": "VARCHAR", "bioma": "VARCHAR"},
          ((e.id, e.kind, e.title, e.lat, e.lon, e.occurred_at, e.magnitude, e.entity_id, e.source,
            (e.properties or {}).get("bioma")) for e in db.scalars(select(Event))))
    marked = select(Entity.id).where(Entity.marking_key != "")
    _load(con, "relations", {"source_id": "VARCHAR", "target_id": "VARCHAR", "kind": "VARCHAR"},
          db.execute(select(Relation.source_id, Relation.target_id, Relation.kind).where(
              Relation.source_id.not_in(marked), Relation.target_id.not_in(marked))))
    # Depois de carregado, bloqueia acesso a arquivos/rede a partir do SQL do usuário
    con.execute("SET enable_external_access = false")
    return con


def run_sql(db: Session, sql: str, limit: int = 5000) -> dict[str, Any]:
    stripped = sql.strip().rstrip(";")
    if ";" in stripped:
        raise ValueError("Envie apenas uma instrução SQL")
    if not re.match(r"^\s*(SELECT|WITH)\b", stripped, re.IGNORECASE) or _FORBIDDEN.search(stripped):
        raise ValueError("Apenas consultas SELECT/WITH de leitura são permitidas")
    t0 = time.perf_counter()
    con = _get_snapshot(db)
    try:
        cur = con.execute(f"SELECT * FROM ({stripped}) AS q LIMIT {int(limit)}")
        cols = [d[0] for d in cur.description]
        rows = [[v.isoformat() if hasattr(v, "isoformat") else v for v in r] for r in cur.fetchall()]
    finally:
        con.close()
    return {"columns": cols, "rows": rows, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}


def series(db: Session, indicator: str, entity_id: str = "pais:BR", start: str | None = None) -> dict[str, Any]:
    ind = db.get(Indicator, indicator)
    q = select(Observation.date, Observation.value).where(Observation.indicator == indicator,
                                                          Observation.entity_id == entity_id)
    if start:
        q = q.where(Observation.date >= datetime.fromisoformat(start).date())
    pts = db.execute(q.order_by(Observation.date)).all()
    return {"indicator": indicator, "label": ind.label if ind else indicator, "unit": ind.unit if ind else "",
            "source": ind.source if ind else "", "entity_id": entity_id,
            "points": [[d.isoformat(), v] for d, v in pts]}


def summary(db: Session) -> dict[str, Any]:
    now = datetime.now(UTC)

    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    kpis = []
    for key in ["bcb.selic", "bcb.ipca_12m", "bcb.dolar", "wb.pib_crescimento", "wb.desemprego", "ibge.populacao"]:
        ind = db.get(Indicator, key)
        obs = db.execute(select(Observation.date, Observation.value).where(
            Observation.indicator == key, Observation.entity_id == "pais:BR").order_by(Observation.date.desc())
            .limit(2)).all()
        if ind and obs:
            prev = obs[1][1] if len(obs) > 1 else None
            kpis.append({"key": key, "label": ind.label, "unit": ind.unit, "value": obs[0][1],
                         "date": obs[0][0].isoformat(), "delta": (obs[0][1] - prev) if prev is not None else None,
                         "source": ind.source})
    fires_uf = db.execute(
        select(Event.entity_id, func.count()).where(Event.kind == "fire", Event.occurred_at >= now - timedelta(days=7))
        .group_by(Event.entity_id).order_by(func.count().desc()).limit(10)).all()
    last_runs = db.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(8))
    return {
        "counts": {
            "entidades": count(Entity), "relacoes": count(Relation), "observacoes": count(Observation),
            "eventos": count(Event),
            "focos_7d": count(Event, Event.kind == "fire", Event.occurred_at >= now - timedelta(days=7)),
            "sismos_30d": count(Event, Event.kind == "earthquake", Event.occurred_at >= now - timedelta(days=30)),
            "eventos_naturais": count(Event, Event.kind == "natural_event"),
            "noticias": count(Event, Event.kind == "news"),
        },
        "kpis": kpis,
        "focos_por_uf": [{"uf": (u or "?").replace("uf:", ""), "focos": c} for u, c in fires_uf],
        "ultimas_coletas": [{"id": r.id, "connector": r.connector, "status": r.status, "started_at": iso(r.started_at),
                             "stats": r.stats} for r in last_runs],
    }
