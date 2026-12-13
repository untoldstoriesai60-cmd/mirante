"""Lake de dados em Parquet com transações, verificações, transforms incrementais e linhagem por coluna.

Modelo (na linha do descrito para datasets do Foundry):
- Um dataset é uma sequência de transações SNAPSHOT, APPEND e DELETE sobre arquivos Parquet.
- A visão num instante parte do último SNAPSHOT e aplica as transações seguintes.
- Com chave primária, a visão mantém só a versão mais recente de cada chave (upsert por acréscimo).
- Verificações bloqueantes abortam a transação antes de publicá-la.
- Transforms incrementais leem só os arquivos acrescentados; se a entrada foi substituída, recalculam tudo.
- Marcações das entradas se propagam para a saída.

O SQL do usuário roda numa conexão DuckDB que só enxerga os arquivos dos datasets que a pessoa pode ler.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..config import get_settings
from ..platform_models import ColumnLineage, Dataset, DatasetTransaction, Transform
from . import security

NAME = re.compile(r"^[a-z][a-z0-9_]{1,79}$")
FORBIDDEN = re.compile(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|COPY|EXPORT|IMPORT|INSTALL|LOAD|"
                       r"PRAGMA|SET|RESET|CALL|CHECKPOINT|VACUUM)\b", re.IGNORECASE)


class LakeError(ValueError):
    pass


def root() -> Path:
    path = Path(get_settings().lake_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def ensure(db: Session, name: str, *, description: str = "", markings: list[str] | None = None,
           checks: list[dict] | None = None, primary_key: str | None = None, created_by: str = "system") -> Dataset:
    if not NAME.fullmatch(name):
        raise LakeError("Use letras minúsculas, números e sublinhado no nome do dataset.")
    ds = db.get(Dataset, name)
    if ds is None:
        ds = Dataset(name=name, description=description, markings=sorted(set(markings or [])), checks=checks or [],
                     primary_key=primary_key, created_by=created_by, schema=[])
        db.add(ds)
        db.flush()
    else:
        if description:
            ds.description = description
        if markings:
            ds.markings = sorted(set(ds.markings or []) | set(markings))
        if checks is not None:
            ds.checks = checks
        if primary_key:
            ds.primary_key = primary_key
    return ds


def committed(db: Session, name: str, upto: int | None = None) -> list[DatasetTransaction]:
    stmt = select(DatasetTransaction).where(DatasetTransaction.dataset == name,
                                            DatasetTransaction.status == "committed").order_by(DatasetTransaction.id)
    if upto is not None:
        stmt = stmt.where(DatasetTransaction.id <= upto)
    return list(db.scalars(stmt))


def view_files(db: Session, name: str, upto: int | None = None, after: int | None = None) -> list[str]:
    """Arquivos da visão. Com `after`, só os acrescentados depois dessa transação (leitura incremental)."""
    txs = committed(db, name, upto)
    start = max((i for i, t in enumerate(txs) if t.kind == "SNAPSHOT"), default=0)
    files: list[str] = []
    for t in txs[start:]:
        if t.kind == "SNAPSHOT":
            files = list(t.files) if after is None or t.id > after else []
        elif t.kind == "APPEND":
            if after is None or t.id > after:
                files += t.files
        elif t.kind == "DELETE":
            files = [f for f in files if f not in set(t.removed)]
    base = root()
    return [str(base / f) for f in files]


def only_appends_since(db: Session, name: str, after: int) -> bool:
    return all(t.kind == "APPEND" for t in committed(db, name) if t.id > after)


def last_tx(db: Session, name: str) -> int | None:
    txs = committed(db, name)
    return txs[-1].id if txs else None


def _empty_select(ds: Dataset) -> str:
    if not ds.schema:
        return "SELECT NULL AS vazio WHERE false"
    cols = ", ".join(f"CAST(NULL AS {c['type']}) AS {_q(c['name'])}" for c in ds.schema)
    return f"SELECT {cols} WHERE false"


def _view_sql(ds: Dataset, files: list[str]) -> str:
    if not files:
        return _empty_select(ds)
    listing = "[" + ", ".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    base = f"SELECT * FROM read_parquet({listing}, union_by_name=true)"
    if ds.primary_key:
        base = (f"SELECT * FROM ({base}) QUALIFY row_number() OVER "
                f"(PARTITION BY {_q(ds.primary_key)} ORDER BY _tx DESC) = 1")
    return f"SELECT * EXCLUDE (_tx) FROM ({base})"


def connect(db: Session, names: list[str] | None = None, *, at: dict[str, int] | None = None,
            incremental: dict[str, int] | None = None, sandbox: bool = True) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    allowed: list[str] = []
    stmt = select(Dataset)
    if names is not None:
        stmt = stmt.where(Dataset.name.in_(names))
    for ds in db.scalars(stmt):
        files = view_files(db, ds.name, (at or {}).get(ds.name),
                           (incremental or {}).get(ds.name))
        allowed += files
        con.execute(f"CREATE VIEW {_q(ds.name)} AS {_view_sql(ds, files)}")
    if sandbox:
        con.execute("SET allowed_paths = " + json.dumps(allowed).replace('"', "'"))
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
    return con


def readable(db: Session, user: User | None) -> list[str]:
    datasets = list(db.scalars(select(Dataset)))
    if user is None:
        return [d.name for d in datasets if not d.markings]
    clr = security.clearance(db, user)
    cat = security.catalog(db)
    return [d.name for d in datasets if clr.can_see(d.markings or [], cat)]


def _run_checks(con: duckdb.DuckDBPyConnection, checks: list[dict], table: str) -> list[dict]:
    results = []
    cols = {r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()}
    for c in checks:
        kind, ok, detail = c.get("kind"), True, ""
        try:
            if kind == "min_rows":
                n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                ok, detail = n >= int(c["value"]), f"{n} linhas"
            elif kind == "not_null":
                n = con.execute(f"SELECT count(*) FROM {table} WHERE {_q(c['column'])} IS NULL").fetchone()[0]
                ok, detail = n == 0, f"{n} nulos"
            elif kind == "unique":
                n = con.execute(f"SELECT count(*) - count(DISTINCT {_q(c['column'])}) FROM {table}").fetchone()[0]
                ok, detail = n == 0, f"{n} repetidos"
            elif kind == "columns":
                missing = sorted(set(c["value"]) - cols)
                ok, detail = not missing, ("faltam " + ", ".join(missing)) if missing else "esquema completo"
            elif kind == "expression":
                if FORBIDDEN.search(c["sql"]) or ";" in c["sql"]:
                    raise LakeError("Expressão de verificação inválida")
                n = con.execute(f"SELECT count(*) FROM {table} WHERE NOT ({c['sql']})").fetchone()[0]
                ok, detail = n == 0, f"{n} linhas violam {c['sql']}"
            else:
                ok, detail = False, f"verificação desconhecida: {kind}"
        except duckdb.Error as exc:
            ok, detail = False, str(exc).splitlines()[0][:200]
        results.append({"name": c.get("name") or kind, "kind": kind, "ok": ok, "detail": detail,
                        "blocking": bool(c.get("blocking", True))})
    return results


def write(db: Session, name: str, *, rows: list[dict] | None = None, csv_path: str | None = None,
          csv_options: dict[str, Any] | None = None, sql: str | None = None, sql_inputs: list[str] | None = None,
          sql_incremental: dict[str, int] | None = None, kind: str = "APPEND", origin: dict | None = None,
          created_by: str = "system", columns: list[str] | None = None) -> DatasetTransaction:
    """Grava uma transação. Exatamente uma origem: linhas, CSV ou SQL sobre outros datasets."""
    if kind not in {"APPEND", "SNAPSHOT"}:
        raise LakeError("Use APPEND ou SNAPSHOT")
    ds = db.get(Dataset, name)
    if ds is None:
        raise LakeError(f"Dataset {name} inexistente")
    tx = DatasetTransaction(dataset=name, kind=kind, origin=origin or {}, created_by=created_by, status="open")
    db.add(tx)
    db.flush()
    folder = root() / name
    folder.mkdir(parents=True, exist_ok=True)
    rel = f"{name}/{tx.id:010d}-{uuid.uuid4().hex[:8]}.parquet"
    target = root() / rel
    tmp = None
    con = connect(db, sql_inputs or [], incremental=sql_incremental, sandbox=False) if sql else duckdb.connect()
    try:
        if rows is not None:
            if not rows:
                con.execute("CREATE TABLE incoming AS " + _empty_select(ds))
            else:
                tmp = tempfile.NamedTemporaryFile("w", suffix=".ndjson", delete=False, encoding="utf-8")
                for r in rows:
                    tmp.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
                tmp.close()
                con.execute("CREATE TABLE incoming AS SELECT * FROM read_json_auto(?, format='newline_delimited', "
                            "sample_size=-1)", [tmp.name])
        elif csv_path is not None:
            opts = {"header": True, "all_varchar": True, **(csv_options or {})}
            args = ", ".join(f"{k}={json.dumps(v) if not isinstance(v, bool) else str(v).lower()}"
                             .replace('"', "'") for k, v in opts.items() if k != "names")
            names = opts.get("names")
            if names:
                args += ", names=" + json.dumps(names).replace('"', "'")
            con.execute(f"CREATE TABLE incoming AS SELECT * FROM read_csv(?, {args})", [csv_path])
        elif sql is not None:
            if FORBIDDEN.search(sql) or ";" in sql.strip().rstrip(";"):
                raise LakeError("O transform deve ser uma consulta SELECT ou WITH.")
            con.execute(f"CREATE TABLE incoming AS {sql.strip().rstrip(';')}")
        else:
            raise LakeError("Informe a origem dos dados")
        if columns:
            present = {r[0] for r in con.execute("DESCRIBE incoming").fetchall()}
            keep = [c for c in columns if c in present]
            con.execute("CREATE OR REPLACE TABLE incoming AS SELECT " + ", ".join(_q(c) for c in keep)
                        + " FROM incoming")
        checks = _run_checks(con, ds.checks or [], "incoming")
        tx.checks = checks
        if any(not c["ok"] and c["blocking"] for c in checks):
            tx.status = "aborted"
            tx.message = "Verificação bloqueante falhou: " + "; ".join(
                f"{c['name']} ({c['detail']})" for c in checks if not c["ok"] and c["blocking"])
            db.commit()
            raise LakeError(tx.message)
        tx.rows = con.execute("SELECT count(*) FROM incoming").fetchone()[0]
        schema = [{"name": r[0], "type": r[1]} for r in con.execute("DESCRIBE incoming").fetchall()]
        con.execute(f"COPY (SELECT *, {tx.id}::BIGINT AS _tx FROM incoming) TO '{target}' "
                    "(FORMAT PARQUET, COMPRESSION ZSTD)")
    except duckdb.Error as exc:
        tx.status = "aborted"
        tx.message = str(exc).splitlines()[0][:500]
        db.commit()
        raise LakeError(tx.message) from exc
    finally:
        con.close()
        if tmp is not None:
            Path(tmp.name).unlink(missing_ok=True)
    if kind == "SNAPSHOT" or not ds.schema:
        ds.schema = schema
    else:
        known = {c["name"] for c in ds.schema}
        ds.schema = [*ds.schema, *[c for c in schema if c["name"] not in known]]
    tx.files = [rel]
    tx.status = "committed"
    ds.updated_at = datetime.now(UTC)
    db.commit()
    return tx


def erase(db: Session, name: str, where_sql: str, user: str, reason: str) -> DatasetTransaction:
    """Apaga linhas (ex.: pedido de eliminação pela LGPD): nova versão sem as linhas e remoção física das antigas."""
    if FORBIDDEN.search(where_sql) or ";" in where_sql:
        raise LakeError("Condição inválida")
    ds = db.get(Dataset, name)
    old = view_files(db, name)
    tx = write(db, name, sql=f"SELECT * FROM {_q(name)} WHERE NOT ({where_sql})", sql_inputs=[name],
               kind="SNAPSHOT", origin={"apagar": where_sql, "motivo": reason}, created_by=user)
    for f in old:
        Path(f).unlink(missing_ok=True)
    for t in committed(db, name):
        if t.id < tx.id:
            t.status = "purged"
    ds.updated_at = datetime.now(UTC)
    db.commit()
    return tx


def drop(db: Session, name: str) -> None:
    for t in db.scalars(select(DatasetTransaction).where(DatasetTransaction.dataset == name)):
        db.delete(t)
    ds = db.get(Dataset, name)
    if ds:
        db.delete(ds)
    db.commit()
    shutil.rmtree(root() / name, ignore_errors=True)


def query(db: Session, user: User | None, sql: str, limit: int = 1000, at: dict[str, int] | None = None) -> dict:
    stripped = sql.strip().rstrip(";")
    if ";" in stripped or not re.match(r"^\s*(SELECT|WITH|FROM)\b", stripped, re.IGNORECASE) \
            or FORBIDDEN.search(stripped):
        raise LakeError("Apenas consultas de leitura (SELECT/WITH).")
    con = connect(db, readable(db, user), at=at)
    try:
        cur = con.execute(f"SELECT * FROM ({stripped}) AS q LIMIT {int(limit)}")
        cols = [d[0] for d in cur.description]
        rows = [[v.isoformat() if hasattr(v, "isoformat") else v for v in r] for r in cur.fetchall()]
    except duckdb.Error as exc:
        raise LakeError(str(exc).splitlines()[0][:300]) from exc
    finally:
        con.close()
    return {"columns": cols, "rows": rows}


def preview(db: Session, user: User | None, name: str, limit: int = 100, at: int | None = None) -> dict:
    if name not in readable(db, user):
        raise LakeError("Dataset inexistente ou sem permissão")
    return query(db, user, f"SELECT * FROM {_q(name)}", limit, at={name: at} if at else None)


# --------------------------------------------------------------------------- transforms
def save_transform(db: Session, name: str, sql: str, inputs: list[str], output: str, mode: str, user: str,
                   description: str = "") -> Transform:
    if not NAME.fullmatch(name) or not NAME.fullmatch(output):
        raise LakeError("Nome inválido")
    if mode not in {"snapshot", "incremental"}:
        raise LakeError("Modo deve ser snapshot ou incremental")
    if output in inputs:
        raise LakeError("A saída não pode ser uma das entradas")
    for i in inputs:
        if db.get(Dataset, i) is None:
            raise LakeError(f"Entrada {i} inexistente")
    if FORBIDDEN.search(sql) or ";" in sql.strip().rstrip(";"):
        raise LakeError("O transform deve ser uma consulta SELECT ou WITH.")
    t = db.get(Transform, name)
    if t is None:
        t = Transform(name=name, sql=sql, inputs=inputs, output=output, mode=mode, created_by=user,
                      description=description)
        db.add(t)
    else:
        if t.sql != sql or t.inputs != inputs:
            t.last_inputs = {}
        t.sql, t.inputs, t.output, t.mode, t.description = sql, inputs, output, mode, description or t.description
    t.updated_at = datetime.now(UTC)
    inherited = sorted({m for i in inputs for m in (db.get(Dataset, i).markings or [])})
    ensure(db, output, description=f"Saída de {name}", markings=inherited, created_by=user)
    db.commit()
    return t


def column_lineage(sql: str, schema: dict[str, dict[str, str]]) -> list[tuple[str, str, str]]:
    """(coluna de saída, dataset de entrada, coluna de entrada) via sqlglot. Falhas viram lista vazia."""
    try:
        import sqlglot
        from sqlglot.lineage import lineage
        from sqlglot.optimizer.qualify import qualify

        expr = qualify(sqlglot.parse_one(sql, read="duckdb"), schema=schema, dialect="duckdb")
        outputs = [s.alias_or_name for s in expr.selects]
    except Exception:
        return []
    edges = set()
    for col in outputs:
        try:
            node = lineage(col, sql, schema=schema, dialect="duckdb")
        except Exception:
            continue
        for n in node.walk():
            if not n.downstream and "." in n.name:
                table, _, column = n.name.rpartition(".")
                table = table.split(".")[-1].strip('"')
                if table in schema:
                    edges.add((col, table, column.strip('"')))
    return sorted(edges)


def run_transform(db: Session, name: str, user: str = "system") -> DatasetTransaction:
    t = db.get(Transform, name)
    if t is None:
        raise LakeError("Transform inexistente")
    current = {i: last_tx(db, i) or 0 for i in t.inputs}
    incremental = None
    kind = "SNAPSHOT"
    if t.mode == "incremental" and t.last_inputs and all(
            i in t.last_inputs and only_appends_since(db, i, t.last_inputs[i]) for i in t.inputs):
        incremental = {i: t.last_inputs[i] for i in t.inputs}
        kind = "APPEND"
    tx = write(db, t.output, sql=t.sql, sql_inputs=t.inputs, sql_incremental=incremental, kind=kind,
               origin={"transform": name, "entradas": current, "incremental": bool(incremental)}, created_by=user)
    schema = {i: {c["name"]: c["type"] for c in (db.get(Dataset, i).schema or [])} for i in t.inputs}
    for old in db.scalars(select(ColumnLineage).where(ColumnLineage.transform == name)):
        db.delete(old)
    for out_col, in_ds, in_col in column_lineage(t.sql, schema):
        db.add(ColumnLineage(transform=name, output_dataset=t.output, output_column=out_col,
                             input_dataset=in_ds, input_column=in_col))
    t.last_inputs = current
    db.commit()
    return tx


def lineage_graph(db: Session) -> dict[str, Any]:
    from ..platform_models import ObjectBinding, Source

    nodes, edges = [], []
    for d in db.scalars(select(Dataset)):
        last = last_tx(db, d.name)
        nodes.append({"id": f"ds:{d.name}", "kind": "dataset", "label": d.name, "markings": d.markings,
                      "last_tx": last, "updated_at": d.updated_at.isoformat() if d.updated_at else None})
    for t in db.scalars(select(Transform)):
        nodes.append({"id": f"tf:{t.name}", "kind": "transform", "label": t.name, "mode": t.mode})
        edges += [{"source": f"ds:{i}", "target": f"tf:{t.name}"} for i in t.inputs]
        edges.append({"source": f"tf:{t.name}", "target": f"ds:{t.output}"})
    for s in db.scalars(select(Source)):
        nodes.append({"id": f"src:{s.name}", "kind": "fonte", "label": s.name, "status": s.last_status})
        edges.append({"source": f"src:{s.name}", "target": f"ds:{s.dataset}"})
    for b in db.scalars(select(ObjectBinding)):
        nodes.append({"id": f"ot:{b.id}", "kind": "objeto", "label": b.type_key})
        edges.append({"source": f"ds:{b.dataset}", "target": f"ot:{b.id}"})
    return {"nodes": nodes, "edges": edges}


def columns_of(db: Session, dataset: str, column: str) -> dict[str, list[dict]]:
    up = db.scalars(select(ColumnLineage).where(ColumnLineage.output_dataset == dataset,
                                                ColumnLineage.output_column == column))
    down = db.scalars(select(ColumnLineage).where(ColumnLineage.input_dataset == dataset,
                                                  ColumnLineage.input_column == column))
    return {"upstream": [{"dataset": c.input_dataset, "column": c.input_column, "transform": c.transform} for c in up],
            "downstream": [{"dataset": c.output_dataset, "column": c.output_column, "transform": c.transform}
                           for c in down]}


def dataset_dict(db: Session, d: Dataset) -> dict[str, Any]:
    txs = committed(db, d.name)
    return {"name": d.name, "description": d.description, "markings": d.markings, "schema": d.schema,
            "checks": d.checks, "primary_key": d.primary_key, "created_by": d.created_by,
            "updated_at": d.updated_at.isoformat() if d.updated_at else None, "transactions": len(txs),
            "last_tx": txs[-1].id if txs else None, "rows_last_tx": txs[-1].rows if txs else 0}


def tx_dict(t: DatasetTransaction) -> dict[str, Any]:
    return {"id": t.id, "dataset": t.dataset, "kind": t.kind, "rows": t.rows, "status": t.status, "files": len(t.files),
            "origin": t.origin, "checks": t.checks, "created_by": t.created_by, "message": t.message,
            "created_at": t.created_at.isoformat() if t.created_at else None}
