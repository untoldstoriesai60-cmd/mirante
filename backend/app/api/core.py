"""Rotas: sistema, ontologia, entidades/relações, grafo, geo e busca."""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import User, current_user, require
from ..config import get_settings
from ..db import capabilities, get_db
from ..models import Entity, EntityType, Event, LinkType, Relation, Twin
from ..seed.loader import relation_kinds
from ..services import graph as graph_svc
from ..services import incidents, llm, ontology, security
from ..services import search as search_svc
from ..services.provenance import iso
from ..services.store import normalize, upsert_entity, upsert_relation

router = APIRouter(prefix="/api")


# --------------------------------------------------------------------------- sistema
@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/status")
def status(db: Session = Depends(get_db), _: User = Depends(current_user)) -> dict[str, Any]:
    s = get_settings()
    return {
        "app": s.app_name, "version": "0.1.0",
        "database": {"dialect": db.get_bind().dialect.name, "pgvector": capabilities.pgvector, "age": capabilities.age},
        "llm": llm.status(), "auth_enabled": s.auth_enabled, "nodered_url": s.nodered_url,
        "entity_counts": ontology.type_stats(db),
    }


# --------------------------------------------------------------------------- ontologia
class PropertySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    type: Literal["number", "integer", "string", "boolean"]
    label: str = Field("", max_length=120)
    unit: str = Field("", max_length=40)
    required: bool = False


class KeyLabel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    label: str = Field(min_length=1, max_length=120)


class TypeIn(KeyLabel):
    description: str = Field("", max_length=1500)
    icon: str = Field("circle", max_length=40)
    color: str = Field("#64748b", pattern=r"^#[0-9a-fA-F]{6}$")
    properties_schema: dict[str, PropertySpec] = Field(default_factory=dict, max_length=48)
    actions: list[
        Literal["calcular_risco", "ativos_proximos", "impacto_interrupcao", "resumo_indicadores"]
    ] = Field(default_factory=list, max_length=4)

    @field_validator("properties_schema")
    @classmethod
    def validate_keys(cls, value):
        import re

        if any(
            not re.fullmatch("[a-z][a-z0-9_]{0,63}", k) or k in {"constructor", "prototype"} for k in value
        ):
            raise ValueError("Use chaves em minúsculas, sem espaços ou acentos.")
        return value


class LinkInput(KeyLabel):
    start: str
    end: str


@router.get("/ontology/links")
def link_types(db: Session = Depends(get_db), _: User = Depends(require("viewer"))):
    return [
        LinkInput.model_validate(link, from_attributes=True)
        for link in db.scalars(select(LinkType).order_by(LinkType.key))
    ]


