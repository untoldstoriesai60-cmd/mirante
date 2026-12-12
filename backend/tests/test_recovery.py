import sqlite3
from contextlib import closing

import pytest

from app.recovery import transfer


def test_online_backup_and_restore(tmp_path):
    active = tmp_path / "base.db"
    saved = tmp_path / "cópia.db"
    new = tmp_path / "outra.db"
    with closing(sqlite3.connect(active)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(
            "CREATE TABLE projects(id INTEGER);CREATE TABLE audit_log(id INTEGER);CREATE TABLE observations(id INTEGER);INSERT INTO projects VALUES(1);"
        )
        digest = transfer(active, saved)
        assert saved.stat().st_mode & 0o777 == 0o600
        db.execute("INSERT INTO projects VALUES(2)")
        db.commit()
        with pytest.raises(FileExistsError):
            transfer(saved, active, digest)
        with pytest.raises(ValueError, match="divergente"):
            transfer(saved, new, "0" * 64)
        assert not new.exists()
        assert transfer(saved, new, digest) == digest
        with closing(sqlite3.connect(new)) as restored:
            assert restored.execute("SELECT * FROM projects").fetchall() == [(1,)]
        assert db.execute("SELECT count(*) FROM projects").fetchone() == (2,)


def test_wrong_database(tmp_path):
    source = tmp_path / "outro.db"
    source.touch()
    out = tmp_path / "nova.db"
    with pytest.raises(ValueError, match="tabelas"):
        transfer(source, out)
    assert not out.exists()
