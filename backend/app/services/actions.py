"""Tipos de ação: parâmetros, critérios de envio, regras e webhook de escrita.

Segue o modelo documentado para ações de ontologia: um envio é uma única transação; o webhook de escrita
roda antes das regras e, se falhar, nada é gravado; cada envio aceito gera um registro com os objetos
alterados. Os destinos de webhook são nomes publicados pelo operador no servidor, nunca URLs livres.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..config import get_settings
from ..models import Entity, EntityType, Relation
from ..platform_models import ActionLog, ActionType
from . import ontology, security
from .store import normalize, upsert_entity, upsert_relation

PARAM_TYPES = {"string", "number", "integer", "boolean", "date", "enum", "object"}
RULE_OPS = {"create_object", "modify_object", "delete_object", "create_link", "delete_link", "add_markings",
            "adjust_number", "function"}
OPERATORS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "matches", "not_empty"}

DEFAULTS = [
    {
        "key": "abrir_apuracao", "label": "Abrir apuração", "target_type": None,
        "description": "Marca o objeto como em investigação e registra quem abriu e por quê.",
        "parameters": [
            {"key": "objeto", "label": "Objeto", "type": "object", "required": True},
            {"key": "referencia", "label": "Processo ou referência", "type": "string", "required": True},
        ],
        "criteria": [{"kind": "role", "role": "analyst", "message": "Somente analistas abrem apurações."}],
        "rules": [
            {"op": "add_markings", "target": "{objeto}", "markings": ["INVESTIGACAO"]},
            {"op": "modify_object", "target": "{objeto}",
             "properties": {"apuracao_referencia": "{referencia}", "apuracao_aberta_por": "{user}",
                            "apuracao_aberta_em": "{today}"}},
        ],
        "requires_justification": True,
    },
    {
        "key": "corrigir_fornecedor", "label": "Corrigir fornecedor de contrato", "target_type": "contrato",
        "description": "Liga um contrato à empresa correta quando a fonte trouxe o fornecedor incompleto.",
        "parameters": [
            {"key": "contrato", "label": "Contrato", "type": "object", "object_type": "contrato", "required": True},
            {"key": "empresa", "label": "Empresa", "type": "object", "object_type": "empresa", "required": True},
        ],
        "criteria": [{"kind": "role", "role": "analyst", "message": "Somente analistas corrigem vínculos."}],
        "rules": [{"op": "create_link", "source": "{contrato}", "target": "{empresa}", "kind": "fornecido_por",
                   "properties": {"corrigido_por": "{user}"}}],
        "requires_justification": True,
    },
    {
        "key": "registrar_unidade", "label": "Registrar unidade operacional", "target_type": "unidade_operacional",
        "description": "Cadastra equipe, viatura ou base com posição conhecida.",
        "parameters": [
            {"key": "nome", "label": "Nome", "type": "string", "required": True},
            {"key": "organizacao", "label": "Organização", "type": "string", "required": True},
            {"key": "capacidade", "label": "Capacidade", "type": "string", "required": False},
            {"key": "lat", "label": "Latitude", "type": "number", "required": True},
            {"key": "lon", "label": "Longitude", "type": "number", "required": True},
        ],
        "criteria": [
            {"kind": "role", "role": "analyst", "message": "Somente analistas cadastram unidades."},
            {"kind": "param", "param": "lat", "op": "gte", "value": -35, "message": "Latitude fora do Brasil."},
            {"kind": "param", "param": "lat", "op": "lte", "value": 6, "message": "Latitude fora do Brasil."},
        ],
        "rules": [{"op": "create_object", "type": "unidade_operacional", "id": "unidade_operacional:{uuid}",
                   "name": "{nome}", "lat": "{lat}", "lon": "{lon}",
                   "properties": {"organizacao": "{organizacao}", "capacidade": "{capacidade}"},
                   "markings": ["DEFESA"]}],
        "requires_justification": False,
    },
]


def seed_defaults(db: Session) -> None:
    for spec in DEFAULTS:
        if db.get(ActionType, spec["key"]) is None:
            db.add(ActionType(**spec))
    db.flush()


def action_dict(a: ActionType) -> dict[str, Any]:
    return {"key": a.key, "label": a.label, "description": a.description, "target_type": a.target_type,
            "parameters": a.parameters, "criteria": a.criteria, "rules": a.rules, "writeback": a.writeback,
            "requires_justification": a.requires_justification, "version": a.version, "created_by": a.created_by,
            "updated_at": a.updated_at.isoformat() if a.updated_at else None}


def validate_definition(spec: dict[str, Any]) -> None:
    keys = set()
    for p in spec.get("parameters", []):
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,39}", p.get("key", "")) or p.get("type") not in PARAM_TYPES:
            raise HTTPException(422, f"Parâmetro inválido: {p}")
        if p["type"] == "enum" and not p.get("options"):
            raise HTTPException(422, f"O parâmetro {p['key']} precisa de opções.")
        keys.add(p["key"])
    for c in spec.get("criteria", []):
        if c.get("kind") not in {"role", "param", "object_property"}:
            raise HTTPException(422, f"Critério inválido: {c}")
        if c["kind"] != "role" and (c.get("param") not in keys or c.get("op") not in OPERATORS):
            raise HTTPException(422, f"Critério com parâmetro ou operador inválido: {c}")
    rules = spec.get("rules", [])
    if not rules:
        raise HTTPException(422, "Defina ao menos uma regra.")
    if any(r.get("op") not in RULE_OPS for r in rules):
        raise HTTPException(422, "Regra com operação desconhecida.")
    if any(r["op"] == "function" for r in rules) and len(rules) > 1:
        raise HTTPException(422, "Uma regra de função deve ser a única regra.")
    if spec.get("writeback") and spec["writeback"] not in get_settings().action_webhooks:
        raise HTTPException(422, "Webhook de escrita não publicado no servidor.")


def _coerce(p: dict[str, Any], raw: Any) -> Any:
    t = p["type"]
    try:
        if t == "string":
            return str(raw).strip()
        if t == "number":
            return float(raw)
        if t == "integer":
            return int(raw)
        if t == "boolean":
            return raw in (True, "true", "1", 1, "sim")
        if t == "date":
            return date.fromisoformat(str(raw)).isoformat()
        if t == "enum":
            if raw not in p["options"]:
                raise ValueError
            return raw
        return str(raw)
    except (TypeError, ValueError):
        raise HTTPException(422, f"Valor inválido para {p.get('label', p['key'])}.") from None


def _compare(left: Any, op: str, right: Any) -> bool:
    try:
        if op == "eq":
            return left == right
        if op == "neq":
            return left != right
        if op == "gt":
            return left > right
        if op == "gte":
            return left >= right
        if op == "lt":
            return left < right
        if op == "lte":
            return left <= right
        if op == "in":
            return left in (right or [])
        if op == "matches":
            return bool(re.fullmatch(str(right), str(left or "")))
        if op == "not_empty":
            return left not in (None, "", [])
    except TypeError:
        return False
    return False


def evaluate(db: Session, action: ActionType, user: User, params: dict[str, Any]) -> list[str]:
    failures = []
    for c in action.criteria or []:
        ok = True
        if c["kind"] == "role":
            ok = user.has(c["role"])
        elif c["kind"] == "param":
            ok = _compare(params.get(c["param"]), c["op"], c.get("value"))
        elif c["kind"] == "object_property":
            obj = db.get(Entity, str(params.get(c["param"]) or ""))
            ok = obj is not None and _compare((obj.properties or {}).get(c.get("property")), c["op"], c.get("value"))
        if not ok:
            failures.append(c.get("message") or "Critério de envio não atendido.")
    return failures


def _render(value: Any, ctx: dict[str, Any]) -> Any:
    if isinstance(value, str):
        whole = re.fullmatch(r"\{([a-z_][a-z0-9_:]*)\}", value)
        if whole:
            return ctx.get(whole.group(1))
        return re.sub(r"\{([a-z_][a-z0-9_:]*)\}", lambda m: str(ctx.get(m.group(1), "")), value)
    if isinstance(value, dict):
        return {k: _render(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [_render(v, ctx) for v in value]
    return value


def prepare(db: Session, key: str, user: User, raw: dict[str, Any], justification: str = "", *,
            access: str = "") -> tuple[ActionType, dict[str, Any]]:
    """Valida parâmetros, objetos e critérios sem gravar nada. Usado no envio e nas propostas da IA."""
    action = db.get(ActionType, key)
    if action is None:
        raise HTTPException(404, "Tipo de ação não encontrado")
    if action.requires_justification and len(justification.strip()) < 10:
        raise HTTPException(422, "Esta ação exige justificativa com pelo menos 10 caracteres.")
    params: dict[str, Any] = {}
    for p in action.parameters or []:
        value = raw.get(p["key"])
        if value in (None, ""):
            if p.get("required"):
                raise HTTPException(422, f"Informe {p.get('label', p['key'])}.")
            params[p["key"]] = None
            continue
        params[p["key"]] = _coerce(p, value)
        if p["type"] == "object":
            obj = db.get(Entity, params[p["key"]])
            if obj is None:
                raise HTTPException(422, f"Objeto não encontrado para {p.get('label', p['key'])}.")
            if p.get("object_type") and obj.type_key != p["object_type"]:
                raise HTTPException(422, f"{p.get('label', p['key'])} deve ser do tipo {p['object_type']}.")
            security.guard_entity(db, user, obj, access or f"acao:{key}")
    if failures := evaluate(db, action, user, params):
        raise HTTPException(422, {"criteria": failures})
    return action, params


def submit(db: Session, key: str, user: User, raw: dict[str, Any], justification: str = "") -> dict[str, Any]:
    action, params = prepare(db, key, user, raw, justification)
    db.info["actor"], db.info["acao"] = user.username, key  # para o registro de estados dos processos
    now = datetime.now(UTC)
    ctx = {**params, "user": user.username, "now": now.isoformat(), "today": now.date().isoformat(),
           "uuid": uuid.uuid4().hex[:12]}
    writeback: dict[str, Any] = {}
    if action.writeback:
        url = get_settings().action_webhooks.get(action.writeback)
        if not url:
            raise HTTPException(503, "Webhook de escrita indisponível.")
        try:
            r = httpx.post(url, json={"acao": key, "versao": action.version, "parametros": params,
                                      "usuario": user.username, "em": now.isoformat()}, timeout=15)
            r.raise_for_status()
            writeback = {"destino": action.writeback, "status": r.status_code,
                         "resposta": r.json() if "json" in r.headers.get("content-type", "") else r.text[:500]}
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"O sistema externo recusou a ação: {exc}") from None
        ctx["writeback"] = writeback.get("resposta")
    edited: list[str] = []
    result: Any = None
    try:
        for i, rule in enumerate(action.rules or []):
            op = rule["op"]
            if op == "function":
                result = ontology.run_action(db, str(params.get(rule.get("target_param", "objeto"))), rule["name"],
                                             params)
                continue
            r = _render({k: v for k, v in rule.items() if k != "op"}, ctx)
            if op == "create_object":
                et = db.get(EntityType, r["type"])
                if et is None:
                    raise HTTPException(422, f"Tipo {r['type']} inexistente.")
                props = ontology.validate_properties(et.properties_schema or {},
                                                     {k: v for k, v in (r.get("properties") or {}).items()
                                                      if v not in (None, "")}, partial=False)
                eid = r.get("id") or f"{r['type']}:{normalize(str(r['name'])).replace(' ', '_')[:60]}"
                if db.get(Entity, eid):
                    raise HTTPException(409, f"Já existe {eid}.")
                upsert_entity(db, eid, r["type"], str(r["name"]), properties=props,
                              lat=r.get("lat"), lon=r.get("lon"), source=f"acao:{key}", markings=r.get("markings"))
                ctx[f"created:{i}"] = eid
                edited.append(eid)
            elif op in {"modify_object", "add_markings", "delete_object"}:
                obj = db.get(Entity, str(r["target"]))
                if obj is None:
                    raise HTTPException(422, "Objeto alvo não encontrado.")
                if op == "modify_object":
                    obj.properties = {**(obj.properties or {}), **(r.get("properties") or {})}
                elif op == "add_markings":
                    security.apply_markings(obj, r.get("markings") or [])
                else:
                    for rel in db.scalars(select(Relation).where((Relation.source_id == obj.id)
                                                                 | (Relation.target_id == obj.id))):
                        db.delete(rel)
                    db.delete(obj)
                edited.append(obj.id)
            elif op == "adjust_number":
                obj = db.get(Entity, str(r["target"]))
                if obj is None:
                    raise HTTPException(422, "Objeto alvo não encontrado.")
                props = dict(obj.properties or {})
                try:
                    current = float(props.get(r["property"]) or 0)
                    new = current + float(r.get("by") or 0) * (-1 if (r.get("sign") or 1) < 0 else 1)
                except (TypeError, ValueError):
                    raise HTTPException(422, f"{r['property']} de {obj.name} não é numérico.") from None
                if new < float(r.get("floor", 0)):
                    raise HTTPException(422, f"{obj.name} ficaria com {r['property']} abaixo de {r.get('floor', 0)}.")
                ceiling = props.get(r["ceiling_property"]) if r.get("ceiling_property") else None
                if ceiling is not None and new > float(ceiling):
                    raise HTTPException(422, f"{obj.name} passaria de {r['ceiling_property']} ({float(ceiling):g}).")
                props[r["property"]] = int(new) if float(new).is_integer() else new
                obj.properties = props
                edited.append(obj.id)
            elif op == "create_link":
                for eid in (r["source"], r["target"]):
                    if db.get(Entity, str(eid)) is None:
                        raise HTTPException(422, f"Objeto {eid} não encontrado.")
                upsert_relation(db, str(r["source"]), str(r["target"]), r["kind"], properties=r.get("properties"),
                                source=f"acao:{key}")
                edited += [str(r["source"]), str(r["target"])]
            elif op == "delete_link":
                for rel in db.scalars(select(Relation).where(Relation.source_id == str(r["source"]),
                                                             Relation.target_id == str(r["target"]),
                                                             Relation.kind == r["kind"])):
                    db.delete(rel)
                edited += [str(r["source"]), str(r["target"])]
    except ontology.ValidationError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        db.rollback()
        raise
    log = ActionLog(action_key=key, action_version=action.version, username=user.username, parameters=params,
                    edited=sorted(set(edited)), writeback=writeback, justification=justification.strip())
    db.add(log)
    db.commit()
    return {"log_id": log.id, "edited": log.edited, "result": result, "writeback": writeback}


def history(db: Session, key: str | None = None, entity_id: str | None = None, limit: int = 100) -> list[dict]:
    stmt = select(ActionLog).order_by(ActionLog.id.desc()).limit(limit * (5 if entity_id else 1))
    if key:
        stmt = stmt.where(ActionLog.action_key == key)
    out = []
    for log in db.scalars(stmt):
        if entity_id and entity_id not in (log.edited or []):
            continue
        out.append({"id": log.id, "action": log.action_key, "version": log.action_version, "user": log.username,
                    "at": log.at.isoformat(), "parameters": log.parameters, "edited": log.edited,
                    "writeback": log.writeback, "justification": log.justification})
        if len(out) >= limit:
            break
    return out
