"""Mineração de processos: modelo de estados, registro de mudanças, descoberta, conformidade e métricas.

Inspirado no Machinery do Foundry. Um modelo de processo descreve estados e transições esperadas. O registro
de mudanças de estado vem de três lugares:
- da própria ontologia: quando um objeto do tipo acompanhado muda a propriedade de estado, por ação ou edição;
- de arquivo CSV ou da API, para processos que vivem em outro sistema (SEI, ERP, prontuário);
- do cenário de demonstração, marcado como simulado.

A descoberta compara o que aconteceu com o que foi definido: estados e transições existentes, minerados
(aconteceram, mas não estão na definição) e sem dados (definidos, mas nunca aconteceram).
Casos que são objetos da ontologia seguem as marcações: quem não vê o objeto não vê o caso, e casos com dado
pessoal só entram com finalidade aberta, com o acesso registrado.
"""

from __future__ import annotations

import csv
import io
import math
import random
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, func, inspect, or_, select
from sqlalchemy import event as sa_event
from sqlalchemy.orm import Session

from ..analysis_models import ProcessEvent, ProcessModel
from ..auth import User
from ..models import Entity, EntityType, Relation
from ..platform_models import ActionType, PersonalDataAccess
from . import security
from .store import upsert_entity, upsert_relation

KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
BRT = timezone(timedelta(hours=-3), "BRT")
MAX_EVENTS = 500_000
MAX_IMPORT_ROWS = 200_000
MAX_CASES_LISTED = 500
ORIGINS = ("importado", "ontologia", "api", "simulado")

ALIASES = {
    "caso": {"processid", "process_id", "processo", "caso", "case", "case_id", "caseid", "id_processo", "id_caso",
             "numero", "numero_processo"},
    "estado": {"state", "estado", "situacao", "status", "atividade", "activity", "etapa", "fase"},
    "quando": {"timestamp", "data", "data_hora", "datahora", "quando", "momento", "time", "date", "em"},
    "ator": {"ator", "usuario", "responsavel", "resource", "actor", "user"},
    "acao": {"acao", "action", "evento"},
    "excluido": {"isdeleted", "is_deleted", "excluido", "removido"},
}


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _hours(delta: timedelta) -> float:
    return delta.total_seconds() / 3600


def _stats(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, math.ceil(0.9 * len(ordered)) - 1)]
    return {"n": len(values), "mediana": round(statistics.median(ordered), 2),
            "media": round(sum(ordered) / len(ordered), 2), "p90": round(p90, 2), "max": round(ordered[-1], 2)}


# --------------------------------------------------------------------------- definição do modelo
def _clean_definition(db: Session, body: dict[str, Any]) -> dict[str, Any]:
    states_in = body.get("estados") or []
    seen: dict[str, dict[str, Any]] = {}
    for s in states_in:
        key = str(s.get("key") or "").strip()[:120]
        if not key:
            raise HTTPException(422, "Todo estado precisa de uma chave.")
        if key in seen:
            raise HTTPException(422, f"Estado repetido: {key}")
        sla = s.get("sla_horas")
        if sla not in (None, ""):
            try:
                sla = float(sla)
            except (TypeError, ValueError):
                raise HTTPException(422, f"Prazo inválido em {key}.") from None
            if sla <= 0:
                raise HTTPException(422, f"Prazo de {key} deve ser positivo.")
        else:
            sla = None
        seen[key] = {"key": key, "label": str(s.get("label") or key)[:120], "sla_horas": sla,
                     "inicial": bool(s.get("inicial")), "final": bool(s.get("final")),
                     "descricao": str(s.get("descricao") or "")[:500]}
    transitions = []
    pairs = set()
    for t in body.get("transicoes") or []:
        a, b = str(t.get("de") or ""), str(t.get("para") or "")
        if a not in seen or b not in seen:
            raise HTTPException(422, f"Transição {a} → {b} usa estado que não está na definição.")
        if a == b or (a, b) in pairs:
            continue
        pairs.add((a, b))
        transitions.append({"de": a, "para": b, "rotulo": str(t.get("rotulo") or "")[:120]})
    type_key = body.get("tipo") or None
    prop = body.get("propriedade_estado") or None
    if type_key:
        et = db.get(EntityType, type_key)
        if et is None:
            raise HTTPException(422, f"Tipo {type_key} não existe.")
        if not prop:
            raise HTTPException(422, "Informe a propriedade que guarda o estado.")
        mark = ((et.properties_schema or {}).get(prop) or {}).get("marking")
        if mark:
            raise HTTPException(422, "A propriedade de estado não pode ter marcação própria.")
    elif prop:
        raise HTTPException(422, "Propriedade de estado só vale com um tipo de objeto.")
    return {"states": list(seen.values()), "transitions": transitions, "type_key": type_key, "state_property": prop}


def create_model(db: Session, user: User, body: dict[str, Any]) -> ProcessModel:
    key = str(body.get("key") or "")
    if not KEY_RE.match(key):
        raise HTTPException(422, "Chave do processo: letras minúsculas, números e _, começando por letra.")
    if db.scalar(select(ProcessModel.id).where(ProcessModel.key == key)):
        raise HTTPException(409, f"Já existe o processo {key}.")
    name = str(body.get("nome") or "").strip()
    if len(name) < 3:
        raise HTTPException(422, "Dê um nome ao processo.")
    d = _clean_definition(db, body)
    m = ProcessModel(key=key, name=name[:160], description=str(body.get("descricao") or "")[:2000],
                     type_key=d["type_key"], state_property=d["state_property"], states=d["states"],
                     transitions=d["transitions"], excluded=[], simulated=bool(body.get("simulado")),
                     created_by=user.username)
    db.add(m)
    db.commit()
    invalidate()
    return m


