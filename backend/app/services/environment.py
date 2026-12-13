"""Cruzamento ambiental: alertas DETER e focos de calor contra terras indígenas, unidades de conservação e áreas
monitoradas. O resultado vira anotação no evento e alerta na caixa do quadro operacional."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Event
from ..platform_models import AreaOfInterest
from . import cop, geo

LAYER_LABELS = {"terras_indigenas": "terra indígena", "unidades_conservacao": "unidade de conservação"}


def _targets(db: Session) -> list[AreaOfInterest]:
    out = []
    for a in db.scalars(select(AreaOfInterest).where(AreaOfInterest.active.is_(True))):
        rules = a.rules or {}
        if a.kind == "referencia" and rules.get("camada") in LAYER_LABELS:
            out.append(a)
        elif a.kind in {"aoi", "geocerca"} and rules.get("ambiental"):
            out.append(a)
    return out


def cross_events(db: Session, since: datetime | None = None, kinds: tuple[str, ...] = ("deter", "fire")) -> dict[str, int]:
    since = since or cop.now() - timedelta(days=2)
    targets = _targets(db)
    stats = {"eventos": 0, "sobreposicoes": 0, "alertas": 0}
    if not targets:
        return stats
    boxes = {a.id: a.bbox for a in targets}
    for ev in db.scalars(select(Event).where(Event.kind.in_(kinds), Event.occurred_at >= since,
                                             Event.lat.is_not(None))):
        stats["eventos"] += 1
        hits = []
        shape = (ev.properties or {}).get("geometry")
        for a in targets:
            b = boxes[a.id]
            if not (b[0] - 0.05 <= ev.lon <= b[2] + 0.05 and b[1] - 0.05 <= ev.lat <= b[3] + 0.05):
                continue
            inside = geo.contains(a.geometry, ev.lat, ev.lon, b)
            if not inside and shape:
                try:
                    inside = geo.polygons_intersect(shape, a.geometry)
                except ValueError:
                    inside = False
            if inside:
                hits.append(a)
        if not hits:
            continue
        stats["sobreposicoes"] += len(hits)
        ev.properties = {**(ev.properties or {}), "areas": [{"id": a.id, "name": a.name, "kind": a.kind,
                                                             "camada": (a.rules or {}).get("camada")} for a in hits]}
        for a in hits:
            layer = (a.rules or {}).get("camada")
            where = f"{LAYER_LABELS.get(layer, 'área monitorada')} {a.name}"
            if ev.kind == "deter":
                area = (ev.properties or {}).get("area_km2")
                title = f"DETER {ev.properties.get('classe', '').lower().replace('_', ' ')} em {where}"
                body = (f"Alerta do INPE de {ev.occurred_at:%d/%m/%Y}" + (f", {area:.2f} km²" if area else "")
                        + ". Alertas DETER indicam mudança na cobertura; a confirmação vem do PRODES ou de vistoria.")
                sev = "alta" if layer in LAYER_LABELS else "media"
            else:
                title = f"Foco de calor em {where}"
                body = "Foco detectado por satélite. Pode ser queimada, incêndio ou falso positivo; confirme no local."
                sev = "media"
            if cop.raise_alert(db, "ambiental", sev, title, body, f"amb:{ev.id}:{a.id}", aoi_id=a.id, lat=ev.lat,
                               lon=ev.lon, at=ev.occurred_at, markings=a.markings):
                stats["alertas"] += 1
    db.flush()
    return stats


def reference_layer(db: Session, layer: str, features: list[dict[str, Any]], *, source: str,
                    tolerance_km: float = 0.3) -> dict[str, int]:
    """Grava polígonos de terras indígenas ou unidades de conservação como áreas de referência e entidades."""
    from ..services.store import upsert_entity

    if layer not in LAYER_LABELS:
        raise ValueError("Camada deve ser terras_indigenas ou unidades_conservacao")
    existing = {(a.rules or {}).get("entity_id"): a for a in db.scalars(
        select(AreaOfInterest).where(AreaOfInterest.kind == "referencia"))}
    count = skipped = 0
    for f in features:
        props = f.get("properties") or {}
        geom = f.get("geometry")
        if not geom:
            skipped += 1
            continue
        try:
            geom = geo.simplify_geometry(geom, tolerance_km)
            geo.validate_polygon(geom, max_vertices=60000)
        except (ValueError, KeyError, TypeError):
            skipped += 1
            continue
        if layer == "terras_indigenas":
            code = props.get("terrai_cod") or props.get("id")
            eid, type_key = f"terra_indigena:{code}", "terra_indigena"
            name = props.get("terrai_nom") or f"TI {code}"
            eprops = {"etnia": props.get("etnia_nome"), "fase": props.get("fase_ti"), "codigo_funai": code,
                      "modalidade": props.get("modalidade")}
        else:
            code = props.get("id") or props.get("cd_cnuc") or props.get("nome")
            eid, type_key = f"unidade_conservacao:{code}", "unidade_conservacao"
            name = props.get("nome") or f"UC {code}"
            eprops = {"categoria": props.get("categoria"), "grupo": props.get("grupo"), "esfera": props.get("esfera"),
                      "ano_criacao": props.get("ano_cria")}
        lat, lon = geo.centroid(geom)
        area = geo.area_km2(geom)
        upsert_entity(db, eid, type_key, str(name), properties={**{k: v for k, v in eprops.items() if v},
                                                                "area_km2": round(area, 2)},
                      lat=lat, lon=lon, source=source)
        a = existing.get(eid)
        if a is None:
            a = AreaOfInterest(kind="referencia", created_by="coleta", markings=[])
            db.add(a)
        a.name, a.geometry, a.bbox = str(name), geom, geo.bbox(geom)
        a.rules = {"camada": layer, "entity_id": eid, "fonte": source}
        count += 1
        if count % 100 == 0:
            db.flush()
    db.flush()
    return {"poligonos": count, "ignorados": skipped}
