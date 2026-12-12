"""Avaliação periódica de recortes e séries sobre os dados já publicados."""

import hashlib
import json
import logging
from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from ..db import SessionLocal
from ..models import Event, Facility, Observation, Watch, WatchRevision, utcnow
from .provenance import iso
from .risk import haversine_km
from .store import normalize
from .territory import EventScope

log = logging.getLogger(__name__)
MAX_RESULTS = 10000
MAX_SCAN = 100000


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scope: EventScope | None = None
    term: str = Field("", max_length=100)
    facility: int | None = Field(None, gt=0)
    indicator: str = Field("", max_length=80)
    entity: str = Field("pais:BR", min_length=1, max_length=160)
    minimum: int = Field(1, ge=1, le=MAX_RESULTS)

    @model_validator(mode="after")
    def check_mode(self):
        if self.indicator:
            if self.scope is not None or self.term or self.facility:
                raise ValueError("Uma série não admite filtros de evento.")
        elif self.scope is None:
            raise ValueError("Informe um recorte ou uma série.")
        return self


def _snapshot(db: Session, watch: Watch, rule: Rule) -> dict:
    if rule.indicator:
        points = db.scalars(
            select(Observation)
            .where(Observation.indicator == rule.indicator, Observation.entity_id == rule.entity)
            .order_by(Observation.date.desc())
            .limit(MAX_RESULTS + 1)
        )
        return {str(p.date): {"title": str(p.date), "value": p.value} for p in points}
    filters, _ = rule.scope.resolve()
    center = None
    if rule.facility:
        item = db.get(Facility, rule.facility)
        if not item or item.project_id != watch.project_id:
            raise ValueError("Cadastro geográfico indisponível.")
        center = item.profile
        # A primeira faixa só reduz candidatos. O círculo usa a distância na esfera.
        delta = center["radius"] / 110
        filters += [Event.lat.between(center["lat"] - delta, center["lat"] + delta), Event.lon.is_not(None)]
    query = select(Event).where(*filters).limit(MAX_SCAN + 1).execution_options(yield_per=250)
    result = {}
    needle = normalize(rule.term)
    for idx, e in enumerate(db.scalars(query)):
        if idx >= MAX_SCAN:
            raise ValueError("Mais de 100 mil candidatos. Restrinja o período, a UF ou o tipo.")
        if needle and needle not in normalize(e.title):
            continue
        distance = None
        if center:
            distance = haversine_km(center["lat"], center["lon"], e.lat, e.lon)
            if distance > center["radius"]:
                continue
        attributes = json.dumps(e.properties, sort_keys=True, ensure_ascii=False).encode()
        result[e.id] = {
            "title": e.title,
            "at": iso(e.occurred_at),
            "entity": e.entity_id,
            "value": e.properties.get("valor_global", e.properties.get("valor_estimado", e.magnitude)),
            "status": e.properties.get("situacao"),
            "deadline": e.properties.get("encerramento"),
            "source": e.source,
            "url": e.url,
            "lat": e.lat,
            "lon": e.lon,
            **({"city": e.properties["municipio"]} if e.properties.get("municipio") else {}),
            "distance": round(distance, 2) if distance is not None else None,
            "digest": hashlib.sha256(attributes).hexdigest(),
        }
        if len(result) > MAX_RESULTS:
            break
    return result


def changes(before: dict, after: dict) -> dict[str, set[str]]:
    return {
        "added": after.keys() - before.keys(),
        "removed": before.keys() - after.keys(),
        "changed": {key for key in before.keys() & after.keys() if before[key] != after[key]},
    }


def evaluate(db: Session, watch: Watch) -> None:
    rule = Rule.model_validate(watch.config)
    watch.checked_at = utcnow()
    try:
        current = _snapshot(db, watch, rule)
        if len(current) > MAX_RESULTS:
            raise ValueError("Mais de 10 mil resultados. Crie um recorte mais específico.")
    except ValueError as exc:
        watch.error = str(exc)
        return
    watch.error = ""
    last = db.scalar(
        select(WatchRevision)
        .where(WatchRevision.watch_id == watch.id)
        .order_by(WatchRevision.sequence.desc())
        .limit(1)
    )
    diff = changes(last.snapshot if last else {}, current)
    count = sum(map(len, diff.values()))
    if last and not count:
        return
    status = "base" if not last else "open" if count >= rule.minimum else "info"
    priority = "alta" if count >= rule.minimum * 5 else "média" if count >= rule.minimum * 2 else "normal"
    summary = {k: len(v) if last else 0 for k, v in diff.items()}
    summary.update(total=len(current), priority=priority if status == "open" else None)
    if rule.facility:
        profile = db.get(Facility, rule.facility).profile
        summary["area"] = {k: profile[k] for k in ("name", "lat", "lon", "radius")}
    db.add(
        WatchRevision(
            watch_id=watch.id,
            sequence=last.sequence + 1 if last else 1,
            snapshot=current,
            summary=summary,
            status=status,
        )
    )


def sweep(*, force: bool = False) -> None:
    """Cada monitor tem transação própria. Uma revisão concorrente vence pela versão."""
    due = utcnow() - timedelta(minutes=5)
    with SessionLocal() as db:
        query = select(Watch.id).where(Watch.active)
        if not force:
            query = query.where(or_(Watch.checked_at.is_(None), Watch.checked_at <= due))
        ids = db.scalars(query).all()
    for key in ids:
        with SessionLocal() as db:
            try:
                item = db.get(Watch, key)
                if item and item.active:
                    evaluate(db, item)
                    db.commit()
            except (StaleDataError, IntegrityError):
                db.rollback()
            except Exception:
                log.exception("Não foi possível atualizar o monitor %s", key)
