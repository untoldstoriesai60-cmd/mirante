"""Explorador de objetos: filtros por propriedade, texto e vínculo, gráficos que agregam e pivô entre tipos.

Inspirado no Object Explorer do Foundry. Tudo respeita as marcações de quem consulta:
- objetos que a pessoa não pode ver não entram;
- propriedades com marcação que a pessoa não tem não podem ser filtradas nem agregadas;
- objetos com dado pessoal sem finalidade aberta entram só na contagem, sem conteúdo, e somem quando há filtro.
Com finalidade aberta, o acesso a cada objeto com dado pessoal fica no registro de acessos.
"""

from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, aliased

from ..analysis_models import Exploration
from ..auth import User
from ..models import Entity, EntityType, Relation
from ..platform_models import PersonalDataAccess
from . import security
from .store import normalize

MAX_OBJECTS = 50_000
MAX_LINK_SCAN = 20_000
MAX_DEPTH = 4
EMPTY = "(vazio)"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
BUILTIN = {"name": ("Nome", "string"), "source": ("Fonte", "string"), "tags": ("Etiquetas", "array"),
           "description": ("Descrição", "string")}
NUMERIC = {"integer", "number", "float", "decimal"}


# --------------------------------------------------------------------------- contexto de quem consulta
class Ctx:
    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.cat = security.catalog(db)
        self.clr = security.clearance(db, user)
        self.active = security.active_checkpoints(db, user.username)
        self.allowed = security.allowed_keys(db, self.clr)
        self.logged: set[str] = set()
        self.types: dict[str, EntityType] = {}

    def type(self, key: str) -> EntityType:
        if key not in self.types:
            et = self.db.get(EntityType, key)
            if et is None:
                raise HTTPException(404, f"Tipo {key} não existe.")
            self.types[key] = et
        return self.types[key]

    def protected(self, e: Entity) -> bool:
        """Objeto com controle que exige finalidade, sem finalidade aberta."""
        return any(m not in self.active for m in security.checkpoint_markings(e.markings or [], self.cat))

    def needs_log(self, e: Entity) -> bool:
        return bool(security.checkpoint_markings(e.markings or [], self.cat))

    def property_access(self, type_key: str) -> dict[str, str]:
        """Para cada propriedade do esquema: `livre`, `oculta` (sem habilitação) ou `protegida` (sem finalidade)."""
        schema = self.type(type_key).properties_schema or {}
        out = {}
        for k, spec in schema.items():
            mark = (spec or {}).get("marking")
            if not mark:
                out[k] = "livre"
            elif not self.clr.can_see([mark], self.cat):
                out[k] = "oculta"
            elif self.cat[mark].requires_checkpoint and mark not in self.active:
                out[k] = "protegida"
            else:
                out[k] = "livre"
        return out

    def check_field(self, type_key: str, field: str) -> None:
        if field in BUILTIN or field in {"lat", "lon", "geo"}:
            return
        if not field.startswith("properties."):
            raise HTTPException(422, f"Campo desconhecido: {field}")
        access = self.property_access(type_key).get(field.split(".", 1)[1], "livre")
        if access != "livre":
            raise HTTPException(403, f"A propriedade {field.split('.', 1)[1]} tem marcação que você não pode usar aqui.")

    def flush_log(self) -> None:
        if self.logged:
            for eid in sorted(self.logged):
                e = self.db.get(Entity, eid)
                for m in security.checkpoint_markings(e.markings or [], self.cat):
                    self.db.add(PersonalDataAccess(username=self.user.username, entity_id=eid,
                                                   checkpoint_id=self.active[m].id, action="explorar"))
            self.db.commit()
            self.logged.clear()


# --------------------------------------------------------------------------- valores
def value(e: Entity, field: str) -> Any:
    if field.startswith("properties."):
        return (e.properties or {}).get(field.split(".", 1)[1])
    if field in ("lat", "lon", "name", "source", "description", "tags"):
        return getattr(e, field)
    return None