@router.post("/ontology/links", status_code=201)
def new_link(body: LinkInput, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    if body.key in relation_kinds() or db.scalar(select(Relation.id).where(Relation.kind == body.key)):
        raise HTTPException(409, "Relação já usada pelo catálogo.")
    if not db.get(EntityType, body.start) or not db.get(EntityType, body.end):
        raise HTTPException(422, "Confira os tipos de origem e destino.")
    db.add(LinkType(**body.model_dump()))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Relação já cadastrada.") from exc
    return body


@router.get("/ontology/types")
def list_types(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[dict[str, Any]]:
    counts = ontology.type_stats(db)
    return [
        {
            "key": t.key,
            "label": t.label,
            "description": t.description,
            "icon": t.icon,
            "color": t.color,
            "properties_schema": t.properties_schema,
            "actions": t.actions,
            "count": counts.get(t.key, 0),
        }
        for t in db.scalars(select(EntityType).order_by(EntityType.label))
    ]


@router.put("/ontology/types/{key}")
def save_type(
    key: str,
    body: TypeIn,
    create: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(require("admin")),
):
    if key != body.key:
        raise HTTPException(400, "Chave divergente")
    et = db.get(EntityType, key)
    if create and et:
        raise HTTPException(409, "Tipo já cadastrado.")
    schema = {k: {**v.model_dump(), "label": v.label or k} for k, v in body.properties_schema.items()}
    if et and schema != et.properties_schema:
        for props in db.scalars(
            select(Entity.properties).where(Entity.type_key == key).execution_options(yield_per=500)
        ):
            try:
                ontology.validate_properties(schema, props)
            except ontology.ValidationError as exc:
                raise HTTPException(409, f"Há registros incompatíveis com o novo esquema. {exc}") from exc
    et = et or EntityType(key=key)
    et.properties_schema = schema
    for f, v in body.model_dump(exclude={"properties_schema"}).items():
        setattr(et, f, v)
    db.add(et)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Tipo já cadastrado.") from exc
    return {"ok": True}


@router.delete("/ontology/types/{key}")
def delete_type(key: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    if db.scalar(select(LinkType.key).where(or_(LinkType.start == key, LinkType.end == key))):
        raise HTTPException(409, "Existem relações com este tipo")
    if db.scalar(select(func.count()).select_from(Entity).where(Entity.type_key == key)):
        raise HTTPException(409, "Existem entidades deste tipo")
    et = db.get(EntityType, key)
    if et:
        db.delete(et)
        db.commit()
    return {"ok": True}


@router.get("/ontology/relation-kinds")
def get_relation_kinds(db: Session = Depends(get_db), _: User = Depends(current_user)) -> dict[str, str]:
    kinds = relation_kinds()
    kinds.update(dict(db.execute(select(LinkType.key, LinkType.label)).all()))
    for (k,) in db.execute(select(Relation.kind).distinct()).all():
        kinds.setdefault(k, k)
    return kinds


# --------------------------------------------------------------------------- entidades
class EntityIn(BaseModel):
    id: str | None = None
    type: str
    name: str
    description: str = ""
    properties: dict[str, Any] = {}
    tags: list[str] = []
    lat: float | None = None
    lon: float | None = None


class EntityPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    properties: dict[str, Any] | None = None
    tags: list[str] | None = None
    lat: float | None = None
    lon: float | None = None


class RelationIn(BaseModel):
    source_id: str
    target_id: str
    kind: str = Field(min_length=1, max_length=64)
    properties: dict[str, Any] = {}


@router.get("/entities")
def list_entities(
    type: str | None = None, q: str | None = None, limit: int = Query(50, le=500), offset: int = 0,
    db: Session = Depends(get_db), user: User = Depends(current_user),
) -> dict[str, Any]:
    stmt = select(Entity).where(security.visible_filter(db, security.clearance(db, user)))
    if type:
        stmt = stmt.where(Entity.type_key == type)
    if q:
        for t in normalize(q).split():
            stmt = stmt.where(or_(Entity.search_text.like(f"%{t}%"), Entity.id.ilike(f"%{t}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Entity.name).limit(limit).offset(offset))
    present = security.presenter(db, user)
    out = [present(e, {"id": e.id, "type": e.type_key, "name": e.name, "description": e.description,
                       "properties": security.redact_properties(db, user, e.type_key, e.properties),
                       "lat": e.lat, "lon": e.lon, "source": e.source, "tags": e.tags}) for e in items]
    present.flush()
    return {"total": total, "items": out}


@router.get("/entities/{entity_id}")
def get_entity(entity_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    security.guard_entity(db, user, e)
    clr = security.clearance(db, user)
    d = ontology.entity_detail(db, entity_id, security.allowed_keys(db, clr))
    d["properties"] = security.redact_properties(db, user, e.type_key, d["properties"])
    return d


@router.post("/entities", status_code=201)
def create_entity(body: EntityIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    et = db.get(EntityType, body.type)
    if et is None:
        raise HTTPException(400, f"Tipo desconhecido: {body.type}")
    try:
        props = ontology.validate_properties(et.properties_schema, body.properties)
    except ontology.ValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    slug = normalize(body.name).replace(" ", "_")[:80]
    eid = body.id or f"{body.type}:{slug}"
    if db.get(Entity, eid):
        raise HTTPException(409, f"Já existe a entidade {eid}")
    upsert_entity(db, eid, body.type, body.name, description=body.description, properties=props, tags=body.tags,
                  lat=body.lat, lon=body.lon, source=f"manual:{user.username}")
    db.commit()
    return {"id": eid}


@router.patch("/entities/{entity_id}")
def patch_entity(entity_id: str, body: EntityPatch, db: Session = Depends(get_db),
                 user: User = Depends(require("analyst"))):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    security.guard_entity(db, user, e, "editar")
    db.info["actor"], db.info["acao"] = user.username, "editar"
    props = None
    if body.properties is not None:
        try:
            props = ontology.validate_properties(db.get(EntityType, e.type_key).properties_schema,
                                                 {**e.properties, **body.properties})
        except ontology.ValidationError as exc:
            raise HTTPException(422, str(exc)) from exc
    upsert_entity(db, e.id, e.type_key, body.name or e.name, description=body.description, properties=props,
                  tags=body.tags, lat=body.lat, lon=body.lon, source=e.source)
    db.commit()
    return {"ok": True}


@router.delete("/entities/{entity_id}")
def delete_entity(entity_id: str, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    e = db.get(Entity, entity_id)
    if e is None:
        raise HTTPException(404, "Entidade não encontrada")
    security.guard_entity(db, user, e, "excluir")
    if db.scalar(select(Twin.id).where(Twin.context["entity"].as_string() == entity_id)):
        raise HTTPException(409, "Entidade em uso por outro registro.")
    for r in db.scalars(
        select(Relation).where(or_(Relation.source_id == entity_id, Relation.target_id == entity_id))
    ):
        db.delete(r)
    db.flush()
    db.delete(e)
    db.commit()
    return {"ok": True}


@router.post("/entities/{entity_id}/actions/{action}")
def entity_action(entity_id: str, action: str, params: dict[str, Any] | None = None,
                  db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    if (e := db.get(Entity, entity_id)) is not None:
        security.guard_entity(db, user, e, f"acao:{action}")
    try:
        return ontology.run_action(db, entity_id, action, params or {})
    except KeyError as exc:
        raise HTTPException(404, "Entidade não encontrada") from exc
    except ontology.ValidationError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/relations", status_code=201)
def create_relation(
    body: RelationIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))
):
    for eid in (body.source_id, body.target_id):
        if db.get(Entity, eid) is None:
            raise HTTPException(404, f"Entidade não encontrada: {eid}")
        security.guard_entity(db, user, db.get(Entity, eid), "vincular")
    spec = db.get(LinkType, body.kind)
    if spec and (
        db.get(Entity, body.source_id).type_key != spec.start
        or db.get(Entity, body.target_id).type_key != spec.end
    ):
        raise HTTPException(422, "Origem ou destino incompatível com a relação.")
    r = upsert_relation(
        db,
        body.source_id,
        body.target_id,
        body.kind,
        properties=body.properties,
        source=f"manual:{user.username}",
    )
    db.commit()
    return {"id": r.id}


@router.delete("/relations/{relation_id}")
def delete_relation(relation_id: int, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    r = db.get(Relation, relation_id)
    if r:
        db.delete(r)
        db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- grafo
@router.get("/graph/overview")
def graph_overview(types: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allowed = security.allowed_keys(db, security.clearance(db, user))
    return graph_svc.overview(db, [t for t in types.split(",") if t] if types else None, allowed=allowed)


@router.get("/graph/neighborhood/{entity_id}")
def graph_neighborhood(entity_id: str, depth: int = 1, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    allowed = security.allowed_keys(db, security.clearance(db, user))
    return graph_svc.neighborhood(db, entity_id, depth, allowed=allowed)


@router.get("/graph/metrics")
def graph_metrics(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return graph_svc.network_metrics(db)


@router.get("/graph/path")
def graph_path(a: str, b: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    return graph_svc.shortest_path(db, a, b)


class CypherIn(BaseModel):
    query: str


@router.post("/graph/age/sync")
def age_sync(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    try:
        return graph_svc.age_sync(db)
    except RuntimeError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.post("/graph/cypher")
def cypher(body: CypherIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    try:
        return {"rows": graph_svc.age_cypher(db, body.query)}
    except RuntimeError as exc:
        raise HTTPException(501, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, str(exc).splitlines()[0]) from exc


# --------------------------------------------------------------------------- geo
def _feature(lon, lat, props) -> dict[str, Any]:
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props}


@router.get("/geo/entities")
def geo_entities(types: str = "uf,usina,porto,aeroporto", db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    tl = [t for t in types.split(",") if t]
    visible = security.visible_filter(db, security.clearance(db, user))
    colors = {t.key: t.color for t in db.scalars(select(EntityType))}
    feats = [
        _feature(e.lon, e.lat, {"id": e.id, "name": e.name, "type": e.type_key, "color": colors.get(e.type_key),
                                "potencia_mw": (e.properties or {}).get("potencia_mw"),
                                "populacao": (e.properties or {}).get("populacao")})
        for e in db.scalars(select(Entity).where(Entity.type_key.in_(tl), Entity.lat.is_not(None), visible))
        if "DADOS_PESSOAIS" not in (e.markings or [])
    ]
    return {"type": "FeatureCollection", "features": feats}


@router.get("/geo/events")
def geo_events(kind: str = "fire", days: int = Query(7, ge=1, le=3650), limit: int = Query(20000, ge=1, le=50000),
               db: Session = Depends(get_db), _: User = Depends(current_user)):
    since = datetime.now(UTC) - timedelta(days=days)
    stmt = (select(Event).where(Event.kind == kind, Event.occurred_at >= since, Event.lat.is_not(None))
            .order_by(Event.occurred_at.desc()).limit(limit))
    feats = [_feature(e.lon, e.lat, {"id": e.id, "title": e.title, "kind": e.kind, "magnitude": e.magnitude,
                                     "time": iso(e.occurred_at), "url": e.url, "source": e.source,
                                     "bioma": (e.properties or {}).get("bioma")})
             for e in db.scalars(stmt)]
    return {"type": "FeatureCollection", "features": feats}


@router.get("/events")
def list_events(kind: str | None = None, days: int = 30, limit: int = Query(50, le=1000),
                db: Session = Depends(get_db), _: User = Depends(current_user)):
    stmt = select(Event).where(Event.occurred_at >= datetime.now(UTC) - timedelta(days=days))
    if kind:
        stmt = stmt.where(Event.kind == kind)
    return [{"id": e.id, "kind": e.kind, "title": e.title, "occurred_at": iso(e.occurred_at), "url": e.url,
             "lat": e.lat, "lon": e.lon, "magnitude": e.magnitude, "source": e.source, "properties": e.properties}
            for e in db.scalars(stmt.order_by(Event.occurred_at.desc()).limit(limit))]


@router.get("/geo/logistics")
def geo_logistics(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Corredores como LineStrings ligando os nós (UF/porto) na ordem cadastrada."""
    coords = {e.id: (e.lon, e.lat) for e in db.scalars(select(Entity).where(Entity.lat.is_not(None)))}
    by_corr: dict[str, list] = {}
    for r in db.scalars(select(Relation).where(Relation.kind == "conecta")):
        by_corr.setdefault(r.source_id, []).append(((r.properties or {}).get("ordem", 0), r.target_id))
    names = dict(db.execute(select(Entity.id, Entity.name).where(Entity.id.in_(list(by_corr)))).all())
    modais = {e.id: (e.properties or {}).get("modal") for e in
              db.scalars(select(Entity).where(Entity.id.in_(list(by_corr))))}
    feats = []
    for corr, nodes in by_corr.items():
        line = [coords[n] for _, n in sorted(nodes) if n in coords]
        if len(line) >= 2:
            feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": line},
                          "properties": {"id": corr, "name": names.get(corr, corr), "modal": modais.get(corr)}})
    return {"type": "FeatureCollection", "features": feats}


# --------------------------------------------------------------------------- busca
@router.get("/search")
def search(q: str = Query(min_length=1), semantic: bool = False, db: Session = Depends(get_db),
           user: User = Depends(require("viewer")), project_id: int | None = None):
    if project_id is not None:
        incidents.access(db, project_id, user)
    present = security.presenter(db, user)
    result = search_svc.universal(db, q, semantic=semantic, present=present,
                                  allowed=security.allowed_keys(db, security.clearance(db, user)))
    present.flush()
    result["cases"] = incidents.search(db, user, q, project_id)
    return result


@router.post("/search/index")
def search_index(full: bool = False, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    try:
        return search_svc.index_embeddings(db, only_missing=not full)
    except llm.LLMUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
