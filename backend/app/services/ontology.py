"""Motor de ontologia: validação de propriedades contra o esquema do tipo e execução de ações."""

import math
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Entity, EntityType, Event, Observation, Relation
from . import risk, scenarios

TYPE_CASTS = {"string": str, "integer": int, "number": float, "boolean": bool}


class ValidationError(ValueError):
    pass


def validate_properties(
    schema: dict[str, Any], props: dict[str, Any], partial: bool = False
) -> dict[str, Any]:
    errors, out = [], dict(props)
    for name, spec in schema.items():
        if (
            name not in props
            or props[name] is None
            or isinstance(props[name], str)
            and not props[name].strip()
        ):
            if spec.get("required") and not partial:
                errors.append(f"'{name}' é obrigatório")
            continue
        cast = TYPE_CASTS.get(spec.get("type", "string"))
        if cast:
            try:
                raw = props[name]
                if cast is bool:
                    if str(raw).lower() not in {"1", "0", "true", "false", "sim", "não", "nao"}:
                        raise ValueError
                    out[name] = str(raw).lower() in {"1", "true", "sim"}
                else:
                    if isinstance(raw, (list, dict, bool)) or (
                        cast is int and isinstance(raw, float) and not raw.is_integer()
                    ):
                        raise ValueError
                    out[name] = cast(raw)
                    if cast is float and not math.isfinite(out[name]):
                        raise ValueError
            except (TypeError, ValueError, OverflowError):
                errors.append(f"'{name}' deve ser do tipo {spec.get('type')}")
    if errors:
        raise ValidationError("; ".join(errors))
    return out


def type_stats(db: Session) -> dict[str, int]:
    return dict(db.execute(select(Entity.type_key, func.count()).group_by(Entity.type_key)).all())


def entity_detail(db: Session, entity_id: str, allowed: list[str] | None = None) -> dict[str, Any] | None:
    e = db.get(Entity, entity_id)
    if e is None:
        return None
    et = db.get(EntityType, e.type_key)
    out_rel = db.scalars(select(Relation).where(Relation.source_id == entity_id).limit(200))
    in_rel = db.scalars(select(Relation).where(Relation.target_id == entity_id).limit(200))
    names = {}
    rels = []
    for direction, items in (("out", out_rel), ("in", in_rel)):
        for r in items:
            other = r.target_id if direction == "out" else r.source_id
            names.setdefault(other, None)
            rels.append({"id": r.id, "kind": r.kind, "direction": direction, "other_id": other,
                         "properties": r.properties})
    for oid, nm in db.execute(select(Entity.id, Entity.name).where(
            Entity.id.in_(list(names)), Entity.marking_key.in_(allowed or [""]))).all():
        names[oid] = nm
    rels = [r for r in rels if names.get(r["other_id"]) is not None or not db.get(Entity, r["other_id"])]
    for r in rels:
        r["other_name"] = names.get(r["other_id"])
    indicators = sorted({i for (i,) in db.execute(select(Observation.indicator).where(
        Observation.entity_id == entity_id).distinct()).all()})
    recent_events = db.scalars(select(Event).where(Event.entity_id == entity_id)
                               .order_by(Event.occurred_at.desc()).limit(10))
    return {
        "id": e.id, "type": e.type_key, "type_label": et.label if et else e.type_key, "name": e.name,
        "description": e.description, "properties": e.properties, "tags": e.tags, "lat": e.lat, "lon": e.lon,
        "source": e.source, "updated_at": e.updated_at.isoformat() if e.updated_at else None,
        "markings": e.markings or [],
        "actions": et.actions if et else [], "relations": rels, "indicators": indicators,
        "events": [{"id": ev.id, "kind": ev.kind, "title": ev.title, "occurred_at": ev.occurred_at.isoformat()}
                   for ev in recent_events],
    }


def run_action(db: Session, entity_id: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
    e = db.get(Entity, entity_id)
    if e is None:
        raise KeyError(entity_id)
    et = db.get(EntityType, e.type_key)
    if not et or action not in (et.actions or []):
        raise ValidationError(f"Ação '{action}' não disponível para o tipo '{e.type_key}'")
    if action == "calcular_risco":
        return risk.score_one(db, entity_id)
    if action == "ativos_proximos":
        return {"ativos": risk.nearby_assets(db, entity_id, float(params.get("raio_km", 300)))}
    if action == "impacto_interrupcao":
        return scenarios.logistica(db, {"remover": [entity_id]})
    if action == "resumo_indicadores":
        out = {}
        for ind in sorted({i for (i,) in db.execute(select(Observation.indicator).where(
                Observation.entity_id == entity_id).distinct()).all()}):
            o = db.scalar(select(Observation).where(Observation.indicator == ind, Observation.entity_id == entity_id)
                          .order_by(Observation.date.desc()).limit(1))
            out[ind] = {"valor": o.value, "data": o.date.isoformat()}
        return {"indicadores": out}
    raise ValidationError(f"Ação '{action}' sem implementação")