def update_model(db: Session, m: ProcessModel, body: dict[str, Any]) -> ProcessModel:
    d = _clean_definition(db, body)
    m.name = str(body.get("nome") or m.name)[:160]
    m.description = str(body.get("descricao") if body.get("descricao") is not None else m.description)[:2000]
    m.states, m.transitions = d["states"], d["transitions"]
    m.type_key, m.state_property = d["type_key"], d["state_property"]
    db.commit()
    invalidate()
    return m


def get_model(db: Session, key: str) -> ProcessModel:
    m = db.scalar(select(ProcessModel).where(ProcessModel.key == key))
    if m is None:
        raise HTTPException(404, "Processo não encontrado")
    return m


def model_dict(db: Session, m: ProcessModel) -> dict[str, Any]:
    n_events, n_cases = db.execute(select(func.count(), func.count(func.distinct(ProcessEvent.case_id)))
                                   .where(ProcessEvent.model_id == m.id)).one()
    origins = dict(db.execute(select(ProcessEvent.origin, func.count()).where(ProcessEvent.model_id == m.id)
                              .group_by(ProcessEvent.origin)).all())
    return {"key": m.key, "nome": m.name, "descricao": m.description, "tipo": m.type_key,
            "propriedade_estado": m.state_property, "estados": m.states, "transicoes": m.transitions,
            "excluidos": m.excluded, "simulado": m.simulated, "criado_por": m.created_by,
            "eventos": n_events, "casos": n_cases, "origens": origins,
            "atualizado_em": m.updated_at.isoformat() if m.updated_at else None}


def delete_model(db: Session, m: ProcessModel) -> None:
    db.execute(delete(ProcessEvent).where(ProcessEvent.model_id == m.id))
    db.delete(m)
    db.commit()
    invalidate()


# --------------------------------------------------------------------------- registro vindo da ontologia
_tracked: dict[str, dict[str, list[tuple[int, str]]]] = {}


def invalidate() -> None:
    _tracked.clear()


def _bind_key(session: Session) -> str:
    bind = session.get_bind()
    return str(getattr(bind, "url", None) or bind.engine.url)


def _tracked_for(session: Session) -> dict[str, list[tuple[int, str]]]:
    key = _bind_key(session)
    if key not in _tracked:
        out: dict[str, list[tuple[int, str]]] = defaultdict(list)
        # Banco antigo, ainda sem a tabela: nada a acompanhar. Consultar e falhar abortaria a transação.
        if not inspect(session.connection()).has_table(ProcessModel.__tablename__):
            return {}
        with session.no_autoflush:
            for mid, tk, prop in session.execute(select(ProcessModel.id, ProcessModel.type_key,
                                                        ProcessModel.state_property)
                                                 .where(ProcessModel.type_key.is_not(None),
                                                        ProcessModel.state_property.is_not(None))):
                out[tk].append((mid, prop))
        _tracked[key] = dict(out)
    return _tracked[key]


def _capture(session: Session, flush_context, instances) -> None:  # noqa: ARG001 - assinatura do SQLAlchemy
    if session.info.get("sem_rastreio"):
        return
    candidates = [o for o in list(session.new) + list(session.dirty) if isinstance(o, Entity)]
    if not candidates:
        return
    tracked = _tracked_for(session)
    if not tracked:
        return
    now = _now()
    with session.no_autoflush:
        for obj in candidates:
            if obj.type_key not in tracked:
                continue
            if obj not in session.new and not inspect(obj).attrs.properties.history.has_changes():
                continue
            props = obj.properties or {}
            for mid, prop in tracked[obj.type_key]:
                new = props.get(prop)
                if new in (None, ""):
                    continue
                new = str(new)[:120]
                last = session.scalar(select(ProcessEvent.state).where(ProcessEvent.model_id == mid,
                                                                       ProcessEvent.case_id == obj.id)
                                      .order_by(ProcessEvent.at.desc(), ProcessEvent.id.desc()).limit(1))
                if last == new:
                    continue
                session.add(ProcessEvent(model_id=mid, case_id=obj.id, state=new, at=now,
                                         actor=str(session.info.get("actor") or "")[:120],
                                         action=str(session.info.get("acao") or "")[:120], origin="ontologia"))


def install() -> None:
    if not sa_event.contains(Session, "before_flush", _capture):
        sa_event.listen(Session, "before_flush", _capture)


# --------------------------------------------------------------------------- importação
def _parse_when(raw: str) -> datetime:
    raw = raw.strip()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$", raw)
    if m:
        d, mo, y, h, mi, s = m.groups()
        dt = datetime(int(y), int(mo), int(d), int(h or 0), int(mi or 0), int(s or 0))
    else:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=BRT)).astimezone(UTC)


