"""Operações de escrita idempotentes (upsert) usadas pelos conectores, pela ontologia e pelo seed."""

import unicodedata
from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, EntityType, Event, Indicator, Observation, Relation
from .provenance import iso, record
from .security import apply_markings


def normalize(text: str) -> str:
    """Minúsculas sem acentos — usado para busca tolerante a acentuação."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def build_search_text(name: str, description: str = "", tags: Iterable[str] = (), extra: str = "") -> str:
    return normalize(" ".join([name, description, " ".join(tags), extra]))


def upsert_entity(
    db: Session,
    id: str,
    type_key: str,
    name: str,
    *,
    description: str | None = None,
    properties: dict[str, Any] | None = None,
    tags: list[str] | None = None,
    lat: float | None = None,
    lon: float | None = None,
    source: str = "manual",
    merge_properties: bool = True,
    markings: list[str] | None = None,
) -> Entity:
    ent = db.get(Entity, id)
    if ent is None:
        ent = Entity(id=id, type_key=type_key, name=name, description=description or "", properties={},
                     tags=[], source=source, markings=[], marking_key="")
        db.add(ent)
        et = db.get(EntityType, type_key)
        if et is not None and et.markings:
            apply_markings(ent, et.markings)
    if markings:
        apply_markings(ent, markings)
    ent.type_key = type_key
    ent.name = name
    if description is not None:
        ent.description = description
    if properties is not None:
        ent.properties = {**(ent.properties or {}), **properties} if merge_properties else properties
    if tags is not None:
        ent.tags = sorted(set((ent.tags or []) + tags))
    if lat is not None and lon is not None:
        ent.lat, ent.lon = float(lat), float(lon)
    ent.source = source
    props_txt = " ".join(str(v) for v in (ent.properties or {}).values() if isinstance(v, str | int))
    ent.search_text = build_search_text(ent.name, ent.description, ent.tags or [], props_txt)
    record(db, "entity", id, ent.properties.get("ceg") or id, ent.properties.get("data_referencia"),
           {"name": name, "properties": ent.properties, "lat": ent.lat, "lon": ent.lon})
    return ent


def upsert_relation(
    db: Session, source_id: str, target_id: str, kind: str, *, properties: dict | None = None,
    source: str = "manual", valid_from: date | None = None, valid_to: date | None = None,
) -> Relation:
    rel = db.scalar(
        select(Relation).where(
            Relation.source_id == source_id, Relation.target_id == target_id, Relation.kind == kind
        )
    )
    if rel is None:
        rel = Relation(source_id=source_id, target_id=target_id, kind=kind, properties=properties or {},
                       source=source, valid_from=valid_from, valid_to=valid_to)
        db.add(rel)
    else:
        if properties:
            rel.properties = {**(rel.properties or {}), **properties}
        if valid_from is not None:
            rel.valid_from = valid_from
        if valid_to is not None:
            rel.valid_to = valid_to
    return rel


def ensure_indicator(
    db: Session, key: str, label: str, *, unit: str = "", source: str = "", frequency: str = "",
    description: str = "",
) -> Indicator:
    ind = db.get(Indicator, key)
    if ind is None:
        ind = Indicator(key=key, label=label)
        db.add(ind)
    ind.label, ind.unit, ind.source, ind.frequency = label, unit, source, frequency
    if description:
        ind.description = description
    db.flush()
    return ind


def upsert_observations(
    db: Session, indicator: str, rows: Iterable[tuple[str, date, float]]
) -> int:
    """rows = (entity_id, data, valor). Retorna o número de linhas gravadas."""
    rows = list(rows)
    if not rows:
        return 0
    existing = {
        (o.entity_id, o.date): o
        for o in db.scalars(select(Observation).where(Observation.indicator == indicator))
    }
    seen: set[tuple[str, date]] = set()
    n = 0
    for entity_id, d, value in rows:
        if value is None or (entity_id, d) in seen:
            continue
        seen.add((entity_id, d))
        obs = existing.get((entity_id, d))
        key = f"{indicator}|{entity_id}|{d.isoformat()}"
        record(db, "observation", key, key, d.isoformat(), {"value": float(value)}, obs.value if obs else None)
        if obs is None:
            db.add(Observation(indicator=indicator, entity_id=entity_id, date=d, value=float(value)))
        else:
            obs.value = float(value)
        n += 1
    return n


def upsert_event(
    db: Session, id: str, kind: str, title: str, occurred_at: datetime, *, source: str,
    lat: float | None = None, lon: float | None = None, magnitude: float | None = None,
    entity_id: str | None = None, url: str | None = None, properties: dict | None = None,
) -> Event:
    ev = db.get(Event, id)
    if ev is None:
        ev = Event(id=id, kind=kind, title=title, occurred_at=occurred_at, source=source)
        db.add(ev)
    ev.kind, ev.title, ev.occurred_at, ev.source = kind, title, occurred_at, source
    ev.lat, ev.lon, ev.magnitude, ev.entity_id, ev.url = lat, lon, magnitude, entity_id, url
    ev.properties = properties or {}
    record(db, "event", id, id.partition(":")[2] or id, iso(occurred_at),
           {"title": title, "lat": lat, "lon": lon, "magnitude": magnitude, "properties": ev.properties})
    return ev
