"""Pesquisa universal: texto (tolerante a acentos) + semântica (embeddings locais via Ollama/pgvector)."""

import math
from typing import Any

from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import capabilities
from ..models import Entity, EntityType, Event, Indicator
from . import llm
from .store import normalize


def _entity_dict(e: Entity, score: float | None = None, type_labels: dict | None = None) -> dict[str, Any]:
    return {"id": e.id, "name": e.name, "type": e.type_key,
            "type_label": (type_labels or {}).get(e.type_key, e.type_key), "description": e.description,
            "lat": e.lat, "lon": e.lon, "source": e.source, "score": score}


def text_search(db: Session, q: str, *, types: list[str] | None = None, limit: int = 20,
                allowed: list[str] | None = None) -> list[Entity]:
    """Sem `allowed`, só objetos sem marcação entram (uso por agentes e pelo assistente)."""
    terms = [t for t in normalize(q).split() if len(t) > 1]
    if not terms:
        return []
    query = select(Entity).where(Entity.marking_key.in_(allowed or [""]))
    for t in terms:
        query = query.where(Entity.search_text.like(f"%{t}%"))
    if types:
        query = query.where(Entity.type_key.in_(types))
    rows = list(db.scalars(query.limit(limit * 5)))
    nq = normalize(q)
    # Ordena: nome exato > começa com > contém; tipos "maiores" primeiro
    rank = {"pais": 0, "uf": 1, "regiao": 2, "bioma": 3, "usina": 4, "porto": 4, "corredor": 4, "orgao": 5}

    def key(e: Entity):
        n = normalize(e.name)
        return (0 if n == nq else 1 if n.startswith(nq) else 2, rank.get(e.type_key, 6), len(e.name))

    return sorted(rows, key=key)[:limit]


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def semantic_search(db: Session, q: str, limit: int = 10,
                    allowed: list[str] | None = None) -> list[tuple[Entity, float]]:
    keys = set(allowed or [""])
    return [(e, s) for e, s in _semantic(db, q, limit * 3) if e.marking_key in keys][:limit]


def _semantic(db: Session, q: str, limit: int) -> list[tuple[Entity, float]]:
    vec = llm.embed([q])[0]
    if capabilities.pgvector:
        rows = db.execute(
            text("SELECT id, 1 - (embedding_vec <=> CAST(:v AS vector)) AS sim FROM entities "
                 "WHERE embedding_vec IS NOT NULL ORDER BY embedding_vec <=> CAST(:v AS vector) LIMIT :k"),
            {"v": str(vec), "k": limit},
        ).all()
        ents = {e.id: e for e in db.scalars(select(Entity).where(Entity.id.in_([r[0] for r in rows])))}
        return [(ents[r[0]], float(r[1])) for r in rows if r[0] in ents]
    scored = [(e, _cos(vec, e.embedding)) for e in db.scalars(select(Entity).where(Entity.embedding.is_not(None)))]
    return sorted(scored, key=lambda x: -x[1])[:limit]


def index_embeddings(db: Session, batch: int = 32, only_missing: bool = True) -> dict[str, Any]:
    """Gera embeddings das entidades (exceto municípios) com o modelo local."""
    q = select(Entity).where(Entity.type_key != "municipio", Entity.marking_key == "")
    if only_missing:
        q = q.where(Entity.embedding.is_(None))
    ents = list(db.scalars(q))
    dim = get_settings().embed_dim
    n = 0
    for i in range(0, len(ents), batch):
        chunk = ents[i:i + batch]
        vecs = llm.embed([f"{e.name}. {e.description}. Tipo: {e.type_key}" for e in chunk])
        for e, v in zip(chunk, vecs, strict=True):
            e.embedding = v
            if capabilities.pgvector and len(v) == dim:
                db.execute(text("UPDATE entities SET embedding_vec = CAST(:v AS vector) WHERE id = :id"),
                           {"v": str(v), "id": e.id})
            n += 1
        db.commit()
    return {"indexadas": n}


def universal(db: Session, q: str, *, semantic: bool = False, limit: int = 20,
              allowed: list[str] | None = None, present=None) -> dict[str, Any]:
    labels = {t.key: t.label for t in db.scalars(select(EntityType))}
    present = present or (lambda e, d: d)
    entities = [present(e, _entity_dict(e, None, labels)) for e in text_search(db, q, limit=limit, allowed=allowed)]
    sem: list[dict] = []
    sem_error = None
    if semantic:
        try:
            sem = [present(e, _entity_dict(e, round(s, 3), labels))
                   for e, s in semantic_search(db, q, limit=10, allowed=allowed)]
        except llm.LLMUnavailable as exc:
            sem_error = str(exc)
    nq = f"%{q.strip()}%"
    events = [
        {"id": ev.id, "kind": ev.kind, "title": ev.title, "occurred_at": ev.occurred_at.isoformat(),
         "lat": ev.lat, "lon": ev.lon, "url": ev.url, "source": ev.source}
        for ev in db.scalars(select(Event).where(Event.title.ilike(nq)).order_by(Event.occurred_at.desc()).limit(limit))
    ]
    indicators = [
        {"key": i.key, "label": i.label, "unit": i.unit, "source": i.source}
        for i in db.scalars(select(Indicator).where(or_(Indicator.label.ilike(nq), Indicator.key.ilike(nq))).limit(20))
    ]
    return {"query": q, "entities": entities, "semantic": sem, "semantic_error": sem_error, "events": events,
            "indicators": indicators}