def ingest(db: Session, m: ProcessModel, rows: list[dict[str, Any]], origin: str) -> dict[str, Any]:
    """Grava eventos já mapeados para caso, estado, quando, ator e ação. Ignora repetidos."""
    if origin not in ORIGINS:
        raise HTTPException(422, "Origem inválida.")
    existing = {(c, s, _aware(a).isoformat()) for c, s, a in db.execute(
        select(ProcessEvent.case_id, ProcessEvent.state, ProcessEvent.at).where(ProcessEvent.model_id == m.id))}
    added, skipped, errors, deleted = 0, 0, [], 0
    cases = set()
    for i, row in enumerate(rows, start=1):
        try:
            case = str(row.get("caso") or "").strip()[:160]
            state = str(row.get("estado") or "").strip()[:120]
            if not case or not state:
                raise ValueError("caso e estado são obrigatórios")
            when = row.get("quando")
            at = _aware(when) if isinstance(when, datetime) else _parse_when(str(when or ""))
        except (ValueError, TypeError) as exc:
            skipped += 1
            if len(errors) < 20:
                errors.append({"linha": i, "erro": str(exc)[:200]})
            continue
        flag = str(row.get("excluido") or "").strip().lower()
        if flag in {"1", "true", "sim", "s", "yes"}:
            deleted += db.execute(delete(ProcessEvent).where(ProcessEvent.model_id == m.id,
                                                             ProcessEvent.case_id == case,
                                                             ProcessEvent.state == state,
                                                             ProcessEvent.at == at)).rowcount or 0
            existing.discard((case, state, at.isoformat()))
            continue
        k = (case, state, at.isoformat())
        if k in existing:
            skipped += 1
            continue
        existing.add(k)
        db.add(ProcessEvent(model_id=m.id, case_id=case, state=state, at=at,
                            actor=str(row.get("ator") or "")[:120], action=str(row.get("acao") or "")[:120],
                            origin=origin))
        added += 1
        cases.add(case)
    db.commit()
    return {"importados": added, "ignorados": skipped, "removidos": deleted, "casos": len(cases), "erros": errors}


def import_csv(db: Session, m: ProcessModel, text: str) -> dict[str, Any]:
    text = text.lstrip("﻿")
    first = text.split("\n", 1)[0]
    delim = ";" if first.count(";") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    mapping: dict[str, str] = {}
    for h in reader.fieldnames or []:
        plain = _plain(h)
        for canon, names in ALIASES.items():
            if plain in names and canon not in mapping.values():
                mapping[h] = canon
    missing = {"caso", "estado", "quando"} - set(mapping.values())
    if missing:
        raise HTTPException(422, f"Faltam colunas: {', '.join(sorted(missing))}. Use, por exemplo, "
                                 "processo;estado;data_hora (aceitamos também processId, state, timestamp).")
    rows = []
    for n, row in enumerate(reader):
        if n >= MAX_IMPORT_ROWS:
            raise HTTPException(413, f"Envie até {MAX_IMPORT_ROWS} linhas por arquivo.")
        rows.append({canon: row.get(h) for h, canon in mapping.items()})
    out = ingest(db, m, rows, "importado")
    out["colunas"] = mapping
    return out


# --------------------------------------------------------------------------- casos visíveis
@dataclass
class Trace:
    case: str
    steps: list[tuple[str, datetime, str, str]] = field(default_factory=list)  # estado, quando, ator, ação

    @property
    def states(self) -> tuple[str, ...]:
        return tuple(s[0] for s in self.steps)

    @property
    def transitions(self) -> list[tuple[str, str]]:
        st = self.states
        return list(zip(st, st[1:], strict=False))


def load_traces(db: Session, user: User, m: ProcessModel, *, desde: str | None = None,
                ate: str | None = None) -> tuple[list[Trace], dict[str, int]]:
    q = select(ProcessEvent.case_id, ProcessEvent.state, ProcessEvent.at, ProcessEvent.actor, ProcessEvent.action) \
        .where(ProcessEvent.model_id == m.id)
    if desde:
        q = q.where(ProcessEvent.at >= _parse_when(desde))
    if ate:
        q = q.where(ProcessEvent.at <= _parse_when(ate))
    rows = db.execute(q.order_by(ProcessEvent.case_id, ProcessEvent.at, ProcessEvent.id).limit(MAX_EVENTS + 1)).all()
    if len(rows) > MAX_EVENTS:
        raise HTTPException(413, f"O processo tem mais de {MAX_EVENTS} eventos no período; filtre por datas.")
    excluded_states = {e[2:] for e in m.excluded or [] if e.startswith("s:")}
    by_case: dict[str, list[tuple[str, datetime, str, str]]] = defaultdict(list)
    for case, state, at, actor, action in rows:
        if state in excluded_states:
            continue
        by_case[case].append((state, _aware(at), actor, action))
    # Visibilidade: casos que são objetos da ontologia seguem as marcações do objeto.
    info = {"ocultos": 0, "protegidos": 0}
    cat = security.catalog(db)
    clr = security.clearance(db, user)
    active = security.active_checkpoints(db, user.username)
    ids = list(by_case)
    logged = []
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        for eid, markings in db.execute(select(Entity.id, Entity.markings).where(Entity.id.in_(chunk))):
            markings = markings or []
            if not clr.can_see(markings, cat):
                by_case.pop(eid, None)
                info["ocultos"] += 1
                continue
            needed = security.checkpoint_markings(markings, cat)
            if any(x not in active for x in needed):
                by_case.pop(eid, None)
                info["protegidos"] += 1
                continue
            logged += [PersonalDataAccess(username=user.username, entity_id=eid, checkpoint_id=active[x].id,
                                          action="processo", detail=m.key) for x in needed]
    if logged:
        db.add_all(logged)
        db.commit()
    traces = []
    for case, steps in by_case.items():
        collapsed: list[tuple[str, datetime, str, str]] = []
        for s in steps:
            if collapsed and collapsed[-1][0] == s[0]:
                continue
            collapsed.append(s)
        if collapsed:
            traces.append(Trace(case, collapsed))
    return traces, info