def key(v: Any) -> str:
    if v is None or v == "" or v == []:
        return EMPTY
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def field_kind(ctx: Ctx, type_key: str, field: str, sample: list[Any]) -> str:
    if field in BUILTIN:
        return BUILTIN[field][1]
    if field in ("lat", "lon"):
        return "number"
    schema = ctx.type(type_key).properties_schema or {}
    declared = ((schema.get(field.split(".", 1)[1]) or {}).get("type") or "").lower()
    if declared in NUMERIC:
        return "number"
    if declared in {"date", "datetime"}:
        return "date"
    if declared in {"boolean", "array"}:
        return declared
    vals = [v for v in sample if v not in (None, "")][:200]
    if declared in {"", "string"} and vals:
        if all(isinstance(v, list) for v in vals):
            return "array"
        if all(isinstance(v, bool) for v in vals):
            return "boolean"
        if not declared and all(_num(v) is not None and not isinstance(v, str) for v in vals):
            return "number"
        if all(isinstance(v, str) and DATE_RE.match(v) for v in vals):
            return "date"
    return "string"


# --------------------------------------------------------------------------- consulta
def _candidates(ctx: Ctx, type_key: str) -> tuple[list[Entity], bool]:
    ctx.type(type_key)
    rows = list(ctx.db.scalars(select(Entity).where(Entity.type_key == type_key, Entity.marking_key.in_(ctx.allowed))
                               .order_by(Entity.id).limit(MAX_OBJECTS + 1)))
    return rows[:MAX_OBJECTS], len(rows) > MAX_OBJECTS


def _linked(ctx: Ctx, ids: set[str], kind: str | None, direction: str) -> dict[str, set[str]]:
    """Para cada id, os ids visíveis ligados a ele pela relação (na direção pedida)."""
    out: dict[str, set[str]] = defaultdict(set)
    ids_list = list(ids)
    for start in range(0, len(ids_list), 500):
        chunk = ids_list[start:start + 500]
        conds = []
        if direction in ("saida", "qualquer"):
            conds.append(Relation.source_id.in_(chunk))
        if direction in ("entrada", "qualquer"):
            conds.append(Relation.target_id.in_(chunk))
        q = select(Relation.source_id, Relation.target_id).where(or_(*conds))
        if kind:
            q = q.where(Relation.kind == kind)
        for s, t in ctx.db.execute(q):
            if direction in ("saida", "qualquer") and s in ids:
                out[s].add(t)
            if direction in ("entrada", "qualquer") and t in ids:
                out[t].add(s)
    others = {o for v in out.values() for o in v}
    visible = security.visible_ids(ctx.db, ctx.clr, others)
    return {k: {o for o in v if o in visible} for k, v in out.items()}


