"""Grafo de conhecimento: vizinhança, métricas de rede (NetworkX) e integração opcional com Apache AGE."""

import json
import re
from typing import Any

import networkx as nx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import capabilities
from ..models import Entity, EntityType, Relation

LOGISTIC_KINDS = {"conecta", "localizado_em", "faz_fronteira"}


def _node(e: Entity, colors: dict[str, str]) -> dict[str, Any]:
    return {"data": {"id": e.id, "label": e.name, "type": e.type_key, "color": colors.get(e.type_key, "#64748b"),
                     "lat": e.lat, "lon": e.lon}}


def _edge(r: Relation) -> dict[str, Any]:
    return {"data": {"id": f"r{r.id}", "source": r.source_id, "target": r.target_id, "kind": r.kind}}


def _colors(db: Session) -> dict[str, str]:
    return {t.key: t.color for t in db.scalars(select(EntityType))}


def neighborhood(db: Session, entity_id: str, depth: int = 1, limit: int = 300,
                 allowed: list[str] | None = None) -> dict[str, Any]:
    seen = {entity_id}
    frontier = {entity_id}
    rels: dict[int, Relation] = {}
    for _ in range(max(1, min(depth, 3))):
        if not frontier or len(seen) >= limit:
            break
        q = select(Relation).where(or_(Relation.source_id.in_(frontier), Relation.target_id.in_(frontier)))
        nxt = set()
        for r in db.scalars(q.limit(limit * 3)):
            rels[r.id] = r
            for nid in (r.source_id, r.target_id):
                if nid not in seen and len(seen) < limit:
                    seen.add(nid)
                    nxt.add(nid)
        frontier = nxt
    ents = list(db.scalars(select(Entity).where(Entity.id.in_(seen), Entity.marking_key.in_(allowed or [""]))))
    ids = {e.id for e in ents}
    colors = _colors(db)
    return {
        "nodes": [_node(e, colors) for e in ents],
        "edges": [_edge(r) for r in rels.values() if r.source_id in ids and r.target_id in ids],
    }


def overview(db: Session, types: list[str] | None = None, limit: int = 600,
             allowed: list[str] | None = None) -> dict[str, Any]:
    q = select(Entity).where(Entity.marking_key.in_(allowed or [""]))
    q = q.where(Entity.type_key.in_(types)) if types else q.where(Entity.type_key != "municipio")
    ents = list(db.scalars(q.limit(limit)))
    ids = {e.id for e in ents}
    rels = db.scalars(select(Relation).where(Relation.source_id.in_(ids), Relation.target_id.in_(ids)))
    colors = _colors(db)
    return {"nodes": [_node(e, colors) for e in ents], "edges": [_edge(r) for r in rels]}


def build_nx(db: Session, kinds: set[str] | None = None, exclude_types: set[str] | None = None) -> nx.Graph:
    exclude_types = exclude_types if exclude_types is not None else {"municipio"}
    g = nx.Graph()
    types = dict(db.execute(select(Entity.id, Entity.type_key).where(Entity.marking_key == "")).all())
    names = dict(db.execute(select(Entity.id, Entity.name).where(Entity.marking_key == "")).all())
    q = select(Relation)
    if kinds:
        q = q.where(Relation.kind.in_(kinds))
    for r in db.scalars(q):
        if types.get(r.source_id) in exclude_types or types.get(r.target_id) in exclude_types:
            continue
        if r.source_id not in types or r.target_id not in types:
            continue
        for nid in (r.source_id, r.target_id):
            g.add_node(nid, type=types.get(nid), name=names.get(nid, nid))
        if r.kind == "conecta":
            continue  # corredores são tratados como cadeia abaixo
        g.add_edge(r.source_id, r.target_id, kind=r.kind)
    # Corredores: liga nós consecutivos do corredor (rota) passando pelo nó do corredor
    if not kinds or "conecta" in kinds:
        by_corr: dict[str, list[tuple[int, str]]] = {}
        for r in db.scalars(select(Relation).where(Relation.kind == "conecta")):
            by_corr.setdefault(r.source_id, []).append(((r.properties or {}).get("ordem", 0), r.target_id))
        for corr, nodes in by_corr.items():
            for _, nid in nodes:
                g.add_node(nid, type=types.get(nid), name=names.get(nid, nid))
                g.add_edge(corr, nid, kind="conecta")
    return g


