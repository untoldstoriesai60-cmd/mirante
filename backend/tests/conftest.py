import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="mirante-test-")
os.environ.setdefault("MIRANTE_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["MIRANTE_OLLAMA_URL"] = "http://ollama.test"
os.environ["MIRANTE_AUTH_ENABLED"] = "false"
os.environ["MIRANTE_INGEST_WORKER"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db(client):
    s = SessionLocal()
    yield s
    s.close()
