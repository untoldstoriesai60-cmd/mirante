"""Conexão com o banco. PostgreSQL é o alvo principal; SQLite funciona para testes e demos rápidas.

Extensões opcionais detectadas na inicialização:
- pgvector  -> busca semântica no próprio banco
- Apache AGE -> consultas Cypher sobre o grafo de conhecimento
"""

import logging
from collections.abc import Iterator
from dataclasses import dataclass

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


@dataclass
class Capabilities:
    postgres: bool = False
    pgvector: bool = False
    age: bool = False


capabilities = Capabilities()

_settings = get_settings()
_is_sqlite = _settings.database_url.startswith("sqlite")
engine = create_engine(
    _settings.database_url,
    pool_pre_ping=True,
    future=True,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _try(conn, sql: str) -> bool:
    try:
        with conn.begin_nested():
            conn.execute(text(sql))
        return True
    except Exception as exc:  # extensão indisponível
        log.info("Extensão indisponível (%s): %s", sql, str(exc).splitlines()[0])
        return False


# Colunas acrescentadas depois da primeira versão. Bases existentes recebem os valores padrão.
ADDED_COLUMNS = {
    "observation_requests": {"min_coverage": "FLOAT NOT NULL DEFAULT 90"},
    "entity_types": {"markings": "JSON DEFAULT '[]'"},
    "entities": {"markings": "JSON DEFAULT '[]'", "marking_key": "VARCHAR(200) DEFAULT ''"},
    "relations": {"valid_from": "DATE", "valid_to": "DATE"},
}


def _add_columns() -> None:
    from sqlalchemy import inspect

    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in ADDED_COLUMNS.items():
            existing = {c["name"] for c in inspector.get_columns(table)}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    log.info("Coluna %s.%s adicionada", table, name)


def init_db() -> Capabilities:
    from . import models  # noqa: F401 - registra as tabelas

    capabilities.postgres = engine.dialect.name == "postgresql"
    Base.metadata.create_all(engine)
    _add_columns()
    # Migração aditiva: os dados antigos continuam válidos sem inventar execuções de origem.
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO queue_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING"))
        created = conn.execute(text(
            "INSERT INTO projects (name, demo) VALUES ('Brasil', false) ON CONFLICT (name) DO NOTHING"
        ))
        if created.rowcount:
            from .services.incidents import synchronize

            with Session(bind=conn) as db:
                synchronize(db)
                db.commit()
    if not capabilities.postgres:
        return capabilities

    settings = get_settings()
    with engine.connect() as conn:
        capabilities.pgvector = _try(conn, "CREATE EXTENSION IF NOT EXISTS vector")
        if capabilities.pgvector:
            _try(
                conn,
                f"ALTER TABLE entities ADD COLUMN IF NOT EXISTS embedding_vec vector({settings.embed_dim})",
            )
        capabilities.age = _try(conn, "CREATE EXTENSION IF NOT EXISTS age")
        if capabilities.age:
            _try(conn, "LOAD 'age'")
            exists = conn.execute(
                text("SELECT count(*) FROM ag_catalog.ag_graph WHERE name = 'mirante'")
            ).scalar()
            if not exists:
                _try(conn, "SELECT ag_catalog.create_graph('mirante')")
        conn.commit()
    log.info("Capacidades do banco: %s", capabilities)
    return capabilities
