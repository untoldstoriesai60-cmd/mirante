"""Sala por projeto. A IA prepara minutas com totais e nunca publica por si."""

import json
from datetime import timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..models import Bulletin, utcnow
from ..services import bulletins as b
from ..services import incidents, llm
from ..services.provenance import iso
from ..services.twins import Strict
from .plans import upcoming
from .studio import _commit


def no_cache(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/api/projects/{project_id}/center", dependencies=[Depends(no_cache)])


def rows(db, project_id):
    return db.scalars(
        select(Bulletin).where(Bulletin.project_id == project_id).order_by(Bulletin.created_at.desc())
    )


def human(user):
    if user.username == "automacao":
        raise HTTPException(403, "A sala exige uma conta pessoal.")


@router.get("")
def center(project_id: int, user: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    human(user)
    incidents.access(db, project_id, user)
    writable = incidents.can_edit(db, project_id, user)
    items = []
    invalid = 0
    retired = 0
    for item in rows(db, project_id):
        if not b.verify(item):
            invalid += 1
        elif item.content and b.expired(item):
            retired += 1
        elif b.allowed(item, user, writable):
            items.append(b.show(item, user, writable))
    result = {
        "metrics": b.summary(db, project_id),
        "at": iso(utcnow()),
        "items": items,
        "plans": upcoming(db, project_id),
        "signed": bool(b.key()),
    }
    if user.has("admin"):
        result.update(invalid=invalid, expired=retired)
    return result


def generate(metrics):
    try:
        msg = llm.chat(
            [
                {
                    "role": "system",
                    "content": "Redija em português um boletim curto com os quatro totais fornecidos. Não infira causas nem emita ordens. Use apenas estes números.",
                },
                {"role": "user", "content": json.dumps(metrics)},
            ],
            temperature=0,
        )
    except llm.LLMUnavailable as exc:
        raise HTTPException(503, "Modelo indisponível. Você ainda pode escrever um informe manual.") from exc
    text = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(text, str) or not text.strip() or len(text) > 3000 or "\x00" in text:
        raise HTTPException(502, "O modelo devolveu um texto inválido.")
    return text.strip()


@router.post("", status_code=201)
def create(
    project_id: int, body: b.Draft, user: User = Depends(require("analyst")), db: Session = Depends(get_db)
):
    human(user)
    incidents.access(db, project_id, user, write=True)
    readers = b.recipients(db, project_id, body)
    metrics = b.summary(db, project_id)
    text = generate(metrics) if body.ai else body.text
    now = utcnow()
    item = Bulletin(
        id=uuid4().hex,
        project_id=project_id,
        created_at=now,
        expires_at=now + timedelta(days=body.days),
        content={
            **body.model_dump(),
            "text": text,
            "owner": user.username,
            "readers": readers,
            "metrics": metrics,
            "status": "pending" if body.ai else "published",
            "comments": [],
        },
        history=[],
    )
    b.seal(item, user.username, "draft" if body.ai else "publish")
    db.add(item)
    _commit(db)
    return b.show(item, user, True)


class Change(Strict):
    version: int = Field(ge=1)
    action: Literal["comment", "approve", "reject"]
    note: str = Field(min_length=1, max_length=600, pattern=r"^[^\x00]+$")


@router.post("/{key}/actions")
def update(
    project_id: int,
    key: str,
    body: Change,
    user: User = Depends(require("analyst")),
    db: Session = Depends(get_db),
):
    human(user)
    incidents.access(db, project_id, user, write=True)
    item = db.get(Bulletin, key)
    if not item or item.project_id != project_id or not b.verify(item) or not b.allowed(item, user, True):
        raise HTTPException(404, "Informe indisponível.")
    if item.version != body.version:
        raise HTTPException(409, "O informe mudou. Leia a nova versão antes de decidir.")
    content = item.content.copy()
    if body.action != "comment":
        if content["status"] != "pending":
            raise HTTPException(409, "Minuta já decidida.")
        if content["owner"] == user.username:
            raise HTTPException(403, "Outro analista deve revisar a minuta.")
        content["status"] = "published" if body.action == "approve" else "rejected"
    elif content["status"] != "published":
        raise HTTPException(409, "Só é possível comentar informes publicados.")
    if len(content["comments"]) >= 100:
        raise HTTPException(409, "Abra um novo informe para continuar a conversa.")
    content["comments"] = [
        *content["comments"],
        {"action": body.action, "author": user.username, "note": body.note, "at": iso(utcnow())},
    ]
    item.content = content
    b.seal(item, user.username, body.action)
    _commit(db)
    return b.show(item, user, True)


@router.post("/purge")
def purge(project_id: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    incidents.access(db, project_id, user, write=True)
    count = 0
    for item in rows(db, project_id):
        if item.content and b.expired(item) and b.verify(item):
            item.content = {}
            b.seal(item, user.username, "purge")
            count += 1
    _commit(db)
    return {"purged": count}


@router.get("/receipts")
def receipts(project_id: int, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    incidents.access(db, project_id, user)
    return {
        "project": project_id,
        "at": iso(utcnow()),
        "algorithm": "HMAC-SHA256" if b.key() else "SHA256",
        "documents": [
            {
                "id": item.id,
                "version": item.version,
                "valid": (valid := b.verify(item)),
                "history": item.history if valid else [],
            }
            for item in rows(db, project_id)
        ],
    }
