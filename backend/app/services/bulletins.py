"""Autorização de informes e cadeia de integridade por documento."""

import hashlib
import hmac
import json
from datetime import UTC
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator
from sqlalchemy import func, select

from ..config import get_settings
from ..models import Bulletin, Incident, PipelineRun, ProjectMember, Twin, Watch, WatchRevision, utcnow
from .provenance import iso
from .twins import Strict


class Draft(Strict):
    title: str = Field(min_length=2, max_length=130)
    text: str = Field("", max_length=3000)
    private: str = Field("", max_length=1000)
    purpose: str = Field(min_length=4, max_length=220)
    access: Literal["team", "restricted"] = "team"
    readers: list[str] = Field(default_factory=list, max_length=50)
    days: int = Field(ge=1, le=365)
    ai: bool = False

    @model_validator(mode="after")
    def validate_input(self):
        if any(
            "\x00" in value for value in [self.text, self.title, self.purpose, self.private, *self.readers]
        ):
            raise ValueError("Texto inválido.")
        if (self.access == "team" and self.readers) or any(not r or len(r) > 120 for r in self.readers):
            raise ValueError("Liste somente membros do projeto em informes restritos.")
        if bool(self.text) == self.ai:
            raise ValueError("Escreva um texto ou solicite uma minuta com IA.")
        return self


def summary(db, project):
    def count(model, *filters):
        return db.scalar(select(func.count()).select_from(model).where(model.project_id == project, *filters))

    return {
        "casos_abertos": count(Incident, Incident.status.in_(["open", "investigating"])),
        "alertas_abertos": db.scalar(
            select(func.count())
            .select_from(WatchRevision)
            .join(Watch, WatchRevision.watch_id == Watch.id)
            .where(Watch.project_id == project, WatchRevision.status == "open")
        ),
        "fluxos_pendentes": count(PipelineRun, PipelineRun.status == "pending"),
        "unidades_em_deficit": count(
            Twin,
            ((Twin.active.is_(True)) & (Twin.capacity < Twin.demand))
            | ((Twin.active.is_(False)) & (Twin.demand > 0)),
        ),
    }


def recipients(db, project, body):
    if body.readers:
        actual = set(
            db.scalars(
                select(ProjectMember.username).where(
                    ProjectMember.project_id == project, ProjectMember.username.in_(body.readers)
                )
            )
        )
        if actual != set(body.readers):
            raise HTTPException(422, "Confira os nomes de usuário e as permissões do projeto.")
    return sorted(set(body.readers))


def key():
    return get_settings().bulletin_key.get_secret_value().encode()


def digest(data):
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hmac.digest(key(), raw, "sha256").hex() if key() else hashlib.sha256(raw).hexdigest()


def fingerprint(item):
    return digest([item.id, item.project_id, iso(item.created_at), iso(item.expires_at), item.content])


def seal(item, actor, action):
    previous = item.history[-1]["seal"] if item.history else ""
    entry = {
        "actor": actor,
        "action": action,
        "at": iso(utcnow()),
        "version": len(item.history) + 1,
        "fingerprint": fingerprint(item),
    }
    item.history = [*item.history, dict(entry, seal=digest([previous, entry]))]


def verify(item: Bulletin):
    last = ""
    try:
        for index, row in enumerate(item.history, 1):
            event = {k: v for k, v in row.items() if k != "seal"}
            if event["version"] != index or not hmac.compare_digest(row["seal"], digest([last, event])):
                return False
            last = row["seal"]
        return bool(
            last
            and item.version == len(item.history)
            and hmac.compare_digest(item.history[-1]["fingerprint"], fingerprint(item))
        )
    except (TypeError, KeyError, ValueError, AttributeError, IndexError):
        return False


def expired(item):
    expiry = item.expires_at
    return (expiry if expiry.tzinfo else expiry.replace(tzinfo=UTC)) <= utcnow()


def allowed(item, user, writable):
    c = item.content
    if not c or expired(item):
        return False
    if user.has("admin") or c["owner"] == user.username:
        return True
    if c["status"] != "published" and not writable:
        return False
    return c["access"] == "team" or user.username in c["readers"]


def show(item, user, writable):
    c = item.content
    result = {
        k: c[k]
        for k in ("title", "text", "access", "owner", "purpose", "status", "ai", "comments", "metrics")
    }
    if user.has("admin") or c["owner"] == user.username:
        result.update(private=c["private"], readers=c["readers"])
    return {
        **result,
        "id": item.id,
        "version": item.version,
        "created": iso(item.created_at),
        "expires": iso(item.expires_at),
        "review": writable and c["status"] == "pending" and c["owner"] != user.username,
        "events": [{k: event[k] for k in ("version", "actor", "action", "at")} for event in item.history],
    }
