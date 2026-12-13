"""Identificadores canônicos e resolução de entidades.

Cada objeto pode ter identificadores oficiais (CNPJ, CPF mascarado, código IBGE, ICAO24...). Um mesmo
identificador só pertence a um objeto. Quando duas fontes criam objetos para a mesma coisa, a fila de
candidatos propõe o vínculo com pontuação e motivos. Aceitar cria uma relação `mesmo_que` sem apagar
nada; desfazer remove a relação e devolve os dois objetos ao estado anterior.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Entity, Relation
from ..platform_models import Identifier, ResolutionCandidate

SCHEMES = {
    "cnpj": "CNPJ",
    "cnpj_basico": "Raiz do CNPJ (8 dígitos)",
    "cpf_mascarado": "CPF mascarado e nome (o CPF mascarado sozinho não é único)",
    "ibge": "Código IBGE do município",
    "uasg": "Código da unidade compradora",
    "pncp": "Número de controle PNCP",
    "catmat": "Código CATMAT",
    "ceg": "Código CEG (ANEEL)",
    "cnes": "Código CNES",
    "icao24": "Endereço ICAO de 24 bits",
    "mmsi": "MMSI",
    "imo": "Número IMO",
    "norad": "Número NORAD",
    "sq_candidato": "Sequencial de candidatura (TSE)",
}

SUFFIXES = {"LTDA", "ME", "EPP", "EIRELI", "SA", "S/A", "S A", "SS", "MEI", "CIA", "LIMITADA", "EI"}


def digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def valid_cnpj(value: str) -> bool:
    d = digits(value)
    if len(d) != 14 or d == d[0] * 14:
        return False

    def dv(base: str) -> str:
        weights = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(base):]
        r = sum(int(a) * b for a, b in zip(base, weights, strict=True)) % 11
        return "0" if r < 2 else str(11 - r)

    return d[12] == dv(d[:12]) and d[13] == dv(d[:13])


def valid_cpf(value: str) -> bool:
    d = digits(value)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11
        if r % 10 != int(d[n]):
            return False
    return True


def mask_cpf(value: str) -> str | None:
    """Converte CPF completo ou já mascarado para a forma usada pela Receita: ***456789**."""
    raw = str(value or "").strip()
    d = digits(raw)
    if len(d) == 11:
        return f"***{d[3:9]}**"
    if len(d) == 6 and "*" in raw:
        return f"***{d}**"
    return None


def normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    plain = "".join(c for c in nfkd if not unicodedata.combining(c)).upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", plain)).strip()


def normalize_name(name: str) -> str:
    tokens = [t for t in normalize_text(name.replace("S/A", " SA ").replace("S.A.", " SA ")).split()
              if t not in SUFFIXES]
    return " ".join(tokens)


def normalize(scheme: str, value: Any) -> str:
    if scheme not in SCHEMES:
        raise ValueError(f"Esquema desconhecido: {scheme}")
    raw = str(value or "").strip()
    if scheme == "cnpj":
        d = digits(raw)
        if not valid_cnpj(d):
            raise ValueError("CNPJ inválido")
        return d
    if scheme == "cnpj_basico":
        d = digits(raw)[:8]
        if len(d) != 8:
            raise ValueError("Raiz de CNPJ deve ter 8 dígitos")
        return d
    if scheme == "cpf_mascarado":
        doc, _, name = raw.partition("|")
        masked = mask_cpf(doc)
        if not masked:
            raise ValueError("CPF mascarado inválido")
        return f"{masked}|{normalize_name(name)}" if name.strip() else masked
    if scheme == "ibge":
        d = digits(raw)
        if len(d) != 7:
            raise ValueError("Código IBGE deve ter 7 dígitos")
        return d
    if scheme == "icao24":
        v = raw.lower()
        if not re.fullmatch(r"[0-9a-f]{6}", v):
            raise ValueError("ICAO24 deve ter 6 dígitos hexadecimais")
        return v
    if scheme == "mmsi":
        d = digits(raw)
        if len(d) != 9:
            raise ValueError("MMSI deve ter 9 dígitos")
        return d
    if scheme in {"imo", "norad", "uasg", "catmat", "cnes", "sq_candidato"}:
        d = digits(raw)
        if not d:
            raise ValueError(f"{SCHEMES[scheme]} deve ser numérico")
        return d
    if not raw:
        raise ValueError("Identificador vazio")
    return raw[:80]


def lookup(db: Session, scheme: str, value: Any) -> str | None:
    try:
        v = normalize(scheme, value)
    except ValueError:
        return None
    return db.scalar(select(Identifier.entity_id).where(Identifier.scheme == scheme, Identifier.value == v))


def attach(db: Session, entity_id: str, scheme: str, value: Any, source: str = "") -> Identifier | None:
    """Associa um identificador. Se outro objeto já o tiver, propõe a resolução em vez de duplicar."""
    v = normalize(scheme, value)
    owner = db.scalar(select(Identifier).where(Identifier.scheme == scheme, Identifier.value == v))
    if owner is not None:
        if owner.entity_id != entity_id:
            propose(db, owner.entity_id, entity_id, 1.0, "identificador",
                    {"motivo": f"Mesmo {SCHEMES[scheme]}", "esquema": scheme, "valor": v})
        return owner
    ident = Identifier(scheme=scheme, value=v, entity_id=entity_id, source=source)
    db.add(ident)
    db.flush()
    return ident


def identifiers(db: Session, entity_ids: list[str]) -> list[dict[str, Any]]:
    return [{"scheme": i.scheme, "label": SCHEMES.get(i.scheme, i.scheme), "value": i.value,
             "entity_id": i.entity_id, "source": i.source}
            for i in db.scalars(select(Identifier).where(Identifier.entity_id.in_(entity_ids))
                                .order_by(Identifier.scheme))]


# --------------------------------------------------------------------------- similaridade
def jaro_winkler(a: str, b: str) -> float:
    if a == b:
        return 1.0 if a else 0.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    flags_a, flags_b = [False] * len(a), [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        lo, hi = max(0, i - window), min(i + window + 1, len(b))
        for j in range(lo, hi):
            if not flags_b[j] and b[j] == ch:
                flags_a[i] = flags_b[j] = True
                matches += 1
                break
    if not matches:
        return 0.0
    k = transpositions = 0
    for i, ch in enumerate(a):
        if flags_a[i]:
            while not flags_b[k]:
                k += 1
            if ch != b[k]:
                transpositions += 1
            k += 1
    m = matches
    jaro = (m / len(a) + m / len(b) + (m - transpositions / 2) / m) / 3
    prefix = 0
    for x, y in zip(a[:4], b[:4], strict=False):
        if x != y:
            break
        prefix += 1
    return jaro + prefix * 0.1 * (1 - jaro)


def token_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))).ratio()


def name_score(a: str, b: str) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    return round(max(jaro_winkler(na, nb), token_similarity(na, nb)), 4)


def compare(a: Entity, b: Entity) -> tuple[float, dict[str, Any]]:
    """Pontuação explicável: nome e sinais fortes (identificador parcial, território)."""
    pa, pb = a.properties or {}, b.properties or {}
    features: dict[str, Any] = {"nome": name_score(a.name, b.name)}
    score = features["nome"]
    cpf_a, cpf_b = pa.get("cpf_mascarado"), pb.get("cpf_mascarado")
    if cpf_a and cpf_b:
        features["cpf_mascarado"] = cpf_a == cpf_b
        score = score * 0.6 + (0.4 if cpf_a == cpf_b else -0.4)
    cnpj_a, cnpj_b = digits(pa.get("cnpj")), digits(pb.get("cnpj"))
    if cnpj_a and cnpj_b:
        features["cnpj"] = cnpj_a == cnpj_b
        score = 1.0 if cnpj_a == cnpj_b else score * 0.3
    for key in ("municipio_ibge", "uf"):
        if pa.get(key) and pb.get(key):
            features[key] = pa[key] == pb[key]
            score += 0.03 if pa[key] == pb[key] else -0.05
            break
    return round(max(0.0, min(1.0, score)), 4), features


def propose(db: Session, a: str, b: str, score: float, method: str, features: dict[str, Any]) -> ResolutionCandidate | None:
    if a == b:
        return None
    left, right = sorted((a, b))
    existing = db.scalar(select(ResolutionCandidate).where(ResolutionCandidate.left_id == left,
                                                           ResolutionCandidate.right_id == right))
    if existing is not None:
        return existing
    cand = ResolutionCandidate(left_id=left, right_id=right, score=score, method=method, features=features,
                               history=[{"em": _now(), "por": "Mirante", "acao": "proposto", "nota": method}])
    db.add(cand)
    db.flush()
    return cand


def _block_key(e: Entity) -> str:
    props = e.properties or {}
    if props.get("cpf_mascarado"):
        return f"cpf:{props['cpf_mascarado']}"
    name = normalize_name(e.name)
    return f"{e.type_key}:{name[:3]}:{props.get('uf') or ''}"


def scan(db: Session, type_key: str, threshold: float = 0.9, limit: int = 20000) -> dict[str, Any]:
    """Blocagem por prefixo do nome, UF ou CPF mascarado e comparação par a par dentro do bloco."""
    ents = list(db.scalars(select(Entity).where(Entity.type_key == type_key).limit(limit)))
    resolved = {(r.source_id, r.target_id) for r in db.scalars(select(Relation).where(Relation.kind == "mesmo_que"))}
    blocks: dict[str, list[Entity]] = defaultdict(list)
    for e in ents:
        blocks[_block_key(e)].append(e)
    compared = created = 0
    for group in blocks.values():
        if len(group) > 200:  # bloco grande demais indica chave pouco informativa
            continue
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if (a.id, b.id) in resolved or (b.id, a.id) in resolved:
                    continue
                compared += 1
                score, feats = compare(a, b)
                if score >= threshold:
                    before = db.scalar(select(ResolutionCandidate.id).where(
                        ResolutionCandidate.left_id == min(a.id, b.id), ResolutionCandidate.right_id == max(a.id, b.id)))
                    propose(db, a.id, b.id, score, "similaridade", feats)
                    created += before is None
    db.commit()
    return {"tipo": type_key, "objetos": len(ents), "blocos": len(blocks), "comparacoes": compared,
            "novos_candidatos": created, "limiar": threshold}


# --------------------------------------------------------------------------- decisões
def _now() -> str:
    return datetime.now(UTC).isoformat()


def candidate_dict(db: Session, c: ResolutionCandidate) -> dict[str, Any]:
    ents = {e.id: e for e in db.scalars(select(Entity).where(Entity.id.in_([c.left_id, c.right_id])))}

    def side(eid: str) -> dict[str, Any]:
        e = ents.get(eid)
        return {"id": eid, "name": e.name if e else eid, "type": e.type_key if e else None,
                "properties": (e.properties if e else {}) or {}, "source": e.source if e else None,
                "markings": (e.markings if e else []) or []}

    return {"id": c.id, "score": c.score, "method": c.method, "features": c.features, "status": c.status,
            "left": side(c.left_id), "right": side(c.right_id), "decided_by": c.decided_by,
            "decided_at": c.decided_at.isoformat() if c.decided_at else None, "note": c.note,
            "history": c.history, "version": c.version}


def decide(db: Session, cand: ResolutionCandidate, username: str, accept: bool, note: str, version: int,
           canonical: str | None = None) -> None:
    if cand.version != version or cand.status not in {"pending", "undone"}:
        raise HTTPException(409, "O candidato mudou. Atualize a página.")
    if not note.strip():
        raise HTTPException(422, "Registre o motivo da decisão.")
    if accept:
        target = canonical or cand.left_id
        if target not in {cand.left_id, cand.right_id}:
            raise HTTPException(422, "O objeto canônico deve ser um dos dois lados.")
        member = cand.right_id if target == cand.left_id else cand.left_id
        root = canonical_of(db, target)
        if root == canonical_of(db, member):
            raise HTTPException(409, "Os objetos já estão resolvidos no mesmo grupo.")
        db.add(Relation(source_id=member, target_id=root, kind="mesmo_que", source=f"resolucao:{cand.id}",
                        properties={"candidato": cand.id, "por": username, "pontuacao": cand.score}))
        cand.status = "accepted"
    else:
        cand.status = "rejected"
    cand.decided_by, cand.decided_at, cand.note = username, datetime.now(UTC), note.strip()
    cand.history = [*cand.history, {"em": _now(), "por": username, "acao": cand.status, "nota": note.strip()}]
    db.commit()


def undo(db: Session, cand: ResolutionCandidate, username: str, note: str, version: int) -> None:
    if cand.version != version or cand.status != "accepted":
        raise HTTPException(409, "Só é possível desfazer uma resolução aceita e atual.")
    if not note.strip():
        raise HTTPException(422, "Registre o motivo para desfazer.")
    for r in db.scalars(select(Relation).where(Relation.kind == "mesmo_que", Relation.source == f"resolucao:{cand.id}")):
        db.delete(r)
    cand.status = "undone"
    cand.history = [*cand.history, {"em": _now(), "por": username, "acao": "desfeito", "nota": note.strip()}]
    db.commit()


def cluster(db: Session, entity_id: str) -> list[str]:
    seen, frontier = {entity_id}, {entity_id}
    while frontier:
        rels = db.scalars(select(Relation).where(Relation.kind == "mesmo_que", or_(
            Relation.source_id.in_(frontier), Relation.target_id.in_(frontier))))
        nxt = set()
        for r in rels:
            for nid in (r.source_id, r.target_id):
                if nid not in seen:
                    seen.add(nid)
                    nxt.add(nid)
        frontier = nxt
    return sorted(seen)


def canonical_of(db: Session, entity_id: str) -> str:
    current, visited = entity_id, set()
    while current not in visited:
        visited.add(current)
        nxt = db.scalar(select(Relation.target_id).where(Relation.kind == "mesmo_que", Relation.source_id == current))
        if nxt is None:
            return current
        current = nxt
    return current


def resolved_properties(db: Session, entity_id: str) -> dict[str, Any]:
    """Propriedades do grupo: o canônico prevalece e os demais preenchem lacunas, com a origem de cada valor."""
    members = cluster(db, entity_id)
    root = canonical_of(db, entity_id)
    ents = {e.id: e for e in db.scalars(select(Entity).where(Entity.id.in_(members)))}
    order = [root, *[m for m in members if m != root]]
    merged: dict[str, dict[str, Any]] = {}
    for eid in order:
        e = ents.get(eid)
        if e is None:
            continue
        for k, v in (e.properties or {}).items():
            if v not in (None, "") and k not in merged:
                merged[k] = {"value": v, "from": eid}
    return {"canonical": root, "members": members, "properties": merged}
