"""Search Around, caminho entre objetos, dossiê e sinais de atenção.

Search Around segue a semântica descrita para o Vertex: a partir de objetos selecionados lista cada tipo
de vínculo com sua contagem e só busca dados novos quando a pessoa pede. A visibilidade é aplicada a
cada objeto retornado. Sinais de atenção são avisos estatísticos para orientar a revisão, nunca uma
constatação de irregularidade.
"""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..auth import User
from ..models import Entity, EntityType, Event, Relation, SourceRecord
from ..platform_models import Track
from . import identity, security
from .provenance import iso


def _active(r: Relation, at: date | None) -> bool:
    if at is None:
        return True
    if r.valid_from and r.valid_from > at:
        return False
    return not (r.valid_to and r.valid_to < at)


def _summary(e: Entity) -> dict[str, Any]:
    return {"id": e.id, "name": e.name, "type": e.type_key, "lat": e.lat, "lon": e.lon,
            "properties": e.properties or {}, "markings": e.markings or []}


def search_around(db: Session, user: User, ids: list[str], *, kinds: list[str] | None = None,
                  types: list[str] | None = None, at: date | None = None, limit: int = 300,
                  expand: bool = True) -> dict[str, Any]:
    clr = security.clearance(db, user)
    seeds = security.visible_ids(db, clr, ids)
    if not seeds:
        return {"groups": [], "nodes": [], "edges": []}
    q = select(Relation).where(or_(Relation.source_id.in_(seeds), Relation.target_id.in_(seeds)))
    if kinds:
        q = q.where(Relation.kind.in_(kinds))
    rels = [r for r in db.scalars(q.limit(limit * 10)) if _active(r, at)]
    others = {r.target_id if r.source_id in seeds else r.source_id for r in rels}
    visible = security.visible_ids(db, clr, others)
    type_of = dict(db.execute(select(Entity.id, Entity.type_key).where(Entity.id.in_(visible))).all())
    groups: Counter = Counter()
    keep: list[Relation] = []
    for r in rels:
        out = r.source_id in seeds
        other = r.target_id if out else r.source_id
        if other not in visible or (types and type_of.get(other) not in types):
            continue
        groups[(r.kind, "saida" if out else "entrada", type_of.get(other))] += 1
        keep.append(r)
    labels = {t.key: t.label for t in db.scalars(select(EntityType))}
    result: dict[str, Any] = {
        "groups": [{"kind": k, "direction": d, "type": t, "type_label": labels.get(t, t), "count": n}
                   for (k, d, t), n in groups.most_common()],
        "nodes": [], "edges": [],
    }
    if expand:
        keep = keep[:limit]
        node_ids = set(seeds) | {r.source_id for r in keep} | {r.target_id for r in keep}
        present = security.presenter(db, user)
        ents = db.scalars(select(Entity).where(Entity.id.in_(node_ids)))
        result["nodes"] = [present(e, _summary(e)) for e in ents]
        present.flush()
        result["edges"] = [{"id": r.id, "source": r.source_id, "target": r.target_id, "kind": r.kind,
                            "valid_from": r.valid_from.isoformat() if r.valid_from else None,
                            "valid_to": r.valid_to.isoformat() if r.valid_to else None,
                            "properties": r.properties or {}} for r in keep]
    return result


def path(db: Session, user: User, a: str, b: str, max_depth: int = 6) -> list[dict[str, Any]]:
    """Busca em largura sobre todas as relações visíveis. Para no primeiro caminho, como no Vertex."""
    clr = security.clearance(db, user)
    if security.visible_ids(db, clr, [a, b]) != {a, b}:
        return []
    prev: dict[str, tuple[str, Relation] | None] = {a: None}
    frontier = deque([(a, 0)])
    found = a == b
    while frontier and not found:
        layer = []
        depth = frontier[0][1]
        while frontier and frontier[0][1] == depth:
            layer.append(frontier.popleft()[0])
        if depth >= max_depth:
            break
        rels = list(db.scalars(select(Relation).where(or_(Relation.source_id.in_(layer),
                                                          Relation.target_id.in_(layer)))))
        candidates = {r.source_id for r in rels} | {r.target_id for r in rels}
        allowed = security.visible_ids(db, clr, candidates)
        for r in rels:
            for here, there in ((r.source_id, r.target_id), (r.target_id, r.source_id)):
                if here in layer and there not in prev and there in allowed:
                    prev[there] = (here, r)
                    frontier.append((there, depth + 1))
                    if there == b:
                        found = True
    if b not in prev:
        return []
    steps, node = [], b
    while prev[node] is not None:
        parent, rel = prev[node]
        steps.append((node, rel))
        node = parent
    steps.reverse()
    names = dict(db.execute(select(Entity.id, Entity.name).where(Entity.id.in_([a, *[s for s, _ in steps]]))).all())
    out = [{"id": a, "name": names.get(a, a), "via": None}]
    out += [{"id": n, "name": names.get(n, n), "via": r.kind} for n, r in steps]
    return out