def _match(ctx: Ctx, type_key: str, ents: list[Entity], f: dict[str, Any], depth: int) -> list[Entity]:
    op = f.get("op")
    if op in ("e", "ou"):
        parts = f.get("filtros") or []
        if not parts:
            return ents
        if op == "e":
            for p in parts:
                ents = _match(ctx, type_key, ents, p, depth)
            return ents
        keep: set[str] = set()
        for p in parts:
            keep |= {e.id for e in _match(ctx, type_key, ents, p, depth)}
        return [e for e in ents if e.id in keep]
    if op == "nao":
        drop = {e.id for e in _match(ctx, type_key, ents, f.get("filtro") or {}, depth)}
        return [e for e in ents if e.id not in drop]
    if op == "texto":
        text = normalize(str(f.get("valor") or ""))
        if not text:
            return ents
        terms = [text] if f.get("exato") else text.split()
        hit = [e for e in ents if all(t in (e.search_text or normalize(e.name)) for t in terms)]
        return [e for e in ents if e not in hit] if f.get("negar") else hit
    if op == "ids":
        wanted = set(map(str, f.get("ids") or []))
        return [e for e in ents if e.id in wanted]
    if op == "lista":
        item = get_saved(ctx.db, ctx.user, int(f.get("id") or 0))
        wanted = set(item.object_ids or [])
        return [e for e in ents if e.id in wanted]
    if op == "vinculo":
        if depth >= MAX_DEPTH:
            raise HTTPException(422, "Vínculos encadeados demais.")
        direction = f.get("direcao") or "qualquer"
        if direction not in ("saida", "entrada", "qualquer"):
            raise HTTPException(422, "Direção deve ser saida, entrada ou qualquer.")
        if len(ents) > MAX_LINK_SCAN:
            raise HTTPException(422, f"Filtre antes: filtros por vínculo valem para até {MAX_LINK_SCAN} objetos.")
        links = _linked(ctx, {e.id for e in ents}, f.get("tipo_relacao") or None, direction)
        target = f.get("alvo")
        if target is None:
            ok = {k for k, v in links.items() if v}
        elif "ids" in target:
            wanted = set(map(str, target.get("ids") or []))
            ok = {k for k, v in links.items() if v & wanted}
        else:
            sub_type = str(target.get("tipo") or "")
            others = {o for v in links.values() for o in v}
            pool = [e for e in ctx.db.scalars(select(Entity).where(Entity.id.in_(list(others))))
                    if e.type_key == sub_type] if others else []
            matched = {e.id for e in _apply(ctx, sub_type, pool, target.get("filtros") or [], depth + 1)}
            ok = {k for k, v in links.items() if v & matched}
        return [e for e in ents if (e.id in ok) != bool(f.get("negar"))]
    field = str(f.get("campo") or "")
    ctx.check_field(type_key, field)
    if field == "geo" or op == "caixa":
        b = f
        return [e for e in ents if e.lat is not None and e.lon is not None
                and float(b["min_lat"]) <= e.lat <= float(b["max_lat"])
                and float(b["min_lon"]) <= e.lon <= float(b["max_lon"])]
    if op in ("em", "nao_em"):
        wanted = {str(v) for v in f.get("valores") or []}

        def hit(e: Entity) -> bool:
            v = value(e, field)
            vals = v if isinstance(v, list) and v else [v]
            return any(key(x) in wanted for x in vals)

        return [e for e in ents if hit(e) == (op == "em")]
    if op == "entre":
        lo, hi, incl = f.get("min"), f.get("max"), bool(f.get("max_inclusivo", True))

        def inside(v: Any) -> bool:
            if v in (None, ""):
                return False
            n = _num(v) if not isinstance(v, str) or not DATE_RE.match(v) else None
            cmp: Any = n if n is not None else str(v)
            low = (_num(lo) if n is not None else lo) if lo not in (None, "") else None
            high = (_num(hi) if n is not None else hi) if hi not in (None, "") else None
            if low is not None and cmp < low:
                return False
            if high is not None and (cmp > high if incl else cmp >= high):
                return False
            return True

        return [e for e in ents if inside(value(e, field))]
    if op == "contem":
        text = normalize(str(f.get("valor") or ""))
        return [e for e in ents if text in normalize(key(value(e, field)))]
    if op in ("vazio", "nao_vazio"):
        return [e for e in ents if (key(value(e, field)) == EMPTY) == (op == "vazio")]
    raise HTTPException(422, f"Filtro desconhecido: {op}")


def _apply(ctx: Ctx, type_key: str, ents: list[Entity], filters: list[dict], depth: int = 0) -> list[Entity]:
    if not filters:
        return ents
    # Objetos com dado pessoal sem finalidade não são avaliados por filtros: isso revelaria o conteúdo.
    ents = [e for e in ents if not ctx.protected(e)]
    for f in filters:
        ents = _match(ctx, type_key, ents, f, depth)
    for e in ents:
        if ctx.needs_log(e):
            ctx.logged.add(e.id)
    return ents


