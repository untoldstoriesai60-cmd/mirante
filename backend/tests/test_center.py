"""Visibilidade, revisão, expiração de informes e coleta pública."""

import json
from datetime import timedelta

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.auth import User, current_user
from app.config import get_settings
from app.connectors.base import IngestContext
from app.connectors.compras import uasg
from app.main import app
from app.models import AuditLog, Bulletin, Observation, ProjectMember, utcnow
from app.services import bulletins, llm

DRAFT = dict(
    title="Plantão de Belém",
    text="Passagem de turno",
    private="nota confidencial",
    purpose="Acompanhar capacidade",
    days=1,
)


def room(client, name):
    res = client.post("/api/projects", json={"name": name, "demo": True})
    assert res.status_code == 201
    base = "/api/projects/" + str(res.json()["id"])
    for username, role in [("bia", "analyst"), ("rui", "analyst"), ("vera", "viewer"), ("lu", "analyst")]:
        assert client.put(base + "/members", json={"username": username, "role": role}).is_success
    return base + "/center"


def login(monkeypatch, name, role="analyst"):
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(name, [role]))


def test_room_access(client, monkeypatch, db):
    path = room(client, "Centro Norte")
    other = room(client, "Centro Sul")
    login(monkeypatch, "bia")
    draft = dict(**DRAFT, access="restricted", readers=["rui", "vera"])
    assert client.post(path, json={**draft, "readers": ["ausente"]}).status_code == 422
    assert client.post(path, json={**draft, "text": "   "}).status_code == 422
    assert client.post(path, json={**draft, "days": 0}).status_code == 422
    res = client.post(path + "?token=valor-reservado", json=draft)
    assert res.status_code == 201, res.text
    assert res.json()["private"] == DRAFT["private"]
    row = db.scalar(select(AuditLog).where(AuditLog.path.startswith(path)).order_by(AuditLog.id.desc()))
    assert row.path == path
    suffix = "/" + res.json()["id"] + "/actions"
    comment = dict(action="comment", note="Em análise", version=1)
    login(monkeypatch, "lu")
    assert client.get(path).json()["items"] == []
    assert client.post(path + suffix, json=comment).status_code == 404
    login(monkeypatch, "vera", "viewer")
    assert client.post(path + suffix, json=comment).status_code == 403
    assert client.get(path + "/receipts").status_code == 403
    login(monkeypatch, "rui")
    result = client.get(path)
    assert "no-store" in result.headers["cache-control"]
    data = result.json()["items"][0]
    assert "private" not in data and "readers" not in data
    assert client.post(other + suffix, json=comment).status_code == 404
    changed = client.post(path + suffix, json=comment)
    assert changed.json()["version"] == 2 and "private" not in changed.json()
    assert client.post(path + suffix, json=comment).status_code == 409
    for name, status in [("automacao", 403), ("desconhecido", 404)]:
        login(monkeypatch, name)
        assert client.get(path).status_code == status


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_independent_review(client, monkeypatch, decision):
    path = room(client, "Parecer " + decision)

    def chat(messages, temperature):
        assert json.loads(messages[1]["content"]) == client.get(path).json()["metrics"]
        assert DRAFT["private"] not in str(messages)
        return {"content": "Minuta com quatro totais"}

    monkeypatch.setattr(llm, "chat", chat)
    draft = client.post(path, json={**DRAFT, "ai": True, "text": ""}).json()
    assert draft["status"] == "pending" and not draft["review"]
    edit = path + "/" + draft["id"] + "/actions"
    review = dict(action=decision, note="Conferi os totais", version=1)
    assert client.post(edit, json=review).status_code == 403
    login(monkeypatch, "vera", "viewer")
    assert client.get(path).json()["items"] == []
    login(monkeypatch, "rui")
    assert client.get(path).json()["items"][0]["review"]
    assert client.post(edit, json={**review, "action": "comment"}).status_code == 409
    result = client.post(edit, json=review)
    assert result.json()["status"] == ("published" if decision == "approve" else "rejected")
    assert client.post(edit, json={**review, "version": 2}).status_code == 409
    login(monkeypatch, "vera", "viewer")
    assert len(client.get(path).json()["items"]) == int(decision == "approve")


