"""Operação na borda: fila de mudanças, sincronização com a central e mescla por campo.

Modelo, na linha do que a Palantir descreve para a borda conectada ("uma ontologia, dois ambientes"):
- Cada instalação tem um papel: central ou borda. A borda opera sozinha sem rede e guarda as mudanças.
- Toda gravação em objetos, vínculos e eventos vira um registro de mudança com relógio lógico híbrido (HLC).
  Assim a ordem entre nós não depende do relógio de parede de cada máquina.
- A mescla é por campo. Campo mudado só de um lado entra direto. Campo mudado dos dois lados, com valores
  diferentes, fica com a mudança mais recente pelo HLC e abre um conflito para uma pessoa conferir.
- A central só entrega à borda o que a habilitação e o escopo dela permitem. Se um objeto deixa de ser
  permitido, a borda recebe a ordem de retirá-lo.
- Da borda para a central também sobem, só por acréscimo, o registro de ações e as execuções e propostas da IA.
- Em banda baixa vão só os metadados (nome, posição, situação). O conteúdo completo vai quando o enlace melhora.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import secrets
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException
from sqlalchemy import event as sa_event
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from ..edge_models import (
    AIProposal,
    AIRun,
    ChangeRecord,
    EdgeNode,
    NodeReplica,
    SyncConfig,
    SyncConflict,
    SyncMeta,
)
from ..models import Entity, EntityType, Event, Relation
from ..platform_models import ActionLog
from . import security
from .store import build_search_text

SYNC_KINDS = ("entity", "relation", "event")
APPEND_KINDS = ("action_log", "ai_run", "ai_proposal")
ENTITY_FIELDS = ("type_key", "name", "description", "tags", "lat", "lon", "source", "markings")
EVENT_FIELDS = ("kind", "title", "lat", "lon", "occurred_at", "magnitude", "entity_id", "url", "source",
                "properties")
RELATION_FIELDS = ("properties", "source", "valid_from", "valid_to")
# Banda baixa: o que cabe num enlace de poucos kbit/s e basta para o quadro operacional.
META_ENTITY = {"type_key", "name", "lat", "lon", "markings"}
META_PROPS = {"status", "situacao", "ocupacao", "capacidade", "nivel", "prioridade", "familias"}
META_EVENT = {"kind", "title", "lat", "lon", "occurred_at", "magnitude", "entity_id"}
BASE_HLC = "0000000000000.00000."
MAX_RECORDS = 5000

log = logging.getLogger(__name__)
_lock = threading.Lock()
_clock = {"ms": 0, "c": 0}
# Estado por banco: no mesmo processo podem conviver a central e uma borda simulada (cenário de demonstração).
_states: dict[str, dict[str, Any]] = {}


# --------------------------------------------------------------------------- relógio lógico híbrido
def tick(node: str) -> str:
    with _lock:
        ms = int(time.time() * 1000)
        if ms > _clock["ms"]:
            _clock["ms"], _clock["c"] = ms, 0
        else:
            _clock["c"] += 1
        return f"{_clock['ms']:013d}.{_clock['c']:05d}.{node}"


def observe(hlc: str) -> None:
    """Avança o relógio local ao receber um registro com HLC maior."""
    try:
        ms, c = int(hlc[:13]), int(hlc[14:19])
    except (ValueError, IndexError):
        return
    with _lock:
        if (ms, c) > (_clock["ms"], _clock["c"]):
            _clock["ms"], _clock["c"] = ms, c


# --------------------------------------------------------------------------- configuração
def config(db: Session) -> SyncConfig:
    cfg = db.get(SyncConfig, 1)
    if cfg is None:
        cfg = SyncConfig(id=1)
        db.add(cfg)
        db.flush()
    return cfg


def _bind_key(session: Session) -> str:
    bind = session.get_bind()
    return str(getattr(bind, "url", None) or bind.engine.url)


def refresh_state(db: Session) -> None:
    cfg = db.get(SyncConfig, 1)
    _states[_bind_key(db)] = {"enabled": bool(cfg and cfg.enabled and cfg.node_id),
                              "node": cfg.node_id if cfg else "", "role": cfg.role if cfg else "central"}


def state(db: Session) -> dict[str, Any]:
    return dict(_states.get(_bind_key(db), {"enabled": False, "node": "", "role": "central"}))


def configure(db: Session, *, role: str, node_id: str, node_name: str, central_url: str = "",
              token: str = "", enabled: bool = True) -> SyncConfig:
    if role not in {"central", "borda"}:
        raise HTTPException(422, "Papel deve ser central ou borda.")
    node_id = node_id.strip().lower()
    if not node_id or len(node_id) > 40 or not all(ch.isalnum() or ch in "-_" for ch in node_id):
        raise HTTPException(422, "Identificador do nó: letras, números, hífen e sublinhado, até 40 caracteres.")
    cfg = config(db)
    if cfg.node_id and cfg.node_id != node_id and db.scalar(select(func.count()).select_from(ChangeRecord)):
        raise HTTPException(409, "Esta instalação já registrou mudanças com outro identificador.")
    cfg.role, cfg.node_id, cfg.node_name, cfg.enabled = role, node_id, node_name.strip()[:160] or node_id, enabled
    if central_url:
        cfg.central_url = central_url.rstrip("/")
    if token:
        cfg.token = token
    db.commit()
    refresh_state(db)
    return cfg


def config_dict(db: Session) -> dict[str, Any]:
    cfg = config(db)
    pending = 0
    if cfg.enabled and cfg.role == "borda":
        pending = db.scalar(select(func.count()).select_from(ChangeRecord).where(
            ChangeRecord.origin == cfg.node_id, ChangeRecord.seq > cfg.pushed_seq)) or 0
    return {
        "ativo": cfg.enabled, "papel": cfg.role, "no_id": cfg.node_id, "no_nome": cfg.node_name,
        "central_url": cfg.central_url, "tem_token": bool(cfg.token), "conexao": cfg.link_up,
        "banda_baixa": cfg.low_bandwidth, "pendentes": pending, "enviado_ate": cfg.pushed_seq,
        "recebido_ate": cfg.cursor_full, "recebido_meta_ate": cfg.cursor_meta,
        "ultima_sincronizacao": _iso(cfg.last_sync_at), "ultimo_resultado": cfg.last_result,
        "conflitos_abertos": db.scalar(select(func.count()).select_from(SyncConflict).where(
            SyncConflict.status == "aberto")) or 0,
        "mudancas": db.scalar(select(func.count()).select_from(ChangeRecord)) or 0,
    }


def _iso(v: datetime | None) -> str | None:
    if v is None:
        return None
    return (v if v.tzinfo else v.replace(tzinfo=UTC)).isoformat()


# --------------------------------------------------------------------------- captura das mudanças
def _jsonable(v: Any) -> Any:
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=UTC)).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def object_key(kind: str, obj: Any) -> str:
    if kind == "relation":
        return f"{obj.source_id}|{obj.target_id}|{obj.kind}"
    return str(obj.id)


def _entity_fields(e: Entity, changed: Iterable[str] | None = None, old_props: dict | None = None) -> dict:
    names = ENTITY_FIELDS if changed is None else [f for f in ENTITY_FIELDS if f in changed]
    out = {f: _jsonable(getattr(e, f)) for f in names}
    props = e.properties or {}
    if changed is None:
        out.update({f"properties.{k}": v for k, v in props.items()})
    elif "properties" in changed:
        before = old_props or {}
        for k in set(before) | set(props):
            if before.get(k) != props.get(k) or (k in before) != (k in props):
                out[f"properties.{k}"] = props.get(k)
    return out


def _changed(obj: Any, fields: Iterable[str]) -> tuple[set[str], dict | None]:
    state_ = inspect(obj)
    changed, old_props = set(), None
    for f in fields:
        hist = state_.attrs[f].history
        if hist.has_changes():
            changed.add(f)
            if f == "properties":
                old_props = (hist.deleted[0] if hist.deleted else None) or {}
    return changed, old_props


def _markings_for(session: Session, kind: str, obj: Any) -> list[str]:
    if kind == "entity":
        return list(obj.markings or [])
    ids = [obj.source_id, obj.target_id] if kind == "relation" else [obj.entity_id] if obj.entity_id else []
    out: set[str] = set()
    for i in ids:
        e = session.get(Entity, i)
        if e is not None:
            out |= set(e.markings or [])
    return sorted(out)


def _row(obj: Any, fields: Iterable[str]) -> dict[str, Any]:
    return {f: _jsonable(getattr(obj, f)) for f in fields}


AI_RUN_FIELDS = ("at", "node", "username", "kind", "agent", "model", "engine", "task", "answer", "steps", "read_ids",
                 "markings", "redacted", "proposals", "status", "error", "duration_ms")
PROPOSAL_FIELDS = ("uid", "node", "created_at", "agent", "requested_by", "action_key", "parameters", "justification",
                   "status", "reviewed_by", "reviewed_at", "review_note", "result")
ACTION_LOG_FIELDS = ("action_key", "action_version", "username", "at", "parameters", "edited", "writeback",
                     "justification")


def _capture(session: Session, flush_context, instances) -> None:  # noqa: ARG001 - assinatura do SQLAlchemy
    if session.info.get("sync_apply"):
        return
    st = _states.get(_bind_key(session))
    if not st or not st["enabled"]:
        return
    node = st["node"]
    records: list[ChangeRecord] = []
    with session.no_autoflush:
        for obj in list(session.new) + list(session.dirty) + list(session.deleted):
            if isinstance(obj, Entity):
                kind = "entity"
            elif isinstance(obj, Relation):
                kind = "relation"
            elif isinstance(obj, Event):
                kind = "event"
            elif st["role"] == "borda" and isinstance(obj, ActionLog | AIRun | AIProposal):
                kind = ("action_log" if isinstance(obj, ActionLog) else "ai_run" if isinstance(obj, AIRun)
                        else "ai_proposal")
                if obj in session.deleted or (kind != "ai_proposal" and obj not in session.new):
                    continue
                if kind == "ai_proposal" and obj not in session.new and not session.is_modified(obj):
                    continue
                fields = (ACTION_LOG_FIELDS if kind == "action_log" else AI_RUN_FIELDS if kind == "ai_run"
                          else PROPOSAL_FIELDS)
                oid = obj.uid if kind == "ai_proposal" else uuid.uuid4().hex
                records.append(ChangeRecord(uid=uuid.uuid4().hex, origin=node, hlc=tick(node), kind=kind,
                                            object_id=oid, op="upsert", fields=_row(obj, fields), markings=[]))
                continue
            else:
                continue
            key = f"{kind}:{object_key(kind, obj)}"
            meta = session.get(SyncMeta, key)
            if meta is None:
                meta = SyncMeta(key=key, hlc="", fields={})
                session.add(meta)
            base = meta.hlc
            hlc = tick(node)
            if obj in session.deleted:
                op, fields = "delete", {}
                meta.deleted = True
            elif obj in session.new:
                op = "upsert"
                fields = (_entity_fields(obj) if kind == "entity"
                          else _row(obj, EVENT_FIELDS if kind == "event" else RELATION_FIELDS))
                meta.deleted = False
            else:
                if not session.is_modified(obj):
                    continue
                if kind == "entity":
                    changed, old_props = _changed(obj, (*ENTITY_FIELDS, "properties"))
                    fields = _entity_fields(obj, changed, old_props)
                else:
                    names = EVENT_FIELDS if kind == "event" else RELATION_FIELDS
                    changed, _ = _changed(obj, names)
                    fields = {f: _jsonable(getattr(obj, f)) for f in changed}
                if not fields:
                    continue
                op = "upsert"
            meta.hlc = hlc
            meta.fields = {**(meta.fields or {}), **{f: hlc for f in fields}}
            records.append(ChangeRecord(uid=uuid.uuid4().hex, origin=node, hlc=hlc, base_hlc=base, kind=kind,
                                        object_id=object_key(kind, obj), op=op, fields=fields,
                                        markings=_markings_for(session, kind, obj)))
    session.add_all(records)


def install() -> None:
    """Liga a captura em todas as sessões. Chamado uma vez na inicialização."""
    if not sa_event.contains(Session, "before_flush", _capture):
        sa_event.listen(Session, "before_flush", _capture)


# --------------------------------------------------------------------------- serialização
def record_dict(r: ChangeRecord) -> dict[str, Any]:
    return {"uid": r.uid, "origin": r.origin, "hlc": r.hlc, "base_hlc": r.base_hlc, "kind": r.kind,
            "object_id": r.object_id, "op": r.op, "fields": r.fields, "markings": r.markings, "seq": r.seq}


def _meta_only(rec: dict[str, Any]) -> dict[str, Any] | None:
    if rec["kind"] == "relation" or rec["op"] != "upsert":
        return rec if rec["op"] != "upsert" else None
    keep = META_ENTITY if rec["kind"] == "entity" else META_EVENT
    fields = {k: v for k, v in rec["fields"].items()
              if k in keep or (k.startswith("properties.") and k.split(".", 1)[1] in META_PROPS)}
    return {**rec, "fields": fields} if fields else None


def payload_size(records: list[dict]) -> dict[str, int]:
    raw = json.dumps(records, ensure_ascii=False, default=str).encode()
    return {"bytes": len(raw), "bytes_comprimidos": len(gzip.compress(raw))}


# --------------------------------------------------------------------------- aplicação de registros remotos
def _get_obj(db: Session, kind: str, object_id: str) -> Any:
    if kind == "entity":
        return db.get(Entity, object_id)
    if kind == "event":
        return db.get(Event, object_id)
    src, tgt, k = object_id.split("|", 2)
    return db.scalar(select(Relation).where(Relation.source_id == src, Relation.target_id == tgt, Relation.kind == k))


def _value(obj: Any, kind: str, f: str) -> Any:
    if obj is None:
        return None
    if f.startswith("properties.") and kind == "entity":
        return (obj.properties or {}).get(f.split(".", 1)[1])
    return _jsonable(getattr(obj, f, None))


def _parse_dt(v: Any) -> datetime | None:
    if v in (None, ""):
        return None
    d = datetime.fromisoformat(str(v))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def _write(db: Session, kind: str, object_id: str, obj: Any, values: dict[str, Any]) -> Any:
    if kind == "entity":
        if obj is None:
            if "type_key" not in values or "name" not in values or db.get(EntityType, values["type_key"]) is None:
                return None  # sem tipo conhecido não há como criar; chega na carga completa
            obj = Entity(id=object_id, type_key=values["type_key"], name=values["name"], description="",
                         properties={}, tags=[], source="sincronizacao", markings=[], marking_key="")
            db.add(obj)
        props = dict(obj.properties or {})
        for f, v in values.items():
            if f.startswith("properties."):
                k = f.split(".", 1)[1]
                if v is None:
                    props.pop(k, None)
                else:
                    props[k] = v
            elif f == "markings":
                security.replace_markings(obj, v or [])
            elif f in ENTITY_FIELDS:
                setattr(obj, f, v)
        obj.properties = props
        txt = " ".join(str(v) for v in props.values() if isinstance(v, str | int))
        obj.search_text = build_search_text(obj.name, obj.description or "", obj.tags or [], txt)
        return obj
    if kind == "event":
        if obj is None:
            if "kind" not in values or "occurred_at" not in values:
                return None
            obj = Event(id=object_id, kind=values["kind"], title=values.get("title") or "",
                        occurred_at=_parse_dt(values["occurred_at"]), source=values.get("source") or "sincronizacao",
                        properties={})
            db.add(obj)
        for f, v in values.items():
            if f in EVENT_FIELDS:
                setattr(obj, f, _parse_dt(v) if f == "occurred_at" else v)
        return obj
    src, tgt, k = object_id.split("|", 2)
    if obj is None:
        if db.get(Entity, src) is None or db.get(Entity, tgt) is None:
            return None
        obj = Relation(source_id=src, target_id=tgt, kind=k, properties={}, source="sincronizacao")
        db.add(obj)
    for f, v in values.items():
        if f in {"valid_from", "valid_to"}:
            setattr(obj, f, date.fromisoformat(v) if v else None)
        elif f in RELATION_FIELDS:
            setattr(obj, f, v)
    return obj


def _delete(db: Session, kind: str, obj: Any) -> None:
    if obj is None:
        return
    if kind == "entity":
        for rel in db.scalars(select(Relation).where((Relation.source_id == obj.id) | (Relation.target_id == obj.id))):
            db.delete(rel)
    db.delete(obj)


def _base_value(db: Session, kind: str, object_id: str, f: str, base_hlc: str) -> tuple[bool, Any]:
    """Último valor do campo que os dois lados conheciam antes das edições concorrentes."""
    if not base_hlc:
        return False, None
    rows = db.scalars(select(ChangeRecord).where(ChangeRecord.kind == kind, ChangeRecord.object_id == object_id,
                                                 ChangeRecord.hlc <= base_hlc).order_by(ChangeRecord.hlc.desc()))
    for r in rows:
        if f in (r.fields or {}):
            return True, r.fields[f]
    return False, None


def _conflict(db: Session, rec: dict, f: str, local_value: Any, local_hlc: str, winner: str) -> SyncConflict:
    has_base, base = _base_value(db, rec["kind"], rec["object_id"], f, rec.get("base_hlc", ""))
    c = SyncConflict(kind=rec["kind"], object_id=rec["object_id"], field=f, local_value=local_value,
                     local_hlc=local_hlc, remote_value=rec["fields"].get(f) if f in rec["fields"] else None,
                     remote_hlc=rec["hlc"], remote_origin=rec["origin"], winner=winner, base_value=base,
                     has_base=has_base)
    db.add(c)
    return c


def _supersede(db: Session, kind: str, object_id: str, f: str, origin: str) -> None:
    """Uma mudança posterior que já conhecia as duas versões encerra o conflito do campo."""
    for c in db.scalars(select(SyncConflict).where(SyncConflict.kind == kind, SyncConflict.object_id == object_id,
                                                   SyncConflict.field == f, SyncConflict.status == "aberto")):
        c.status, c.resolved_by, c.resolved_at = "superado", f"mudança de {origin}", datetime.now(UTC)


def _apply_append(db: Session, rec: dict) -> None:
    f = rec["fields"]
    if rec["kind"] == "action_log":
        db.add(ActionLog(action_key=f["action_key"], action_version=f.get("action_version") or 1,
                         username=f"{f['username']}@{rec['origin']}", at=_parse_dt(f.get("at")) or datetime.now(UTC),
                         parameters=f.get("parameters") or {}, edited=f.get("edited") or [],
                         writeback=f.get("writeback") or {}, justification=f.get("justification") or ""))
    elif rec["kind"] == "ai_run":
        # Valores nulos ficam de fora para valerem os padrões da tabela (listas vazias, zero).
        values = {k: (_parse_dt(v) if k == "at" else v) for k, v in f.items() if k in AI_RUN_FIELDS and v is not None}
        values["node"] = values.get("node") or rec["origin"]
        db.add(AIRun(**values))
    elif rec["kind"] == "ai_proposal":
        p = db.scalar(select(AIProposal).where(AIProposal.uid == f["uid"]))
        values = {k: (_parse_dt(v) if k in {"created_at", "reviewed_at"} else v)
                  for k, v in f.items() if k in PROPOSAL_FIELDS}
        values["node"] = values.get("node") or rec["origin"]
        if p is None:
            db.add(AIProposal(**values))
        else:
            for k, v in values.items():
                setattr(p, k, v)


def apply_records(db: Session, records: list[dict], *, store: bool = True) -> dict[str, Any]:
    """Aplica registros recebidos. `store=False` em banda baixa: aplica sem guardar, para receber de novo completo."""
    applied, skipped, conflicts = 0, 0, []
    db.info["sync_apply"] = True
    try:
        known = set(db.scalars(select(ChangeRecord.uid).where(ChangeRecord.uid.in_([r["uid"] for r in records]))))
        for rec in records:
            if rec["uid"] in known:
                skipped += 1
                continue
            observe(rec["hlc"])
            kind = rec["kind"]
            if kind in APPEND_KINDS:
                _apply_append(db, rec)
            elif kind in SYNC_KINDS:
                conflicts += _apply_sync(db, rec)
            else:
                skipped += 1
                continue
            if store and rec["op"] != "purge":
                db.add(ChangeRecord(uid=rec["uid"], origin=rec["origin"], hlc=rec["hlc"],
                                    base_hlc=rec.get("base_hlc", ""), kind=kind, object_id=rec["object_id"],
                                    op=rec["op"], fields=rec["fields"], markings=rec.get("markings") or []))
                known.add(rec["uid"])
            applied += 1
            db.flush()
        db.commit()
    finally:
        db.info.pop("sync_apply", None)
    return {"aplicados": applied, "ignorados": skipped, "conflitos": len(conflicts),
            "conflitos_ids": [c.id for c in conflicts]}


def _apply_sync(db: Session, rec: dict) -> list[SyncConflict]:
    kind, oid = rec["kind"], rec["object_id"]
    key = f"{kind}:{oid}"
    meta = db.get(SyncMeta, key)
    if meta is None:
        meta = SyncMeta(key=key, hlc="", fields={})
        db.add(meta)
    obj = _get_obj(db, kind, oid)
    out: list[SyncConflict] = []
    if rec["op"] == "purge":
        _delete(db, kind, obj)
        db.delete(meta)
        return out
    if rec["op"] == "delete":
        local_max = max((meta.fields or {}).values(), default="")
        if rec["hlc"] >= local_max:
            _delete(db, kind, obj)
            meta.deleted, meta.hlc = True, max(meta.hlc, rec["hlc"])
        elif local_max > rec.get("base_hlc", ""):
            out.append(_conflict(db, rec, "(exclusão)", "editado depois", local_max, "local"))
        return out
    fields = dict(meta.fields or {})
    to_apply: dict[str, Any] = {}
    for f, v in rec["fields"].items():
        local_h = fields.get(f, "")
        current = _value(obj, kind, f)
        concurrent = bool(local_h) and local_h > rec.get("base_hlc", "")
        if rec["hlc"] <= local_h:
            if rec["hlc"] != local_h and concurrent and current != v:
                out.append(_conflict(db, rec, f, current, local_h, "local"))
            continue
        if concurrent and current != v and obj is not None and not meta.deleted:
            out.append(_conflict(db, rec, f, current, local_h, "remoto"))
        elif not concurrent and local_h:
            _supersede(db, kind, oid, f, rec["origin"])
        to_apply[f] = v
        fields[f] = rec["hlc"]
    if to_apply:
        written = _write(db, kind, oid, obj, to_apply)
        if written is None:
            return out
    meta.fields = fields
    meta.hlc = max(meta.hlc or "", rec["hlc"])
    meta.deleted = False
    return out


# --------------------------------------------------------------------------- central: bordas registradas
def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register_node(db: Session, node_id: str, name: str, grants: list[str], scope: dict[str, Any],
                  public_key: str, by: str) -> tuple[EdgeNode, str]:
    cfg = config(db)
    if not (cfg.enabled and cfg.role == "central"):
        raise HTTPException(409, "Ative esta instalação como central antes de registrar bordas.")
    node_id = node_id.strip().lower()
    if not node_id or not all(ch.isalnum() or ch in "-_" for ch in node_id) or node_id == cfg.node_id:
        raise HTTPException(422, "Identificador de borda inválido.")
    if db.get(EdgeNode, node_id):
        raise HTTPException(409, "Já existe uma borda com esse identificador.")
    cat = security.catalog(db)
    bad = [g for g in grants if g.upper() not in cat]
    if bad:
        raise HTTPException(422, f"Marcações desconhecidas: {bad}")
    token = secrets.token_urlsafe(32)
    node = EdgeNode(id=node_id, name=name.strip() or node_id, token_hash=_hash(token),
                    grants=sorted({g.upper() for g in grants}), scope=_clean_scope(scope),
                    public_key=public_key or "", created_by=by)
    db.add(node)
    if public_key:
        from . import packages
        packages.trust(db, f"Borda {node.name}", public_key, by)
    db.commit()
    return node, token


def _clean_scope(scope: dict[str, Any] | None) -> dict[str, Any]:
    scope = scope or {}
    out: dict[str, Any] = {}
    if scope.get("tipos"):
        out["tipos"] = sorted({str(t) for t in scope["tipos"]})
    if scope.get("caixa"):
        box = [float(x) for x in scope["caixa"]]
        if len(box) != 4 or not (-180 <= box[0] < box[2] <= 180 and -90 <= box[1] < box[3] <= 90):
            raise HTTPException(422, "Caixa geográfica: [oeste, sul, leste, norte].")
        out["caixa"] = box
    return out


def node_dict(n: EdgeNode) -> dict[str, Any]:
    return {"id": n.id, "nome": n.name, "habilitacoes": n.grants, "escopo": n.scope, "criado_por": n.created_by,
            "criado_em": _iso(n.created_at), "visto_em": _iso(n.last_seen_at), "recebido_ate": n.received_seq,
            "revogado": n.revoked, "tem_chave": bool(n.public_key)}


def authenticate(db: Session, node_id: str, token: str) -> EdgeNode:
    node = db.get(EdgeNode, (node_id or "").lower())
    if node is None or node.revoked or not secrets.compare_digest(node.token_hash, _hash(token or "")):
        raise HTTPException(401, "Borda não autorizada.")
    return node


def _node_clearance(db: Session, node: EdgeNode) -> security.Clearance:
    cat = security.catalog(db)
    level = max((cat[k].level for k in node.grants if k in cat and cat[k].category == "classificacao"), default=0)
    controls = frozenset(k for k in node.grants if k in cat and cat[k].category == "controle")
    return security.Clearance(f"no:{node.id}", level, controls)


def _in_scope(db: Session, node: EdgeNode, rec: dict, replicas: set[str]) -> bool:
    scope = node.scope or {}
    kind = rec["kind"]
    if kind == "relation":
        src, tgt, _ = rec["object_id"].split("|", 2)
        return f"entity:{src}" in replicas and f"entity:{tgt}" in replicas
    if kind == "entity":
        e = db.get(Entity, rec["object_id"])
        type_key = rec["fields"].get("type_key") or (e.type_key if e else None)
        lat = rec["fields"].get("lat", e.lat if e else None)
        lon = rec["fields"].get("lon", e.lon if e else None)
        if scope.get("tipos") and type_key not in scope["tipos"]:
            return f"entity:{rec['object_id']}" in replicas and rec["op"] == "delete"
    else:
        ev = db.get(Event, rec["object_id"])
        lat = rec["fields"].get("lat", ev.lat if ev else None)
        lon = rec["fields"].get("lon", ev.lon if ev else None)
    box = scope.get("caixa")
    if box:
        if lat is None or lon is None:
            # Sem posição só passa objeto de tipo listado no escopo; evento sem posição fica na central.
            return kind == "entity" and bool(scope.get("tipos"))
        if not (box[0] <= lon <= box[2] and box[1] <= lat <= box[3]):
            return f"{kind}:{rec['object_id']}" in replicas and rec["op"] == "delete"
    return True


def _snapshot(db: Session, node: EdgeNode, central: str) -> list[dict]:
    """Carga inicial: estado atual do que a borda pode receber, com o relógio de cada campo."""
    out: list[dict] = []
    metas = {m.key: m for m in db.scalars(select(SyncMeta))}

    def rec(kind: str, oid: str, fields: dict, markings: list[str]) -> dict:
        meta = metas.get(f"{kind}:{oid}")
        hlc = (meta.hlc if meta and meta.hlc else BASE_HLC + central)
        return {"uid": f"carga:{kind}:{oid}:{hlc}", "origin": central, "hlc": hlc, "base_hlc": "", "kind": kind,
                "object_id": oid, "op": "upsert", "fields": fields, "markings": markings}

    q = select(Entity)
    if (node.scope or {}).get("tipos"):
        q = q.where(Entity.type_key.in_(node.scope["tipos"]))
    for e in db.scalars(q):
        out.append(rec("entity", e.id, _entity_fields(e), list(e.markings or [])))
    ids = {r["object_id"] for r in out}
    for r in db.scalars(select(Relation).where(Relation.source_id.in_(ids), Relation.target_id.in_(ids))):
        out.append(rec("relation", object_key("relation", r), _row(r, RELATION_FIELDS), []))
    if (node.scope or {}).get("caixa"):
        box = node.scope["caixa"]
        for ev in db.scalars(select(Event).where(Event.lon.between(box[0], box[2]), Event.lat.between(box[1], box[3]))
                             .order_by(Event.occurred_at.desc()).limit(2000)):
            out.append(rec("event", ev.id, _row(ev, EVENT_FIELDS), []))
    return out


def build_pull(db: Session, node: EdgeNode, cursor: int, mode: str = "completo") -> dict[str, Any]:
    """O que a central entrega à borda a partir do cursor, filtrado pela habilitação e pelo escopo."""
    cfg = config(db)
    cat = security.catalog(db)
    clr = _node_clearance(db, node)
    replicas = set(db.scalars(select(NodeReplica.key).where(NodeReplica.node_id == node.id)))
    candidates: list[dict] = []
    top = db.scalar(select(func.max(ChangeRecord.seq))) or 0
    if cursor <= 0:
        candidates = _snapshot(db, node, cfg.node_id)
    rows = list(db.scalars(select(ChangeRecord).where(
        ChangeRecord.seq > max(cursor, 0), ChangeRecord.origin != node.id, ChangeRecord.kind.in_(SYNC_KINDS))
        .order_by(ChangeRecord.seq).limit(MAX_RECORDS)))
    if rows:
        top = rows[-1].seq if len(rows) == MAX_RECORDS else top
    candidates += [record_dict(r) for r in rows]
    out: list[dict] = []
    withheld = 0
    for rec in candidates:
        key = f"{rec['kind']}:{rec['object_id']}"
        markings = rec.get("markings") or []
        if rec["kind"] == "entity" and rec["op"] == "upsert" and "markings" not in rec["fields"]:
            e = db.get(Entity, rec["object_id"])
            markings = list(e.markings or []) if e else markings
        allowed = clr.can_see(markings, cat) and _in_scope(db, node, rec, replicas)
        if not allowed:
            withheld += 1
            if key in replicas:
                out.append({**rec, "op": "purge", "fields": {}, "markings": [], "uid": f"retirar:{key}:{rec['hlc']}"})
                replicas.discard(key)
                db.query(NodeReplica).filter_by(node_id=node.id, key=key).delete()
            continue
        if rec["op"] == "delete":
            replicas.discard(key)
            db.query(NodeReplica).filter_by(node_id=node.id, key=key).delete()
        elif key not in replicas:
            replicas.add(key)
            db.add(NodeReplica(node_id=node.id, key=key))
        out.append(rec)
    if mode == "metadados":
        out = [m for m in (_meta_only(r) for r in out) if m]
    node.last_seen_at = datetime.now(UTC)
    db.commit()
    return {"registros": out, "cursor": top, "modo": mode, "retidos": withheld, **payload_size(out)}


def _push_allowed(db: Session, node: EdgeNode, rec: dict, replicas: set[str], clr: security.Clearance,
                  cat: dict[str, Any]) -> bool:
    """A borda só muda o que poderia receber: dentro do escopo e com marcações que ela tem."""
    if rec.get("kind") in APPEND_KINDS:
        return True
    if rec.get("kind") not in SYNC_KINDS or rec.get("op") == "purge":
        return False
    markings = list(rec.get("markings") or [])
    if rec["kind"] == "entity":
        e = db.get(Entity, rec["object_id"])
        markings += list((e.markings if e else None) or []) + list(rec["fields"].get("markings") or [])
    return clr.can_see(markings, cat) and _in_scope(db, node, rec, replicas)


def accept_push(db: Session, node: EdgeNode, records: list[dict]) -> dict[str, Any]:
    """Recebe as mudanças da borda. Só registros nascidos nela e dentro do que ela pode ver são aplicados."""
    foreign = [r for r in records if r.get("origin") != node.id]
    if foreign:
        raise HTTPException(422, "A borda só envia mudanças nascidas nela.")
    cat = security.catalog(db)
    clr = _node_clearance(db, node)
    replicas = set(db.scalars(select(NodeReplica.key).where(NodeReplica.node_id == node.id)))
    accepted, refused = [], []
    for rec in sorted(records, key=lambda r: r.get("seq", 0)):
        if not _push_allowed(db, node, rec, replicas, clr, cat):
            refused.append(f"{rec.get('kind')}:{rec.get('object_id')}")
            continue
        accepted.append(rec)
        key = f"{rec['kind']}:{rec['object_id']}"
        if rec["kind"] in SYNC_KINDS and rec["op"] == "upsert" and key not in replicas:
            replicas.add(key)
            db.add(NodeReplica(node_id=node.id, key=key))
    if refused:
        log.warning("Borda %s: %d mudança(s) fora do escopo recusada(s): %s", node.id, len(refused), refused[:10])
    result = apply_records(db, accepted)
    top = max((int(r.get("seq", 0)) for r in records), default=node.received_seq)
    node.received_seq = max(node.received_seq, top)
    node.last_seen_at = datetime.now(UTC)
    db.commit()
    return {**result, "recusados": len(refused), "recusados_ids": refused[:50], "recebido_ate": node.received_seq}


# --------------------------------------------------------------------------- borda: enviar e receber
def outbox(db: Session, limit: int = MAX_RECORDS) -> list[dict]:
    cfg = config(db)
    rows = db.scalars(select(ChangeRecord).where(ChangeRecord.origin == cfg.node_id, ChangeRecord.seq > cfg.pushed_seq)
                      .order_by(ChangeRecord.seq).limit(limit))
    return [record_dict(r) for r in rows]


Transport = Callable[[str, dict[str, Any]], dict[str, Any]]


def http_transport(cfg: SyncConfig) -> Transport:
    import httpx

    def call(path: str, body: dict[str, Any]) -> dict[str, Any]:
        r = httpx.post(f"{cfg.central_url}/api/sync/{path}", json=body, timeout=60,
                       headers={"X-Mirante-No": cfg.node_id, "Authorization": f"Bearer {cfg.token}"})
        if r.status_code >= 400:
            raise HTTPException(502, f"A central respondeu {r.status_code}: {r.text[:300]}")
        return r.json()

    return call


def synchronize(db: Session, transport: Transport | None = None, mode: str | None = None) -> dict[str, Any]:
    """Envia a fila da borda e recebe o que mudou na central."""
    cfg = config(db)
    if not (cfg.enabled and cfg.role == "borda"):
        raise HTTPException(409, "Esta instalação não está configurada como borda.")
    if not cfg.link_up:
        raise HTTPException(409, "Sem conexão com a central. As mudanças continuam na fila local.")
    if transport is None:
        if not (cfg.central_url and cfg.token):
            raise HTTPException(409, "Informe o endereço da central e o token desta borda.")
        transport = http_transport(cfg)
    mode = mode or ("metadados" if cfg.low_bandwidth else "completo")
    sent = outbox(db)
    if mode == "metadados":
        # Em banda baixa a borda envia só o essencial; o registro completo sobe na próxima conexão boa.
        essentials = [{**m, "uid": m["uid"] + ":meta"}
                      for m in (_meta_only(r) for r in sent if r["kind"] in SYNC_KINDS) if m]
        up = transport("push", {"registros": essentials, "parcial": True}) if essentials else {"aplicados": 0}
    else:
        up = transport("push", {"registros": sent}) if sent else {"aplicados": 0, "recebido_ate": cfg.pushed_seq}
        if sent:
            cfg.pushed_seq = max(r["seq"] for r in sent)
    cursor = cfg.cursor_full if mode == "completo" else max(cfg.cursor_full, cfg.cursor_meta)
    down = transport("pull", {"cursor": cursor, "modo": mode})
    applied = apply_records(db, down["registros"], store=mode == "completo")
    cfg = config(db)
    if mode == "completo":
        cfg.cursor_full = down["cursor"]
        cfg.cursor_meta = max(cfg.cursor_meta, down["cursor"])
    else:
        cfg.cursor_meta = down["cursor"]
    result = {"modo": mode, "enviados": len(sent) if mode == "completo" else up.get("aplicados", 0),
              "recebidos": len(down["registros"]), "aplicados": applied["aplicados"],
              "conflitos": applied["conflitos"], "conflitos_na_central": up.get("conflitos", 0),
              "recusados_pela_central": up.get("recusados", 0),
              "retidos_pela_central": down.get("retidos", 0), "bytes_recebidos": down.get("bytes", 0),
              "bytes_recebidos_comprimidos": down.get("bytes_comprimidos", 0), "em": datetime.now(UTC).isoformat()}
    cfg.last_sync_at = datetime.now(UTC)
    cfg.last_result = result
    db.commit()
    return result


def set_link(db: Session, up: bool, low_bandwidth: bool | None = None) -> SyncConfig:
    cfg = config(db)
    cfg.link_up = up
    if low_bandwidth is not None:
        cfg.low_bandwidth = low_bandwidth
    db.commit()
    return cfg


# --------------------------------------------------------------------------- conflitos e consultas
def conflict_dict(c: SyncConflict) -> dict[str, Any]:
    return {"id": c.id, "em": _iso(c.at), "tipo": c.kind, "objeto": c.object_id, "campo": c.field,
            "valor_local": c.local_value, "valor_remoto": c.remote_value, "origem_remota": c.remote_origin,
            "valor_anterior": c.base_value if c.has_base else None, "tem_anterior": c.has_base,
            "vencedor": c.winner, "status": c.status, "resolvido_por": c.resolved_by,
            "resolvido_em": _iso(c.resolved_at)}


def resolve_conflict(db: Session, cid: int, decision: str, user: str) -> dict[str, Any]:
    """`manter` confirma o vencedor; `trocar` grava o valor perdedor; `somar` aplica as duas mudanças a um número.

    Trocar e somar viram mudança nova, que se propaga aos outros nós e encerra o conflito do outro lado."""
    c = db.get(SyncConflict, cid)
    if c is None:
        raise HTTPException(404, "Conflito não encontrado")
    if c.status != "aberto":
        raise HTTPException(409, "Conflito já resolvido.")
    if decision not in {"manter", "trocar", "somar"}:
        raise HTTPException(422, "Decisão deve ser manter, trocar ou somar.")
    if decision in {"trocar", "somar"}:
        obj = _get_obj(db, c.kind, c.object_id)
        if obj is None or c.field == "(exclusão)":
            raise HTTPException(409, "O objeto não existe mais aqui; não há valor para gravar.")
        loser = c.local_value if c.winner == "remoto" else c.remote_value
        if decision == "somar":
            numbers = (c.local_value, c.remote_value, c.base_value)
            if not c.has_base or not all(isinstance(v, int | float) and not isinstance(v, bool) for v in numbers):
                raise HTTPException(422, "Somar vale só para números com valor anterior conhecido.")
            total = c.local_value + c.remote_value - c.base_value
            loser = int(total) if float(total).is_integer() else total
        if c.field.startswith("properties.") and c.kind == "entity":
            obj.properties = {**(obj.properties or {}), c.field.split(".", 1)[1]: loser}
        elif c.field == "markings" and c.kind == "entity":
            security.replace_markings(obj, loser or [])
        elif c.field in {"occurred_at"}:
            setattr(obj, c.field, _parse_dt(loser))
        else:
            setattr(obj, c.field, loser)
    c.status = {"manter": "mantido", "trocar": "trocado", "somar": "somado"}[decision]
    c.resolved_by, c.resolved_at = user, datetime.now(UTC)
    db.commit()
    return conflict_dict(c)


def recent_changes(db: Session, limit: int = 100, kinds: Iterable[str] | None = None) -> list[dict]:
    q = select(ChangeRecord).order_by(ChangeRecord.seq.desc()).limit(limit)
    if kinds:
        q = q.where(ChangeRecord.kind.in_(list(kinds)))
    return [{**record_dict(r), "em": _iso(r.at)} for r in db.scalars(q)]