# --------------------------------------------------------------------------- dossiê
def _date(v: Any) -> date | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def red_flags(db: Session, entity: Entity, contracts: list[Entity], sanctions: list[tuple[Relation, Entity]],
              partners: list[Entity]) -> list[dict[str, Any]]:
    flags = []
    props = entity.properties or {}
    opened = _date(props.get("data_abertura"))
    for c in contracts:
        cp = c.properties or {}
        signed = _date(cp.get("data_assinatura"))
        for rel, s in sanctions:
            start = rel.valid_from or _date((s.properties or {}).get("inicio"))
            end = rel.valid_to or _date((s.properties or {}).get("fim"))
            if signed and start and signed >= start and (end is None or signed <= end):
                flags.append({"tipo": "contrato_durante_sancao", "gravidade": "alta", "contrato": c.id,
                              "sancao": s.id, "texto": f"Contrato assinado em {signed:%d/%m/%Y} durante sanção "
                              f"({(s.properties or {}).get('categoria', 'registro')}). Confirme a abrangência da "
                              "sanção e o órgão contratante."})
        if opened and signed and timedelta(0) <= signed - opened < timedelta(days=180):
            flags.append({"tipo": "empresa_recente", "gravidade": "media", "contrato": c.id,
                          "texto": f"Empresa aberta {(signed - opened).days} dias antes da assinatura."})
        capital, value = props.get("capital_social"), cp.get("valor_global")
        if isinstance(capital, int | float) and isinstance(value, int | float) and capital > 0 and value / capital > 20:
            flags.append({"tipo": "capital_baixo", "gravidade": "media", "contrato": c.id,
                          "texto": f"Valor do contrato {value / capital:.0f} vezes o capital social declarado."})
    situacao = str(props.get("situacao") or "").upper()
    if contracts and situacao and situacao not in {"ATIVA", "02"}:
        flags.append({"tipo": "situacao_cadastral", "gravidade": "media",
                      "texto": f"Situação cadastral {situacao} com contratos registrados."})
    # Sócios em comum com outros fornecedores do mesmo órgão.
    if partners and contracts:
        buyers = {r.source_id for r in db.scalars(select(Relation).where(
            Relation.kind == "contratou", Relation.target_id.in_([c.id for c in contracts])))}
        partner_ids = [p.id for p in partners]
        other_companies = {r.target_id for r in db.scalars(select(Relation).where(
            Relation.kind == "socio_de", Relation.source_id.in_(partner_ids), Relation.target_id != entity.id))}
        if other_companies and buyers:
            other_contracts = {r.source_id for r in db.scalars(select(Relation).where(
                Relation.kind == "fornecido_por", Relation.target_id.in_(other_companies)))}
            shared = {r.source_id for r in db.scalars(select(Relation).where(
                Relation.kind == "contratou", Relation.target_id.in_(other_contracts), Relation.source_id.in_(buyers)))}
            if shared:
                flags.append({"tipo": "socios_em_comum", "gravidade": "media", "orgaos": sorted(shared),
                              "texto": "Sócio também participa de outra empresa contratada pelo mesmo órgão. "
                              "Verifique se houve disputa entre elas."})
    return flags