def test_integrity_and_purge(client, db, monkeypatch):
    path = room(client, "Integridade")
    monkeypatch.setattr(get_settings(), "bulletin_key", SecretStr("a" * 32))
    assert client.get(path).json()["signed"]
    one, two = [client.post(path, json=DRAFT).json()["id"] for _ in range(2)]
    assert client.post(path + "/purge").json() == {"purged": 0}
    row = db.get(Bulletin, one)
    row.content["title"] = "Tentativa de adulteração"
    assert not bulletins.verify(row)
    row.content = {**row.content, "title": "Modificado"}
    db.commit()
    assert client.get(path).json()["invalid"] == 1
    later = utcnow() + timedelta(days=2)
    monkeypatch.setattr(bulletins, "utcnow", lambda: later)
    data = client.get(path).json()
    assert data["items"] == [] and data["expired"] == 1
    assert client.post(path + "/purge").json() == {"purged": 1}
    db.expire_all()
    assert db.get(Bulletin, two).content == {}
    receipt = client.get(path + "/receipts")
    assert DRAFT["private"] not in receipt.text and DRAFT["text"] not in receipt.text
    assert receipt.json()["algorithm"] == "HMAC-SHA256"
    docs = {r["id"]: r for r in receipt.json()["documents"]}
    assert docs[one]["valid"] is False and docs[two]["valid"]
    assert docs[two]["history"][-1]["action"] == "purge"


def test_uasg_pagination(db):
    def response(request):
        assert request.url.params["siglaUf"] == "PA" and request.url.params["statusUasg"] == "true"
        page = int(request.url.params["pagina"])
        item = {
            "codigoUasg": 1 if duplicate else page,
            "statusUasg": True,
            "siglaUf": "PA",
            "codigoMunicipioIbge": 1501402,
        }
        return httpx.Response(
            200,
            json={"totalRegistros": 2, "totalPaginas": 2, "paginasRestantes": 2 - page, "resultado": [item]},
        )

    with httpx.Client(transport=httpx.MockTransport(response)) as http:
        ctx = IngestContext(db, http)
        duplicate = True
        with pytest.raises(ValueError, match="repetida"):
            uasg(ctx, {"uf": "PA"})
        duplicate = False
        with pytest.raises(ValueError, match="UF"):
            uasg(ctx, {"uf": "--"})
        data = uasg(ctx, {"uf": "pa"})
        db.flush()
        assert data["unidades"] == 2 and data["municipios_identificados"] == 1
        row = db.scalars(select(Observation).where(Observation.indicator == data["indicador"])).one()
        assert row.entity_id == "uf:PA" and row.value == 2
        db.rollback()


def test_config_and_ollama_failure(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "keycloak_idp_hint", "govbr")
    monkeypatch.setattr(settings, "local_maps", True)
    monkeypatch.setattr(settings, "bulletin_key", SecretStr("segredo-de-teste" * 3))
    public = client.get("/api/auth/config")
    assert public.json()["idp_hint"] == "govbr" and public.json()["local_maps"]
    assert "segredo-de-teste" not in public.text
    path = room(client, "Minuta indisponível")

    def offline(*args, **kwargs):
        raise llm.LLMUnavailable("falha interna")

    monkeypatch.setattr(llm, "chat", offline)
    result = client.post(path, json={**DRAFT, "ai": True, "text": ""})
    assert result.status_code == 503 and "falha interna" not in result.text
    assert client.get(path).json()["items"] == []
    assert client.post(path, json=DRAFT).status_code == 201
    monkeypatch.setattr(settings, "bulletin_key", SecretStr("chave-de-teste-diferente" * 2))
    data = client.get(path).json()
    assert not data["items"] and data["invalid"] == 1


def test_restricted_review_and_revocation(client, monkeypatch, db):
    path = room(client, "Revisão restrita")
    monkeypatch.setattr(llm, "chat", lambda *args, **kwargs: {"content": "Minuta restrita"})
    login(monkeypatch, "bia")
    doc = client.post(
        path, json={**DRAFT, "ai": True, "text": "", "access": "restricted", "readers": ["rui", "vera"]}
    ).json()
    action = path + "/" + doc["id"] + "/actions"
    decision = dict(version=1, action="approve", note="Conferido")
    login(monkeypatch, "lu")
    assert client.get(path).json()["items"] == []
    assert client.post(action, json=decision).status_code == 404
    login(monkeypatch, "rui")
    assert client.post(action, json=decision).json()["status"] == "published"
    login(monkeypatch, "vera", "viewer")
    assert "private" not in client.get(path).json()["items"][0]
    member = db.get(ProjectMember, (int(path.split("/")[-2]), "vera"))
    db.delete(member)
    db.commit()
    assert client.get(path).status_code == 404