def _conforms(t: Trace, states: set[str], transitions: set[tuple[str, str]]) -> bool:
    if not states:
        return True
    if any(s not in states for s in t.states):
        return False
    return not transitions or all(tr in transitions for tr in t.transitions)


def _base(db: Session, user: User, m: ProcessModel, params: dict[str, Any]):
    traces, info = load_traces(db, user, m, desde=params.get("desde"), ate=params.get("ate"))
    defined = {s["key"]: s for s in m.states or []}
    defined_t = {(t["de"], t["para"]) for t in m.transitions or []}
    conform = {t.case: _conforms(t, set(defined), defined_t) for t in traces}
    mode = params.get("modo") or "definicao"
    if mode not in ("definicao", "mineracao"):
        raise HTTPException(422, "Modo deve ser definicao ou mineracao.")
    include = mode == "mineracao" or bool(params.get("incluir_desvios"))
    used = [t for t in traces if include or conform[t.case]]
    return traces, used, info, defined, defined_t, conform, mode


def _finals(defined: dict[str, dict]) -> set[str]:
    return {k for k, s in defined.items() if s.get("final")}


# --------------------------------------------------------------------------- análise
def analyze(db: Session, user: User, m: ProcessModel, params: dict[str, Any]) -> dict[str, Any]:
    traces, used, info, defined, defined_t, conform, mode = _base(db, user, m, params)
    now = _now()
    finals = _finals(defined)
    excluded_t = {tuple(e[2:].split(">", 1)) for e in m.excluded or [] if e.startswith("t:")}
    visits: Counter[str] = Counter()
    cases_in: dict[str, set[str]] = defaultdict(set)
    durations: dict[str, list[float]] = defaultdict(list)
    current: Counter[str] = Counter()
    current_dur: dict[str, list[float]] = defaultdict(list)
    t_count: Counter[tuple[str, str]] = Counter()
    t_cases: dict[tuple[str, str], set[str]] = defaultdict(set)
    t_dur: dict[tuple[str, str], list[float]] = defaultdict(list)
    t_last: Counter[tuple[str, str]] = Counter()
    sla_hist: Counter[str] = Counter()
    alerts = []
    for t in used:
        for i, (state, at, _, _) in enumerate(t.steps):
            visits[state] += 1
            cases_in[state].add(t.case)
            sla = (defined.get(state) or {}).get("sla_horas")
            if i + 1 < len(t.steps):
                nxt = t.steps[i + 1]
                h = _hours(nxt[1] - at)
                durations[state].append(h)
                pair = (state, nxt[0])
                t_count[pair] += 1
                t_cases[pair].add(t.case)
                t_dur[pair].append(h)
                if sla and h > sla:
                    sla_hist[state] += 1
            else:
                current[state] += 1
                if state not in finals:
                    h = _hours(now - at)
                    current_dur[state].append(h)
                    if sla and h > sla:
                        alerts.append({"caso": t.case, "estado": state, "horas": round(h, 1), "sla_horas": sla})
        if len(t.steps) >= 2:
            t_last[(t.steps[-2][0], t.steps[-1][0])] += 1
    # Filtro de transições por frequência acumulada (só para as mineradas).
    pct = max(1.0, min(100.0, float(params.get("percentual") or 100)))
    total_t = sum(t_count.values()) or 1
    visible_t: set[tuple[str, str]] = set()
    cum = 0
    for pair, n in t_count.most_common():
        if pair in defined_t or cum < pct / 100 * total_t:
            visible_t.add(pair)
        cum += n
    hidden_mined = 0
    edges = []
    pairs = (set(t_count) | defined_t) if mode == "mineracao" else set(defined_t)
    for pair in pairs:
        if pair in excluded_t:
            continue
        status = "existente" if pair in defined_t and t_count[pair] else "sem_dados" if pair in defined_t \
            else "minerado"
        if status == "minerado" and pair not in visible_t:
            hidden_mined += 1
            continue
        d = _stats(t_dur.get(pair, []))
        edges.append({"de": pair[0], "para": pair[1], "status": status, "n": t_count[pair],
                      "casos": len(t_cases.get(pair, ())), "ultima": t_last[pair],
                      "mediana_horas": d["mediana"] if d else None,
                      "rotulo": next((x.get("rotulo", "") for x in m.transitions or []
                                      if (x["de"], x["para"]) == pair), "")})
    incident = {e["de"] for e in edges} | {e["para"] for e in edges}
    node_keys = list(defined) if mode == "definicao" else list(dict.fromkeys([*defined, *visits]))
    nodes = []
    for k in node_keys:
        if k not in defined and k not in incident and not any(t.states == (k,) for t in used):
            continue
        spec = defined.get(k) or {}
        status = "existente" if k in defined and visits[k] else "sem_dados" if k in defined else "minerado"
        hist = _stats(durations.get(k, []))
        cur = _stats(current_dur.get(k, []))
        nodes.append({"key": k, "label": spec.get("label") or k, "status": status, "inicial": spec.get("inicial", False),
                      "final": spec.get("final", False), "sla_horas": spec.get("sla_horas"),
                      "visitas": visits[k], "casos": len(cases_in.get(k, ())), "atuais": current[k],
                      "duracao": hist, "duracao_atual": cur, "sla_violados_hist": sla_hist[k],
                      "sla_violados_agora": sum(1 for a in alerts if a["estado"] == k)})
    _layout(nodes, edges, used)
    # Caminhos.
    variants: Counter[tuple[str, ...]] = Counter(t.states for t in used)
    cycle: dict[tuple[str, ...], list[float]] = defaultdict(list)
    for t in used:
        cycle[t.states].append(_hours(t.steps[-1][1] - t.steps[0][1]))
    n_used = len(used) or 1
    paths = [{"estados": list(p), "n": n, "pct": round(100 * n / n_used, 1),
              "conforme": _conforms(Trace("", [(s, now, "", "") for s in p]), set(defined), defined_t),
              "concluido": p[-1] in finals, "mediana_dias": round(statistics.median(cycle[p]) / 24, 1)}
             for p, n in variants.most_common(30)]
    # Duração total dos casos.
    done = [(t, _hours(t.steps[-1][1] - t.steps[0][1]) / 24) for t in used if t.states[-1] in finals]
    open_ = [(t, _hours(now - t.steps[0][1]) / 24) for t in used if t.states[-1] not in finals]
    histogram = _duration_buckets([d for _, d in done], [d for _, d in open_])
    alerts.sort(key=lambda a: -a["horas"] / a["sla_horas"])
    return {
        "processo": m.key, "modo": mode, "percentual": pct,
        "resumo": {"casos": len(used), "casos_no_registro": len(traces),
                   "desvios": sum(1 for v in conform.values() if not v),
                   "desvios_incluidos": mode == "mineracao" or bool(params.get("incluir_desvios")),
                   "concluidos": len(done), "abertos": len(open_),
                   "ciclo_mediano_dias": round(statistics.median([d for _, d in done]), 1) if done else None,
                   "sla_violados_agora": len(alerts), "transicoes_mineradas_ocultas": hidden_mined,
                   "ocultos_por_marcacao": info["ocultos"], "protegidos": info["protegidos"],
                   "eventos": sum(len(t.steps) for t in used)},
        "estados": nodes, "transicoes": edges, "caminhos": paths, "duracoes": histogram,
        "alertas_sla": alerts[:50], "excluidos": m.excluded or [],
    }