def network_metrics(db: Session, top: int = 15) -> dict[str, Any]:
    g = build_nx(db, LOGISTIC_KINDS)
    if g.number_of_nodes() == 0:
        return {"nodes": 0, "edges": 0, "betweenness": [], "degree": []}
    bc = nx.betweenness_centrality(g)
    deg = dict(g.degree())

    def fmt(d):
        return [{"id": k, "name": g.nodes[k].get("name"), "type": g.nodes[k].get("type"), "value": round(v, 4)}
                for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:top]]

    return {
        "nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
        "components": nx.number_connected_components(g),
        "density": round(nx.density(g), 4),
        "betweenness": fmt(bc), "degree": fmt(deg),
    }


def shortest_path(db: Session, a: str, b: str) -> dict[str, Any]:
    g = build_nx(db, LOGISTIC_KINDS)
    try:
        path = nx.shortest_path(g, a, b)
    except (nx.NetworkXNoPath, nx.NodeNotFound) as exc:
        return {"path": [], "error": str(exc)}
    return {"path": [{"id": n, "name": g.nodes[n].get("name"), "type": g.nodes[n].get("type")} for n in path]}


# --------------------------------------------------------------------------- Apache AGE
_WRITE_RE = re.compile(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD)\b", re.IGNORECASE)
_LABEL_RE = re.compile(r"[^A-Za-z0-9_]")


def _age_cursor(db: Session):
    """Cursor do driver (sem parsing de parâmetros do SQLAlchemy, pois Cypher usa ':' em rótulos)."""
    raw = db.connection().connection.dbapi_connection
    cur = raw.cursor()
    cur.execute("LOAD 'age'")
    cur.execute('SET search_path = ag_catalog, "$user", public')
    return cur


def _cy(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def age_sync(db: Session) -> dict[str, Any]:
    """Espelha entidades e relações (exceto municípios) no grafo 'mirante' do Apache AGE, recriando-o."""
    if not capabilities.age:
        raise RuntimeError("Apache AGE não está disponível neste banco")
    ents = list(db.scalars(select(Entity).where(Entity.type_key != "municipio", Entity.marking_key == "")))
    ids = {e.id for e in ents}
    rels = [r for r in db.scalars(select(Relation)) if r.source_id in ids and r.target_id in ids]
    cur = _age_cursor(db)
    cur.execute("SELECT * FROM cypher('mirante', $$ MATCH (n) DETACH DELETE n $$) AS (r agtype)")
    for e in ents:
        label = _LABEL_RE.sub("_", e.type_key.capitalize())
        cur.execute(f"SELECT * FROM cypher('mirante', $$ CREATE (:{label} {{id: {_cy(e.id)}, name: {_cy(e.name)}, "
                    f"tipo: {_cy(e.type_key)}}}) $$) AS (r agtype)")
    n_edges = 0
    for r in rels:
        kind = _LABEL_RE.sub("_", r.kind.upper())
        cur.execute(f"SELECT * FROM cypher('mirante', $$ MATCH (a {{id: {_cy(r.source_id)}}}), "
                    f"(b {{id: {_cy(r.target_id)}}}) CREATE (a)-[:{kind}]->(b) RETURN 1 $$) AS (r agtype)")
        n_edges += len(cur.fetchall())
    db.commit()
    return {"nodes": len(ents), "edges": n_edges}


def age_cypher(db: Session, query: str, limit: int = 500) -> list[Any]:
    """Executa Cypher somente leitura. A consulta deve retornar UMA expressão (use um mapa para várias)."""
    if not capabilities.age:
        raise RuntimeError("Apache AGE não está disponível neste banco")
    if _WRITE_RE.search(query) or "$$" in query:
        raise ValueError("Somente consultas de leitura são permitidas")
    cur = _age_cursor(db)
    cur.execute(f"SELECT * FROM cypher('mirante', $$ {query} $$) AS (result agtype) LIMIT {int(limit)}")
    out = []
    for (val,) in cur.fetchall():
        s = str(val)
        s = re.sub(r"::(vertex|edge|path)", "", s)
        try:
            out.append(json.loads(s))
        except ValueError:
            out.append(s)
    db.rollback()
    return out
