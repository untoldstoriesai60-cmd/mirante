"""Cópia consistente de um Mirante SQLite e recuperação em arquivo novo."""

import argparse
import hashlib
import hmac
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def digest(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(db):
    db.execute("PRAGMA trusted_schema=OFF")
    if (
        db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("Falha de integridade na cópia.")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if not {"projects", "audit_log", "observations"} <= tables:
        raise ValueError("Banco sem as tabelas do Mirante.")


def transfer(source: Path, destination: Path, expected: str | None = None) -> str:
    """Sem expected cria uma cópia online. Na restauração, verifica o arquivo antes de abri-lo."""
    if not source.is_file():
        raise FileNotFoundError(source)
    if any(os.path.lexists(str(destination) + suffix) for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Use um caminho novo para o destino.")
    with TemporaryDirectory(dir=destination.parent) as tmp:
        fresh = Path(tmp) / "dados.db"
        if expected is None:
            with (
                closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as src,
                closing(sqlite3.connect(fresh)) as target,
            ):
                src.backup(target, pages=256)
                target.execute("PRAGMA journal_mode=DELETE")
                validate(target)
        else:
            shutil.copyfile(source, fresh)
            if not hmac.compare_digest(digest(fresh), expected.strip().lower()):
                raise ValueError("SHA-256 divergente. Restauração cancelada.")
            with closing(sqlite3.connect(fresh.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
                validate(db)
        fresh.chmod(0o600)
        checksum = digest(fresh)
        # Publicação atômica, sem substituir um arquivo criado em paralelo.
        os.link(fresh, destination)
        return checksum


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for action in ("backup", "restore"):
        cmd = commands.add_parser(action)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("destination", type=Path)
        if action == "restore":
            cmd.add_argument("--sha256", required=True)
    args = cli.parse_args()
    try:
        print(transfer(args.source, args.destination, getattr(args, "sha256", None)))
    except (ValueError, TypeError, OSError, sqlite3.Error) as exc:
        cli.exit(1, f"Falha na operação SQLite. {exc}\n")


if __name__ == "__main__":
    main()