def _layout(nodes: list[dict], edges: list[dict], traces: list[Trace]) -> None:
    """Colunas da esquerda para a direita pela menor distância a partir dos estados iniciais."""
    keys = [n["key"] for n in nodes]
    starts = [n["key"] for n in nodes if n["inicial"]]
    if not starts:
        firsts = Counter(t.states[0] for t in traces if t.states[0] in keys)
        starts = [firsts.most_common(1)[0][0]] if firsts else keys[:1]
    adj: dict[str, list[str]] = defaultdict(list)
    for e in sorted(edges, key=lambda e: -e["n"]):
        adj[e["de"]].append(e["para"])
    col = {s: 0 for s in starts}
    queue = list(starts)
    while queue:
        cur = queue.pop(0)
        for nxt in adj[cur]:
            if nxt not in col:
                col[nxt] = col[cur] + 1
                queue.append(nxt)
    last = max(col.values(), default=0) + 1
    rows: Counter[int] = Counter()
    for n in sorted(nodes, key=lambda n: (col.get(n["key"], last), n["status"] == "minerado", -n["visitas"])):
        n["coluna"] = col.get(n["key"], last)
        n["linha"] = rows[n["coluna"]]
        rows[n["coluna"]] += 1


def _duration_buckets(done: list[float], open_: list[float]) -> dict[str, Any]:
    values = done + open_
    if not values:
        return {"faixas": [], "unidade": "dias"}
    hi = max(values)
    raw = max(hi, 1) / 12
    mag = 10 ** math.floor(math.log10(raw))
    step = next(x * mag for x in (1, 2, 2.5, 5, 10) if raw <= x * mag)
    count = max(1, math.floor(hi / step) + 1)
    out = [{"inicio": round(i * step, 4), "fim": round((i + 1) * step, 4), "concluidos": 0, "abertos": 0}
           for i in range(count)]
    for d in done:
        out[min(count - 1, int(d // step))]["concluidos"] += 1
    for d in open_:
        out[min(count - 1, int(d // step))]["abertos"] += 1
    return {"faixas": out, "unidade": "dias"}


# --------------------------------------------------------------------------- seleção de casos
def cases(db: Session, user: User, m: ProcessModel, params: dict[str, Any]) -> dict[str, Any]:
    traces, used, _, defined, defined_t, conform, _ = _base(db, user, m, params)
    sel = params.get("selecao") or {}
    now = _now()
    finals = _finals(defined)
    out = used
    if sel.get("estado"):
        s = sel["estado"]
        out = [t for t in out if (t.states[-1] == s if sel.get("modo") == "atual" else s in t.states)]
    if sel.get("transicao"):
        a, b = sel["transicao"]
        if sel.get("modo") == "ultima":
            out = [t for t in out if len(t.steps) >= 2 and (t.steps[-2][0], t.steps[-1][0]) == (a, b)]
        else:
            out = [t for t in out if (a, b) in t.transitions]
    if sel.get("caminho"):
        path = tuple(sel["caminho"])
        out = [t for t in out if t.states == path]
    if sel.get("duracao"):
        lo, hi = sel["duracao"]

        def cycle(t: Trace) -> float:
            end = t.steps[-1][1] if t.states[-1] in finals else now
            return _hours(end - t.steps[0][1]) / 24

        out = [t for t in out if lo <= cycle(t) < hi]
    if sel.get("sla"):
        out = [t for t in out if t.states[-1] not in finals
               and (defined.get(t.states[-1]) or {}).get("sla_horas")
               and _hours(now - t.steps[-1][1]) > defined[t.states[-1]]["sla_horas"]]
    ids = [t.case for t in out]
    entities = {e.id: e for start in range(0, len(ids), 500)
                for e in db.scalars(select(Entity).where(Entity.id.in_(ids[start:start + 500])))}
    present = security.presenter(db, user)
    rows = []
    for t in sorted(out, key=lambda t: t.steps[-1][1], reverse=True)[:int(params.get("limite") or MAX_CASES_LISTED)]:
        state, at = t.steps[-1][0], t.steps[-1][1]
        sla = (defined.get(state) or {}).get("sla_horas")
        in_state = _hours(now - at) if state not in finals else None
        e = entities.get(t.case)
        name = present(e, {"name": e.name})["name"] if e is not None else t.case
        end = at if state in finals else now
        rows.append({"caso": t.case, "nome": name, "objeto": e is not None, "estado": state,
                     "estado_rotulo": (defined.get(state) or {}).get("label", state), "desde": at.isoformat(),
                     "horas_no_estado": round(in_state, 1) if in_state is not None else None,
                     "ciclo_dias": round(_hours(end - t.steps[0][1]) / 24, 1), "passos": len(t.steps),
                     "conforme": conform[t.case], "concluido": state in finals,
                     "sla_violado": bool(sla and in_state is not None and in_state > sla)})
    present.flush()
    return {"total": len(out), "casos": rows, "objetos": sum(1 for i in ids if i in entities),
            "ids_objetos": [i for i in ids if i in entities][:MAX_CASES_LISTED * 20], "tipo": m.type_key}


def case_timeline(db: Session, user: User, m: ProcessModel, case_id: str) -> dict[str, Any]:
    e = db.get(Entity, case_id)
    if e is not None:
        security.guard_entity(db, user, e, "ler", f"processo {m.key}")
    rows = db.execute(select(ProcessEvent).where(ProcessEvent.model_id == m.id, ProcessEvent.case_id == case_id)
                      .order_by(ProcessEvent.at, ProcessEvent.id)).scalars().all()
    if not rows:
        raise HTTPException(404, "Caso sem eventos neste processo")
    defined = {s["key"]: s for s in m.states or []}
    out = []
    for i, ev in enumerate(rows):
        at = _aware(ev.at)
        nxt = _aware(rows[i + 1].at) if i + 1 < len(rows) else None
        h = _hours((nxt or _now()) - at)
        sla = (defined.get(ev.state) or {}).get("sla_horas")
        out.append({"estado": ev.state, "rotulo": (defined.get(ev.state) or {}).get("label", ev.state),
                    "em": at.isoformat(), "ator": ev.actor, "acao": ev.action, "origem": ev.origin,
                    "horas": round(h, 1), "em_andamento": nxt is None and not (defined.get(ev.state) or {}).get("final"),
                    "sla_horas": sla, "sla_violado": bool(sla and h > sla), "definido": ev.state in defined})
    return {"caso": case_id, "nome": e.name if e is not None else case_id, "eventos": out}


# --------------------------------------------------------------------------- incorporar e excluir
def accept(db: Session, m: ProcessModel, states: list[str], transitions: list[list[str]]) -> ProcessModel:
    have = {s["key"] for s in m.states or []}
    new_states = list(m.states or [])
    for s in states:
        s = str(s)[:120]
        if s and s not in have:
            new_states.append({"key": s, "label": s.replace("_", " ").capitalize(), "sla_horas": None,
                               "inicial": False, "final": False, "descricao": "Incorporado pela mineração."})
            have.add(s)
    new_t = list(m.transitions or [])
    pairs = {(t["de"], t["para"]) for t in new_t}
    for pair in transitions:
        a, b = str(pair[0]), str(pair[1])
        if a not in have or b not in have:
            raise HTTPException(422, f"Incorpore antes os estados de {a} → {b}.")
        if (a, b) not in pairs and a != b:
            new_t.append({"de": a, "para": b, "rotulo": ""})
            pairs.add((a, b))
    m.states, m.transitions = new_states, new_t
    m.excluded = [e for e in m.excluded or [] if e[2:] not in set(states)
                  and e[2:] not in {f"{a}>{b}" for a, b in transitions}]
    db.commit()
    return m


def exclude(db: Session, m: ProcessModel, elements: list[str], on: bool) -> ProcessModel:
    for e in elements:
        if not re.match(r"^(s:.+|t:.+>.+)$", e):
            raise HTTPException(422, f"Elemento inválido: {e}. Use s:estado ou t:origem>destino.")
    current = set(m.excluded or [])
    m.excluded = sorted(current | set(elements)) if on else sorted(current - set(elements))
    db.commit()
    return m


# --------------------------------------------------------------------------- demonstração: Lei 14.133
DEMO_KEY = "contratacoes_14133"
DEMO_SOURCE = "simulado:processos"
DEMO_STATES = [
    ("demanda", "Documento de formalização da demanda", None, True, False, 3,
     "Fase preparatória, Lei 14.133, art. 18, I e § 1º."),
    ("etp", "Estudo técnico preliminar", 30 * 24, False, False, 10, "Art. 18, I, e § 1º; art. 6º, XX."),
    ("termo_referencia", "Termo de referência", None, False, False, 7, "Art. 6º, XXIII, e art. 40."),
    ("pesquisa_precos", "Pesquisa de preços", 20 * 24, False, False, 8, "Art. 23; IN SEGES/ME nº 65/2021."),
    ("parecer_juridico", "Parecer jurídico", 15 * 24, False, False, 12, "Controle prévio de legalidade, art. 53."),
    ("edital_publicado", "Edital publicado no PNCP", None, False, False, 11, "Art. 54; prazos do art. 55."),
    ("sessao_publica", "Sessão pública", None, False, False, 1, "Apresentação de propostas e lances, art. 56."),
    ("habilitacao", "Habilitação", 10 * 24, False, False, 4, "Art. 62 e seguintes."),
    ("homologado", "Homologado", None, False, False, 5, "Art. 71, IV."),
    ("contrato_assinado", "Contrato assinado", None, False, True, 0, "Art. 89 e seguintes."),
    ("deserto", "Licitação deserta", None, False, False, 4, "Nenhum interessado; republicação ou contratação "
                                                             "direta, art. 75, III."),
    ("revogado", "Revogado", None, False, True, 0, "Revogação por interesse público, art. 71, II."),
]
DEMO_HAPPY = ["demanda", "etp", "termo_referencia", "pesquisa_precos", "parecer_juridico", "edital_publicado",
              "sessao_publica", "habilitacao", "homologado", "contrato_assinado"]
DEMO_TRANSITIONS = list(zip(DEMO_HAPPY, DEMO_HAPPY[1:], strict=False)) + [
    ("parecer_juridico", "termo_referencia"),  # diligência: o parecer devolve para ajustes
    ("sessao_publica", "deserto"), ("deserto", "edital_publicado"),
    ("parecer_juridico", "revogado"), ("habilitacao", "revogado"),
]
DEMO_UNITS = [("saude", "Secretaria de Saúde"), ("educacao", "Secretaria de Educação"),
              ("obras", "Secretaria de Obras e Serviços Públicos"), ("administracao", "Secretaria de Administração"),
              ("assistencia", "Secretaria de Assistência Social"), ("meio_ambiente", "Secretaria do Verde e Meio Ambiente")]
DEMO_OBJECTS = ["Aquisição de medicamentos da atenção básica", "Merenda escolar: gêneros alimentícios",
                "Manutenção de vias e tapa-buraco", "Locação de equipamentos de informática",
                "Serviço de limpeza predial", "Material de expediente", "Transporte escolar",
                "Reforma de unidade básica de saúde", "Poda e remoção de árvores", "Combustível para a frota",
                "Uniformes escolares", "Licença de software de gestão", "Cestas básicas para assistência",
                "Equipamentos de proteção individual", "Iluminação pública em LED"]
DEMO_MODALITIES = ["Pregão eletrônico", "Pregão eletrônico", "Pregão eletrônico", "Concorrência", "Dispensa eletrônica"]


def _demo_types(db: Session) -> None:
    if db.get(EntityType, "processo_contratacao") is None:
        db.add(EntityType(key="processo_contratacao", label="Processo de contratação", icon="file-text",
                          color="#0e7490",
                          description="Processo administrativo de contratação pela Lei 14.133/2021.",
                          properties_schema={
                              "numero": {"type": "string", "label": "Número do processo", "required": True},
                              "objeto": {"type": "string", "label": "Objeto"},
                              "modalidade": {"type": "string", "label": "Modalidade"},
                              "unidade": {"type": "string", "label": "Unidade demandante"},
                              "valor_estimado": {"type": "number", "label": "Valor estimado (R$)"},
                              "situacao": {"type": "string", "label": "Situação"},
                              "aberto_em": {"type": "date", "label": "Aberto em"},
                          }))
    if db.get(EntityType, "unidade_demandante") is None:
        db.add(EntityType(key="unidade_demandante", label="Unidade demandante", icon="building",
                          color="#475569", description="Secretaria ou setor que pede a contratação.",
                          properties_schema={"esfera": {"type": "string", "label": "Esfera"}}))
    if db.get(ActionType, "avancar_contratacao") is None:
        db.add(ActionType(
            key="avancar_contratacao", label="Avançar processo de contratação", target_type="processo_contratacao",
            description="Registra a nova situação do processo. A mudança entra no registro do processo.",
            parameters=[
                {"key": "objeto", "label": "Processo", "type": "object", "object_type": "processo_contratacao",
                 "required": True},
                {"key": "situacao", "label": "Nova situação", "type": "enum", "required": True,
                 "options": [s[0] for s in DEMO_STATES] + ["impugnado"]},
            ],
            criteria=[{"kind": "role", "role": "analyst", "message": "Somente analistas avançam processos."}],
            rules=[{"op": "modify_object", "target": "{objeto}", "properties": {"situacao": "{situacao}"}}],
            requires_justification=False, created_by="system"))
    db.flush()


def demo(db: Session, user: User, n_cases: int = 300, seed: int = 14133) -> dict[str, Any]:
    existing = db.scalar(select(ProcessModel).where(ProcessModel.key == DEMO_KEY))
    if existing is not None:
        return {"criado": False, "processo": model_dict(db, existing)}
    rng = random.Random(seed)
    _demo_types(db)
    now = _now().replace(minute=0, second=0, microsecond=0)
    db.info["sem_rastreio"] = True
    try:
        for key, label in DEMO_UNITS:
            upsert_entity(db, f"unidade_demandante:demo-{key}", "unidade_demandante", label,
                          properties={"esfera": "municipal"}, source=DEMO_SOURCE,
                          description="Unidade fictícia do cenário de demonstração.")
        m = ProcessModel(
            key=DEMO_KEY, name="Contratações pela Lei 14.133 (simulado)",
            description="Fluxo de uma contratação pública, da demanda ao contrato. Dados simulados para "
                        "demonstração; prazos internos de referência, não legais.",
            type_key="processo_contratacao", state_property="situacao",
            states=[{"key": k, "label": lb, "sla_horas": sla, "inicial": ini, "final": fin, "descricao": desc}
                    for k, lb, sla, ini, fin, _, desc in DEMO_STATES],
            transitions=[{"de": a, "para": b, "rotulo": "Diligência" if (a, b) == ("parecer_juridico",
                                                                                 "termo_referencia") else ""}
                         for a, b in DEMO_TRANSITIONS],
            excluded=[], simulated=True, created_by=user.username)
        db.add(m)
        db.flush()
        mean_days = {k: d for k, _, _, _, _, d, _ in DEMO_STATES}
        events = []
        for i in range(n_cases):
            unit_key, unit_label = DEMO_UNITS[rng.randrange(len(DEMO_UNITS))]
            start = now - timedelta(days=rng.uniform(5, 330), hours=rng.randrange(8, 17))
            path: list[str] = []
            state = "demanda"
            while True:
                path.append(state)
                if state in ("contrato_assinado", "revogado") or len(path) > 30:
                    break
                r = rng.random()
                if state == "etp" and r < 0.025:
                    nxt = "redistribuido"
                elif state == "redistribuido":
                    nxt = "termo_referencia"
                elif state == "parecer_juridico" and r < 0.18 and path.count("parecer_juridico") < 3:
                    nxt = "termo_referencia"
                elif state == "parecer_juridico" and r < 0.21:
                    nxt = "revogado"
                elif state == "edital_publicado" and r < 0.06 and "impugnado" not in path:
                    nxt = "impugnado"
                elif state == "impugnado":
                    nxt = "edital_publicado"
                elif state == "sessao_publica" and r < 0.09 and path.count("deserto") < 2:
                    nxt = "deserto"
                elif state == "deserto":
                    nxt = "edital_publicado"
                elif state == "habilitacao" and r < 0.03:
                    nxt = "revogado"
                else:
                    nxt = DEMO_HAPPY[DEMO_HAPPY.index(state) + 1]
                state = nxt
            at = start
            timeline = []
            for s in path:
                timeline.append((s, at))
                base = mean_days.get(s, 3) or 1
                if s == "parecer_juridico" and unit_key == "obras":
                    base *= 2.2  # gargalo: processos de obras demoram mais na análise jurídica
                at = at + timedelta(hours=max(2.0, rng.lognormvariate(math.log(base * 24), 0.55)))
            timeline = [(s, t) for s, t in timeline if t <= now]
            if not timeline:
                continue
            number = f"{1000 + i:04d}/2026"
            obj = DEMO_OBJECTS[rng.randrange(len(DEMO_OBJECTS))]
            eid = f"processo_contratacao:demo-{1000 + i}"
            upsert_entity(db, eid, "processo_contratacao", f"Processo {number}: {obj}",
                          properties={"numero": number, "objeto": obj,
                                      "modalidade": DEMO_MODALITIES[rng.randrange(len(DEMO_MODALITIES))],
                                      "unidade": unit_label, "valor_estimado": round(rng.lognormvariate(12, 1.1), 2),
                                      "situacao": timeline[-1][0], "aberto_em": timeline[0][1].date().isoformat()},
                          source=DEMO_SOURCE, description="Processo fictício do cenário de demonstração.")
            upsert_relation(db, eid, f"unidade_demandante:demo-{unit_key}", "demandado_por", source=DEMO_SOURCE)
            for s, t in timeline:
                events.append(ProcessEvent(model_id=m.id, case_id=eid, state=s, at=t, origin="simulado",
                                           actor=f"servidor.{unit_key}", action=""))
        db.add_all(events)
        db.commit()
    finally:
        db.info.pop("sem_rastreio", None)
    invalidate()
    return {"criado": True, "processo": model_dict(db, m)}


def reset_demo(db: Session) -> dict[str, Any]:
    m = db.scalar(select(ProcessModel).where(ProcessModel.key == DEMO_KEY))
    removed = 0
    if m is not None:
        delete_model(db, m)
    ids = list(db.scalars(select(Entity.id).where(Entity.source == DEMO_SOURCE)))
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        db.execute(delete(Relation).where(or_(Relation.source_id.in_(chunk), Relation.target_id.in_(chunk))))
        removed += db.execute(delete(Entity).where(Entity.id.in_(chunk))).rowcount or 0
    db.commit()
    invalidate()
    return {"removidos": removed}
