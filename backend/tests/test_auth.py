import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import auth
from app.config import get_settings


@pytest.fixture
def keycloak(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    s = get_settings()
    monkeypatch.setattr(s, "auth_enabled", True)
    monkeypatch.setattr(s, "automation_token", "segredo-teste")

    class FakeJWKS:
        def get_signing_key_from_jwt(self, token):
            return type("K", (), {"key": key.public_key()})()

    monkeypatch.setattr(auth, "_jwks_client", lambda: FakeJWKS())

    def token(roles, user="ana"):
        return jwt.encode({"preferred_username": user, "realm_access": {"roles": roles},
                           "iss": f"{s.keycloak_url}/realms/{s.keycloak_realm}", "exp": int(time.time()) + 300},
                          key, algorithm="RS256")

    return token


def test_requires_token(client, keycloak):
    assert client.get("/api/status").status_code == 401


def test_viewer_cannot_write(client, keycloak):
    h = {"Authorization": f"Bearer {keycloak(['viewer'])}"}
    assert client.get("/api/ontology/types", headers=h).status_code == 200
    r = client.post("/api/entities", headers=h, json={"type": "orgao", "name": "X"})
    assert r.status_code == 403


def test_analyst_and_admin(client, keycloak):
    analyst = {"Authorization": f"Bearer {keycloak(['analyst'], 'bia')}"}
    assert client.get("/api/governance/audit", headers=analyst).status_code == 403
    admin = {"Authorization": f"Bearer {keycloak(['admin'], 'root')}"}
    audit = client.get("/api/governance/audit", headers=admin).json()
    assert any(a["username"] == "bia" and a["status_code"] == 403 for a in audit)


def test_automation_token(client, keycloak):
    r = client.post("/api/workflows/webhook/nodered", headers={"X-Mirante-Token": "segredo-teste"}, json={})
    assert r.status_code == 200


def test_invalid_token(client, keycloak):
    r = client.get("/api/status", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401