def dossier(db: Session, user: User, entity_id: str) -> dict[str, Any]:
    e = db.get(Entity, entity_id)
    if e is None:
        raise KeyError(entity_id)
    security.guard_entity(db, user, e, "dossie")
    clr = security.clearance(db, user)
    resolved = identity.resolved_properties(db, entity_id)
    members = resolved["members"]
    rels = list(db.scalars(select(Relation).where(or_(Relation.source_id.in_(members),
                                                      Relation.target_id.in_(members)))))
    other_ids = {r.target_id if r.source_id in members else r.source_id for r in rels}
    visible = security.visible_ids(db, clr, other_ids)
    present = security.presenter(db, user)
    others = {o.id: o for o in db.scalars(select(Entity).where(Entity.id.in_(visible)))}
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rels:
        out = r.source_id in members
        oid = r.target_id if out else r.source_id
        if oid not in others or r.kind == "mesmo_que":
            continue
        grouped[r.kind].append({"relation_id": r.id, "direction": "saida" if out else "entrada",
                                "valid_from": r.valid_from.isoformat() if r.valid_from else None,
                                "valid_to": r.valid_to.isoformat() if r.valid_to else None,
                                "properties": r.properties or {}, "source": r.source,
                                "other": present(others[oid], _summary(others[oid]))})
    present.flush()

    def linked(kind: str, direction: str, type_key: str | None = None) -> list[Entity]:
        out = []
        for r in rels:
            if r.kind != kind:
                continue
            if direction == "saida" and r.source_id in members and r.target_id in others:
                out.append(others[r.target_id])
            if direction == "entrada" and r.target_id in members and r.source_id in others:
                out.append(others[r.source_id])
        return [o for o in out if type_key is None or o.type_key == type_key]

    contracts = linked("fornecido_por", "entrada") if e.type_key in {"empresa", "pessoa"} else \
        linked("contratou", "saida")
    sanction_rels = [(r, others[r.target_id]) for r in rels if r.kind == "sancionado_em" and r.target_id in others]
    partners = linked("socio_de", "entrada")
    total = sum((c.properties or {}).get("valor_global") or 0 for c in contracts)
    by_counterpart: Counter = Counter()
    for c in contracts:
        for r in db.scalars(select(Relation).where(Relation.target_id == c.id, Relation.kind == "contratou")):
            by_counterpart[r.source_id] += (c.properties or {}).get("valor_global") or 0
    names = dict(db.execute(select(Entity.id, Entity.name).where(Entity.id.in_(list(by_counterpart)))).all())
    events = db.scalars(select(Event).where(Event.entity_id.in_(members)).order_by(Event.occurred_at.desc()).limit(50))
    origins = db.scalars(select(SourceRecord).where(SourceRecord.kind == "entity", SourceRecord.record_key.in_(members))
                         .order_by(SourceRecord.id.desc()).limit(20))
    tracks = db.scalars(select(Track).where(Track.entity_id.in_(members)))
    et = db.get(EntityType, e.type_key)
    timeline = sorted(
        [{"date": i["valid_from"], "kind": k, "label": i["other"]["name"]} for k, items in grouped.items()
         for i in items if i["valid_from"]]
        + [{"date": (c.properties or {}).get("data_assinatura"), "kind": "contrato", "label": c.name}
           for c in contracts if (c.properties or {}).get("data_assinatura")],
        key=lambda x: x["date"] or "")
    return {
        "entity": {**_summary(e), "description": e.description, "source": e.source,
                   "type_label": et.label if et else e.type_key, "updated_at": iso(e.updated_at),
                   "properties": security.redact_properties(db, user, e.type_key, e.properties or {})},
        "resolved": {"canonical": resolved["canonical"], "members": members,
                     "properties": {k: v for k, v in resolved["properties"].items()
                                    if k in security.redact_properties(db, user, e.type_key,
                                                                       {k: v["value"]})}},
        "identifiers": identity.identifiers(db, members),
        "relations": {k: v for k, v in sorted(grouped.items())},
        "contracts": {"count": len(contracts), "total": total,
                      "by_counterpart": [{"id": k, "name": names.get(k, k), "total": v}
                                         for k, v in by_counterpart.most_common(10)]},
        "sanctions": [{"id": s.id, "name": s.name, **(s.properties or {}),
                       "valid_from": r.valid_from.isoformat() if r.valid_from else None,
                       "valid_to": r.valid_to.isoformat() if r.valid_to else None} for r, s in sanction_rels],
        "flags": red_flags(db, e, contracts, sanction_rels, partners),
        "events": [{"id": ev.id, "kind": ev.kind, "title": ev.title, "at": iso(ev.occurred_at), "url": ev.url}
                   for ev in events],
        "tracks": [{"id": t.id, "label": t.label, "kind": t.kind, "last_t": iso(t.last_t)} for t in tracks],
        "timeline": timeline,
        "provenance": [{"run_id": o.run_id, "source": o.source, "url": o.url, "collected_at": iso(o.collected_at),
                        "fact_date": o.fact_date} for o in origins],
        "generated_at": datetime.now().astimezone().isoformat(),
    }
