"""Materializa objetos e vínculos da ontologia a partir de datasets do lake.

Um vínculo de dados declara a chave primária, o título, o mapeamento de propriedades e identificadores.
A materialização é idempotente e incremental quando o dataset só recebeu acréscimos.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from ..models import Entity, EntityType
from ..platform_models import Dataset, LinkBinding, ObjectBinding
from . import identity, lake, ontology
from .store import upsert_entity, upsert_relation

BATCH = 1000


def _rows(db: Session, dataset: str, columns: list[str], after: int | None):
    con = lake.connect(db, [dataset], incremental={dataset: after} if after else None)
    try:
        cols = ", ".join(lake._q(c) for c in dict.fromkeys(columns))
        cur = con.execute(f"SELECT {cols} FROM {lake._q(dataset)}")
        names = [d[0] for d in cur.description]
        while batch := cur.fetchmany(BATCH):
            for r in batch:
                yield dict(zip(names, r, strict=True))
    finally:
        con.close()


def _start(db: Session, dataset: str, last: int | None, full: bool) -> int | None:
    if full or not last:
        return None
    return last if lake.only_appends_since(db, dataset, last) else None


def _date(v: Any) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    text = str(v).strip()
    for fmt in (text[:10], f"{text[:4]}-{text[4:6]}-{text[6:8]}" if text.isdigit() and len(text) == 8 else ""):
        try:
            return date.fromisoformat(fmt)
        except ValueError:
            continue
    return None


def validate_object_binding(db: Session, b: ObjectBinding) -> None:
    ds = db.get(Dataset, b.dataset)
    if ds is None:
        raise lake.LakeError("Dataset inexistente")
    if db.get(EntityType, b.type_key) is None:
        raise lake.LakeError("Tipo de objeto inexistente")
    cols = {c["name"] for c in ds.schema or []}
    needed = {b.pk_column, b.title_column, *b.property_map.values(), *b.identifier_map.values(),
              *(c for c in (b.lat_column, b.lon_column) if c)}
    if missing := needed - cols:
        raise lake.LakeError(f"Colunas ausentes no dataset: {', '.join(sorted(missing))}")
    for scheme in b.identifier_map:
        if scheme not in identity.SCHEMES:
            raise lake.LakeError(f"Esquema de identificador desconhecido: {scheme}")


def materialize_objects(db: Session, b: ObjectBinding, *, full: bool = False, limit: int | None = None) -> dict:
    validate_object_binding(db, b)
    ds = db.get(Dataset, b.dataset)
    et = db.get(EntityType, b.type_key)
    after = _start(db, b.dataset, b.last_tx, full)
    columns = [b.pk_column, b.title_column, *b.property_map.values(), *b.identifier_map.values(),
               *(c for c in (b.lat_column, b.lon_column) if c)]
    markings = sorted({*(b.markings or []), *(ds.markings or [])})
    stats = {"lidos": 0, "objetos": 0, "invalidos": 0, "identificadores_invalidos": 0, "incremental": bool(after)}
    for row in _rows(db, b.dataset, columns, after):
        stats["lidos"] += 1
        pk = row.get(b.pk_column)
        if pk in (None, ""):
            stats["invalidos"] += 1
            continue
        props = {k: row.get(c) for k, c in b.property_map.items() if row.get(c) not in (None, "")}
        try:
            props = ontology.validate_properties(et.properties_schema or {}, props, partial=True)
        except ontology.ValidationError:
            stats["invalidos"] += 1
            continue
        lat = row.get(b.lat_column) if b.lat_column else None
        lon = row.get(b.lon_column) if b.lon_column else None
        try:
            lat = float(lat) if lat not in (None, "") else None
            lon = float(lon) if lon not in (None, "") else None
        except (TypeError, ValueError):
            lat = lon = None
        eid = f"{b.id_prefix}:{pk}"
        upsert_entity(db, eid, b.type_key, str(row.get(b.title_column) or pk), properties=props, lat=lat, lon=lon,
                      source=f"dataset:{b.dataset}", markings=markings)
        db.flush()
        for scheme, col in b.identifier_map.items():
            if row.get(col) in (None, ""):
                continue
            try:
                identity.attach(db, eid, scheme, row[col], f"dataset:{b.dataset}")
            except ValueError:
                stats["identificadores_invalidos"] += 1
        stats["objetos"] += 1
        if stats["objetos"] % BATCH == 0:
            db.commit()
        if limit and stats["objetos"] >= limit:
            break
    b.last_tx = lake.last_tx(db, b.dataset)
    db.commit()
    return stats


def materialize_links(db: Session, lb: LinkBinding, *, full: bool = False) -> dict:
    ds = db.get(Dataset, lb.dataset)
    if ds is None:
        raise lake.LakeError("Dataset inexistente")
    after = _start(db, lb.dataset, lb.last_tx, full)
    columns = [lb.source_column, lb.target_column, *lb.property_map.values(),
               *(c for c in (lb.valid_from_column, lb.valid_to_column) if c)]
    stats = {"lidos": 0, "vinculos": 0, "sem_objeto": 0, "incremental": bool(after)}
    for row in _rows(db, lb.dataset, columns, after):
        stats["lidos"] += 1
        src, tgt = f"{lb.source_prefix}:{row.get(lb.source_column)}", f"{lb.target_prefix}:{row.get(lb.target_column)}"
        if db.get(Entity, src) is None or db.get(Entity, tgt) is None:
            stats["sem_objeto"] += 1
            continue
        upsert_relation(db, src, tgt, lb.kind,
                        properties={k: row.get(c) for k, c in lb.property_map.items() if row.get(c) is not None},
                        source=f"dataset:{lb.dataset}",
                        valid_from=_date(row.get(lb.valid_from_column)) if lb.valid_from_column else None,
                        valid_to=_date(row.get(lb.valid_to_column)) if lb.valid_to_column else None)
        stats["vinculos"] += 1
        if stats["vinculos"] % BATCH == 0:
            db.commit()
    lb.last_tx = lake.last_tx(db, lb.dataset)
    db.commit()
    return stats


def binding_dict(b: ObjectBinding) -> dict[str, Any]:
    return {"id": b.id, "type_key": b.type_key, "dataset": b.dataset, "id_prefix": b.id_prefix,
            "pk_column": b.pk_column, "title_column": b.title_column, "property_map": b.property_map,
            "identifier_map": b.identifier_map, "lat_column": b.lat_column, "lon_column": b.lon_column,
            "markings": b.markings, "last_tx": b.last_tx, "created_by": b.created_by}


def link_dict(b: LinkBinding) -> dict[str, Any]:
    return {"id": b.id, "kind": b.kind, "dataset": b.dataset, "source_prefix": b.source_prefix,
            "source_column": b.source_column, "target_prefix": b.target_prefix, "target_column": b.target_column,
            "valid_from_column": b.valid_from_column, "valid_to_column": b.valid_to_column,
            "property_map": b.property_map, "last_tx": b.last_tx, "created_by": b.created_by}