# --------------------------------------------------------------------------- gráficos
def _nice(span: float, n: int = 12) -> float:
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def chart(ctx: Ctx, type_key: str, ents: list[Entity], spec: dict[str, Any]) -> dict[str, Any]:
    field = str(spec.get("campo") or "")
    ctx.check_field(type_key, field)
    usable = [e for e in ents if not ctx.protected(e)]
    out: dict[str, Any] = {"campo": field, "protegidos": len(ents) - len(usable)}
    if field == "geo":
        pts = [(e.lat, e.lon) for e in usable if e.lat is not None and e.lon is not None]
        out.update(tipo="mapa", total=len(pts))
        if not pts:
            out["grupos"] = []
            return out
        lats, lons = [p[0] for p in pts], [p[1] for p in pts]
        cell = max(max(lats) - min(lats), max(lons) - min(lons), 0.01) / 16
        groups: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
        for la, lo in pts:
            groups[(math.floor(la / cell), math.floor(lo / cell))].append((la, lo))
        out["celula"] = cell
        out["limites"] = {"min_lat": min(lats), "max_lat": max(lats), "min_lon": min(lons), "max_lon": max(lons)}
        out["grupos"] = sorted(({"lat": sum(p[0] for p in g) / len(g), "lon": sum(p[1] for p in g) / len(g),
                                 "n": len(g), "min_lat": gy * cell, "max_lat": (gy + 1) * cell,
                                 "min_lon": gx * cell, "max_lon": (gx + 1) * cell}
                                for (gy, gx), g in groups.items()), key=lambda x: -x["n"])
        return out
    vals = [value(e, field) for e in usable]
    kind = spec.get("forma") or field_kind(ctx, type_key, field, vals)
    agg = spec.get("agregacao") or {}
    if kind == "number":
        nums = [n for n in (_num(v) for v in vals) if n is not None]
        out.update(tipo="histograma", total=len(vals), sem_valor=len(vals) - len(nums))
        if not nums:
            out["faixas"] = []
            return out
        lo, hi = min(nums), max(nums)
        out["estatisticas"] = {"min": lo, "max": hi, "soma": sum(nums), "media": sum(nums) / len(nums),
                               "n": len(nums)}
        if lo == hi:
            out["faixas"] = [{"inicio": lo, "fim": hi, "n": len(nums), "ultima": True}]
            return out
        # Cauda longa (poucos valores muito altos): as faixas cobrem até o percentil 98 e o resto vai para
        # uma última faixa aberta, para a distribuição não virar uma barra só.
        ordered = sorted(nums)
        p98 = ordered[int(0.98 * (len(ordered) - 1))]
        cap = p98 if len(nums) >= 20 and p98 > lo and (hi - p98) > 3 * (p98 - lo) else hi
        step = _nice(cap - lo)
        start = math.floor(lo / step) * step
        count = max(1, math.ceil((cap - start) / step + 1e-9))
        if cap == hi and start + count * step <= hi:
            count += 1
        end = start + count * step
        bins = [0] * count
        tail = 0
        for n in nums:
            if cap != hi and n >= end:
                tail += 1
            else:
                bins[min(count - 1, int((n - start) // step))] += 1
        out["faixas"] = [{"inicio": round(start + i * step, 10), "fim": round(start + (i + 1) * step, 10), "n": c,
                          "ultima": i == count - 1 and not tail} for i, c in enumerate(bins)]
        if tail:
            out["faixas"].append({"inicio": round(end, 10), "fim": hi, "n": tail, "ultima": True, "aberta": True})
        return out
    if kind == "date":
        dates = [str(v)[:10] for v in vals if isinstance(v, str) and DATE_RE.match(v)]
        out.update(tipo="datas", total=len(vals), sem_valor=len(vals) - len(dates))
        if not dates:
            out["faixas"] = []
            return out
        span = (datetime.fromisoformat(max(dates)) - datetime.fromisoformat(min(dates))).days
        monthly = span > 92
        counts = Counter(d[:7] if monthly else d for d in dates)
        faixas = []
        for label in sorted(counts):
            if monthly:
                y, m = int(label[:4]), int(label[5:7])
                end = f"{y + (m == 12):04d}-{(m % 12) + 1:02d}-01"
                faixas.append({"rotulo": label, "inicio": f"{label}-01", "fim": end, "n": counts[label]})
            else:
                faixas.append({"rotulo": label, "inicio": label, "fim": label + "T23:59:59", "n": counts[label]})
        out.update(unidade="mês" if monthly else "dia", faixas=faixas)
        return out
    # Lista de valores (texto, sim/não, listas).
    counts: Counter[str] = Counter()
    sums: dict[str, list[float]] = defaultdict(list)
    agg_field = agg.get("campo")
    if agg_field:
        ctx.check_field(type_key, agg_field)
    for e, v in zip(usable, vals, strict=True):
        items = v if isinstance(v, list) and v else [v]
        for x in items:
            k = key(x)
            counts[k] += 1
            if agg_field:
                n = _num(value(e, agg_field))
                if n is not None:
                    sums[k].append(n)
    top = counts.most_common(int(spec.get("limite") or 12))
    rows = []
    for k, n in top:
        row: dict[str, Any] = {"valor": k, "n": n}
        if agg_field:
            xs = sums.get(k) or []
            op = agg.get("op") or "soma"
            row["agregado"] = (sum(xs) if op == "soma" else sum(xs) / len(xs) if op == "media" and xs
                               else max(xs) if op == "max" and xs else min(xs) if op == "min" and xs else None)
        rows.append(row)
    out.update(tipo="lista", total=len(vals), distintos=len(counts), valores=rows,
               outros=sum(counts.values()) - sum(n for _, n in top))
    if agg_field:
        out["agregacao"] = {"op": agg.get("op") or "soma", "campo": agg_field}
    return out


def default_charts(ctx: Ctx, type_key: str, ents: list[Entity]) -> list[dict[str, Any]]:
    access = ctx.property_access(type_key)
    schema = ctx.type(type_key).properties_schema or {}
    fields = [k for k in schema if access.get(k) == "livre"]
    if not fields:
        seen: Counter[str] = Counter()
        for e in ents[:500]:
            seen.update((e.properties or {}).keys())
        fields = [k for k, _ in seen.most_common(8)]
    sample = [e for e in ents[:500] if not ctx.protected(e)]

    def informative(k: str) -> bool:
        """Texto com um valor diferente por objeto (número de processo, CPF mascarado) não vira gráfico padrão."""
        if ((schema.get(k) or {}).get("type") or "string") not in ("string", ""):
            return True
        vals = [key((e.properties or {}).get(k)) for e in sample]
        vals = [v for v in vals if v != EMPTY]
        return len(vals) < 20 or len(set(vals)) <= 0.5 * len(vals)

    out = [{"campo": f"properties.{k}"} for k in [k for k in fields if informative(k)][:6]]
    if any(e.lat is not None for e in ents[:500]):
        out.append({"campo": "geo"})
    out.append({"campo": "source"})
    return out


# --------------------------------------------------------------------------- resposta completa
def link_summary(ctx: Ctx, ents: list[Entity]) -> list[dict[str, Any]]:
    if not ents or len(ents) > MAX_LINK_SCAN:
        return []
    ids = {e.id for e in ents}
    other = aliased(Entity)
    groups: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    sources: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    ids_list = list(ids)
    for start in range(0, len(ids_list), 500):
        chunk = ids_list[start:start + 500]
        for direction, mine, theirs in (("saida", Relation.source_id, Relation.target_id),
                                        ("entrada", Relation.target_id, Relation.source_id)):
            q = (select(Relation.kind, mine, theirs, other.type_key).join(other, other.id == theirs)
                 .where(mine.in_(chunk), other.marking_key.in_(ctx.allowed)))
            for kind, m, t, tk in ctx.db.execute(q):
                groups[(kind, direction, tk)].add(t)
                sources[(kind, direction, tk)].add(m)
    labels = {t.key: t.label for t in ctx.db.scalars(select(EntityType))}
    return sorted(({"tipo_relacao": k, "direcao": d, "tipo": tk, "tipo_rotulo": labels.get(tk, tk),
                    "objetos": len(v), "de": len(sources[(k, d, tk)])}
                   for (k, d, tk), v in groups.items()), key=lambda x: -x["objetos"])


def query(db: Session, user: User, body: dict[str, Any]) -> dict[str, Any]:
    ctx = Ctx(db, user)
    type_key = str(body.get("tipo") or "")
    filters = body.get("filtros") or []
    ents, truncated = _candidates(ctx, type_key)
    total_type = len(ents)
    protected_all = sum(1 for e in ents if ctx.protected(e))
    matched = _apply(ctx, type_key, ents, filters)
    charts_spec = body.get("graficos")
    if charts_spec is None:
        charts_spec = default_charts(ctx, type_key, matched)
    charts = []
    for c in charts_spec[:16]:
        try:
            charts.append(chart(ctx, type_key, matched, c))
        except HTTPException as exc:
            charts.append({"campo": c.get("campo"), "erro": exc.detail})
    for e in matched:
        if ctx.needs_log(e) and not ctx.protected(e):
            ctx.logged.add(e.id)
    # Ordenação e página.
    order = str(body.get("ordenar") or "name")
    desc = order.startswith("-")
    field = order.lstrip("-")
    if field != "name":
        ctx.check_field(type_key, field)

    def sort_value(e: Entity) -> Any:
        v = (e.name if field == "name" else value(e, field)) if not ctx.protected(e) else None
        return None if v in (None, "", []) else v

    with_value = [(e, sort_value(e)) for e in matched]
    empty = [e for e, v in with_value if v is None]
    filled = [(e, v) for e, v in with_value if v is not None]
    if filled and all(_num(v) is not None and not isinstance(v, str) for _, v in filled):
        filled.sort(key=lambda p: _num(p[1]), reverse=desc)
    else:
        filled.sort(key=lambda p: key(p[1]).lower(), reverse=desc)
    page = [e for e, _ in filled] + empty  # sem valor sempre por último
    limit = max(1, min(int(body.get("limite") or 50), 500))
    offset = max(0, int(body.get("deslocamento") or 0))
    present = security.presenter(db, user)
    items = [present(e, {"id": e.id, "name": e.name, "type": e.type_key, "lat": e.lat, "lon": e.lon,
                         "source": e.source,
                         "properties": security.redact_properties(db, user, e.type_key, e.properties or {})})
             for e in page[offset:offset + limit]]
    present.flush()
    links = link_summary(ctx, matched) if body.get("vinculos", True) else []
    ctx.flush_log()
    et = ctx.type(type_key)
    return {"tipo": type_key, "tipo_rotulo": et.label, "total": len(matched), "total_do_tipo": total_type,
            "truncado": truncated, "protegidos": protected_all,
            "protegidos_fora_do_filtro": protected_all if filters else 0,
            "graficos": charts, "itens": items, "vinculos": links,
            "propriedades": properties(ctx, type_key)}


def properties(ctx: Ctx, type_key: str) -> list[dict[str, Any]]:
    schema = ctx.type(type_key).properties_schema or {}
    access = ctx.property_access(type_key)
    out = [{"campo": k, "rotulo": v[0], "tipo": v[1], "acesso": "livre"} for k, v in BUILTIN.items()]
    for k, spec in schema.items():
        if access.get(k) == "oculta":
            continue
        out.append({"campo": f"properties.{k}", "rotulo": (spec or {}).get("label") or k,
                    "tipo": (spec or {}).get("type") or "string", "acesso": access.get(k, "livre")})
    return out


def types(db: Session, user: User) -> list[dict[str, Any]]:
    ctx = Ctx(db, user)
    from sqlalchemy import func

    counts = dict(db.execute(select(Entity.type_key, func.count()).where(Entity.marking_key.in_(ctx.allowed))
                             .group_by(Entity.type_key)).all())
    src, tgt = aliased(Entity), aliased(Entity)
    links: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for kind, st, tt in db.execute(select(Relation.kind, src.type_key, tgt.type_key).distinct()
                                   .join(src, src.id == Relation.source_id).join(tgt, tgt.id == Relation.target_id)
                                   .where(src.marking_key.in_(ctx.allowed), tgt.marking_key.in_(ctx.allowed))):
        links[st].append({"tipo_relacao": kind, "direcao": "saida", "tipo": tt})
        links[tt].append({"tipo_relacao": kind, "direcao": "entrada", "tipo": st})
    out = []
    for t in db.scalars(select(EntityType).order_by(EntityType.label)):
        n = counts.get(t.key, 0)
        if not n:
            continue
        out.append({"key": t.key, "label": t.label, "description": t.description, "color": t.color, "icon": t.icon,
                    "objetos": n, "vinculos": links.get(t.key, []),
                    "propriedades": len([k for k, a in ctx.property_access(t.key).items() if a != "oculta"])})
    return out


def export_csv(db: Session, user: User, body: dict[str, Any]) -> str:
    ctx = Ctx(db, user)
    type_key = str(body.get("tipo") or "")
    ents, _ = _candidates(ctx, type_key)
    matched = _apply(ctx, type_key, ents, body.get("filtros") or [])
    props = [p["campo"] for p in properties(ctx, type_key) if p["campo"].startswith("properties.")]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "nome", "lat", "lon", "fonte"] + [p.split(".", 1)[1] for p in props])
    present = security.presenter(db, user)
    for e in matched:
        row = present(e, {"name": e.name,
                          "properties": security.redact_properties(db, user, e.type_key, e.properties or {})})
        w.writerow([e.id, row["name"], e.lat, e.lon, e.source] +
                   [key(row["properties"].get(p.split(".", 1)[1])) if row["properties"] else "" for p in props])
    present.flush()
    ctx.flush_log()
    return buf.getvalue()


# --------------------------------------------------------------------------- explorações e listas salvas
KINDS = ("exploracao", "comparacao", "lista")


def saved_dict(item: Exploration, *, visible_ids: list[str] | None = None) -> dict[str, Any]:
    out = {"id": item.id, "tipo_salvo": item.kind, "nome": item.name, "descricao": item.description,
           "dono": item.owner, "compartilhado": item.shared, "tipo": item.type_key, "spec": item.spec,
           "criado_em": item.created_at.isoformat() if item.created_at else None,
           "atualizado_em": item.updated_at.isoformat() if item.updated_at else None,
           "objetos": len(item.object_ids or [])}
    if visible_ids is not None:
        out["ids"] = visible_ids
        out["ocultos"] = len(item.object_ids or []) - len(visible_ids)
    return out


def get_saved(db: Session, user: User, sid: int) -> Exploration:
    item = db.get(Exploration, sid)
    if item is None or (item.owner != user.username and not item.shared and not user.has("admin")):
        raise HTTPException(404, "Exploração não encontrada")
    return item


def save(db: Session, user: User, body: dict[str, Any], item: Exploration | None = None) -> Exploration:
    kind = body.get("tipo_salvo") or "exploracao"
    if kind not in KINDS:
        raise HTTPException(422, "Tipo de item salvo inválido.")
    name = str(body.get("nome") or "").strip()
    if len(name) < 2:
        raise HTTPException(422, "Dê um nome à exploração.")
    ctx = Ctx(db, user)
    type_key = str(body.get("tipo") or "")
    ctx.type(type_key)
    ids: list[str] = []
    if kind == "lista":
        raw = [str(i) for i in body.get("ids") or []]
        if not raw or len(raw) > MAX_OBJECTS:
            raise HTTPException(422, f"Uma lista precisa de 1 a {MAX_OBJECTS} objetos.")
        visible = security.visible_ids(db, ctx.clr, raw)
        ids = [i for i in dict.fromkeys(raw) if i in visible]
    spec = body.get("spec") or {}
    if kind != "lista":
        _apply(ctx, type_key, [], spec.get("filtros") or [])  # valida a estrutura sem consultar
    if item is None:
        item = Exploration(owner=user.username)
        db.add(item)
    elif item.owner != user.username:
        raise HTTPException(403, "Só quem criou pode alterar.")
    item.kind, item.name, item.description = kind, name[:160], str(body.get("descricao") or "")[:2000]
    item.shared, item.type_key, item.spec = bool(body.get("compartilhado")), type_key, spec
    if kind == "lista":
        item.object_ids = ids
    db.commit()
    return item


def list_saved(db: Session, user: User, kind: str | None = None) -> list[dict[str, Any]]:
    q = select(Exploration).where(or_(Exploration.owner == user.username, Exploration.shared.is_(True)))
    if kind:
        q = q.where(Exploration.kind == kind)
    return [saved_dict(i) for i in db.scalars(q.order_by(Exploration.updated_at.desc()).limit(200))]
