"""Rotas: IA (copiloto e agentes), Data Hub, analytics, cenários, riscos, governança e automações."""

import json
import logging
import time
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import POLICIES, ROLES, User, current_user, require
from ..config import get_settings
from ..connectors import CONNECTORS, DEFAULT_PIPELINE
from ..db import SessionLocal, get_db
from ..models import Agent, AuditLog, Entity, Indicator, IngestionRun, Observation, Scenario, SourceRecord
from ..services import agents as agents_svc
from ..services import ai_governance, analytics, copilot, incidents, ingest, llm, risk, scenarios
from ..services.provenance import describe, iso
from ..services.risk import RiskParams

router = APIRouter(prefix="/api")


# --------------------------------------------------------------------------- IA: copiloto
class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    indicator: str | None = Field(None, max_length=80)
    entity: str = Field("pais:BR", max_length=160)
    case_id: int | None = None
    history: list[dict[str, str]] = []
    model: str | None = None


@router.get("/ai/status")
def ai_status(_: User = Depends(current_user)):
    return llm.status()


@router.post("/ai/chat")
def ai_chat(body: ChatIn, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    """Server-Sent Events: `refs` (fontes usadas), `token` (texto incremental), `error`, `done`."""
    if body.case_id is not None:
        item = incidents.find(db, body.case_id, user)
        stream, refs = copilot.case_answer(db, item, body.question, body.model)
    else:
        stream, refs = copilot.answer_stream(db, body.question, body.history, body.model,
                                              indicator=body.indicator, entity=body.entity)

    username = user.username

    def sse():
        started, parts, status, error = time.perf_counter(), [], "ok", ""
        yield f"event: refs\ndata: {json.dumps(refs, ensure_ascii=False)}\n\n"
        try:
            for piece in stream:
                parts.append(piece)
                yield f"event: token\ndata: {json.dumps(piece, ensure_ascii=False)}\n\n"
        except llm.LLMUnavailable as exc:
            status, error = "erro", str(exc)
            msg = (f"{exc}. Instale o Ollama (https://ollama.com) e rode `ollama pull "
                   f"{get_settings().ollama_model}`.")
            yield f"event: error\ndata: {json.dumps(msg, ensure_ascii=False)}\n\n"
        finally:
            # Registro do assistente: pergunta, fontes entregues ao modelo e resposta.
            try:
                with SessionLocal() as log_db:
                    ai_governance.record_simple(
                        log_db, User(username=username), kind="copiloto",
                        agent="Assistente" + (f" · caso {body.case_id}" if body.case_id is not None else ""),
                        model=body.model or get_settings().ollama_model, task=body.question, answer="".join(parts),
                        steps=[{"tool": "contexto", "args": None, "lidos": [], "protegidos": [],
                                "result_preview": "; ".join(f"{r.get('type')}:{r.get('id')}" for r in refs)[:600]}],
                        status=status, error=error, duration_ms=round((time.perf_counter() - started) * 1000, 1))
            except Exception:  # o registro nunca derruba a resposta
                logging.getLogger(__name__).exception("Falha ao registrar a execução do assistente")
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# --------------------------------------------------------------------------- IA: agentes
class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    system_prompt: str
    tools: list[str] = []
    model: str | None = Field(None, max_length=120)


class AgentRunIn(BaseModel):
    task: str = Field(min_length=1)
    max_steps: int = Field(6, ge=1, le=12)


def _agent_dict(a: Agent) -> dict[str, Any]:
    return {"id": a.id, "name": a.name, "description": a.description, "system_prompt": a.system_prompt,
            "tools": a.tools, "model": a.model, "created_by": a.created_by}


@router.get("/agents/tools")
def agent_tools(_: User = Depends(current_user)):
    return [{"name": t.name, "description": t.description, "parameters": t.parameters}
            for t in agents_svc.TOOLS.values()]


@router.get("/agents")
def list_agents(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [_agent_dict(a) for a in db.scalars(select(Agent).order_by(Agent.id))]


def _save_agent(db: Session, agent: Agent, body: AgentIn):
    if not body.name.strip() or not body.system_prompt.strip():
        raise HTTPException(422, "Informe o nome e as instruções do agente.")
    bad = [t for t in body.tools if t not in agents_svc.TOOLS]
    if bad:
        raise HTTPException(400, f"Ferramentas desconhecidas: {bad}")
    for key, value in body.model_dump().items():
        setattr(agent, key, value)
    agent.name = agent.name.strip()
    db.add(agent)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Já existe um agente com esse nome.") from exc
    return _agent_dict(agent)


@router.post("/agents", status_code=201)
def create_agent(body: AgentIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return _save_agent(db, Agent(created_by=user.username), body)


@router.put("/agents/{agent_id}")
def update_agent(agent_id: int, body: AgentIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    a = db.get(Agent, agent_id)
    if a is None:
        raise HTTPException(404, "Agente não encontrado")
    return _save_agent(db, a, body)


@router.delete("/agents/{agent_id}")
def delete_agent(agent_id: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    a = db.get(Agent, agent_id)
    if a:
        db.delete(a)
        db.commit()
    return {"ok": True}


@router.post("/agents/{agent_id}/run")
def run_agent(agent_id: int, body: AgentRunIn, db: Session = Depends(get_db),
              user: User = Depends(require("analyst"))):
    a = db.get(Agent, agent_id)
    if a is None:
        raise HTTPException(404, "Agente não encontrado")
    try:
        return agents_svc.run_agent(db, a, body.task, body.max_steps, user=user)
    except llm.LLMUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


# --------------------------------------------------------------------------- Data Hub
class RunIn(BaseModel):
    params: dict[str, Any] = {}


class PipelineIn(BaseModel):
    connectors: list[str] = []


def _run_dict(r: IngestionRun) -> dict[str, Any]:
    return {"id": r.id, "connector": r.connector, "status": r.status, "params": r.params, "stats": r.stats,
            "message": r.message, "triggered_by": r.triggered_by, "started_at": iso(r.started_at),
            "finished_at": iso(r.finished_at)}


@router.get("/connectors")
def list_connectors(db: Session = Depends(get_db), _: User = Depends(current_user)):
    out = []
    for c in CONNECTORS.values():
        last = db.scalar(select(IngestionRun).where(IngestionRun.connector == c.info.key)
                         .order_by(IngestionRun.id.desc()).limit(1))
        out.append({**c.info.__dict__, **ingest.freshness(db, c.info.key), "last_run": _run_dict(last) if last else None})
    return out


@router.post("/connectors/{key}/run", status_code=202)
def run_connector(key: str, body: RunIn | None = None, db: Session = Depends(get_db),
                  user: User = Depends(require("analyst"))):
    try:
        run = ingest.start_run(db, key, (body.params if body else {}), user.username)
    except KeyError as exc:
        raise HTTPException(404, "Conector desconhecido") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _run_dict(run)


@router.post("/pipelines/run", status_code=202)
def run_pipeline(body: PipelineIn | None = None, db: Session = Depends(get_db),
                 user: User = Depends(require("analyst"))):
    keys = (body.connectors if body and body.connectors else DEFAULT_PIPELINE)
    try:
        runs = ingest.enqueue(db, {key: {} for key in keys}, user.username)
    except (KeyError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return [_run_dict(r) for r in runs]


@router.get("/ingest/runs")
def list_runs(limit: int = Query(50, ge=1, le=500), connector: str | None = None,
              status: Literal["queued", "running", "success", "error"] | None = None,
              before: int | None = Query(None, ge=1), db: Session = Depends(get_db),
              _: User = Depends(current_user)):
    q = select(IngestionRun)
    if connector:
        q = q.where(IngestionRun.connector == connector)
    if status:
        q = q.where(IngestionRun.status == status)
    if before is not None:
        q = q.where(IngestionRun.id < before)
    return [_run_dict(r) for r in db.scalars(q.order_by(IngestionRun.id.desc()).limit(limit))]


@router.get("/ingest/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    r = db.get(IngestionRun, run_id)
    if r is None:
        raise HTTPException(404, "Execução não encontrada")
    return _run_dict(r)


@router.get("/ingest/runs/{run_id}/records")
def run_records(run_id: int, kind: Literal["entity", "event", "observation"] | None = None,
                after: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
                db: Session = Depends(get_db), _: User = Depends(require("viewer"))):
    run = db.get(IngestionRun, run_id)
    if run is None:
        raise HTTPException(404, "Execução não encontrada")
    batch = SourceRecord.run_id == run_id
    counts = dict(db.execute(select(SourceRecord.kind, func.count()).where(batch).group_by(SourceRecord.kind)).all())
    query = select(SourceRecord).where(batch, SourceRecord.id > after)
    if kind:
        query = query.where(SourceRecord.kind == kind)
    records = db.scalars(query.order_by(SourceRecord.id).limit(limit + 1)).all()
    return {
        "counts": counts, "checks": ingest.checks(run, counts),
        "next": records[limit - 1].id if len(records) > limit else None,
        "items": [{**describe(item), "kind": item.kind, "key": item.record_key,
                   "snapshot": item.snapshot, "previous_value": item.previous_value} for item in records[:limit]],
    }


# --------------------------------------------------------------------------- Analytics
class SqlIn(BaseModel):
    sql: str


@router.get("/analytics/summary")
def analytics_summary(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return analytics.summary(db)


@router.get("/analytics/indicators")
def analytics_indicators(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [{"key": i.key, "label": i.label, "unit": i.unit, "source": i.source, "frequency": i.frequency,
             "description": i.description} for i in db.scalars(select(Indicator).order_by(Indicator.key))]


@router.get("/analytics/entities")
def series_entities(indicators: str = Query(max_length=242), db: Session = Depends(get_db),
                    _: User = Depends(require("viewer"))):
    keys = indicators.split(",")
    if not 1 <= len(keys) <= 3 or not all(keys):
        raise HTTPException(422, "Escolha de um a três indicadores.")
    ids = select(Observation.entity_id).where(Observation.indicator.in_(keys)).distinct().subquery()
    rows = db.execute(select(ids.c.entity_id, Entity.name).outerjoin(Entity, Entity.id == ids.c.entity_id)
                      .order_by(Entity.name, ids.c.entity_id))
    return [{"id": key, "name": name or key} for key, name in rows]


@router.get("/analytics/series")
def analytics_series(indicator: str, entity_id: str = "pais:BR", start: str | None = None,
                     db: Session = Depends(get_db), _: User = Depends(current_user)):
    return analytics.series(db, indicator, entity_id, start)


@router.get("/analytics/schema")
def analytics_schema(_: User = Depends(current_user)):
    return {"tables": analytics.SCHEMA_DOC, "examples": [{"title": t, "sql": s} for t, s in analytics.EXAMPLES]}


@router.post("/analytics/sql")
def analytics_sql(body: SqlIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    try:
        return analytics.run_sql(db, body.sql)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # erro de sintaxe do DuckDB etc.
        raise HTTPException(400, str(exc).splitlines()[0]) from exc


# --------------------------------------------------------------------------- Scenario Lab
class ScenarioIn(BaseModel):
    name: str | None = None
    params: dict[str, Any] = {}
    save: bool = True


@router.post("/scenarios/{kind}/run")
def run_scenario(kind: str, body: ScenarioIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    runner = scenarios.RUNNERS.get(kind)
    if runner is None:
        raise HTTPException(404, f"Tipo de cenário desconhecido. Opções: {list(scenarios.RUNNERS)}")
    try:
        result = runner(db, body.params)
    except (TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(422, "Confira os parâmetros do cenário.") from exc
    sid = None
    if body.save:
        sc = Scenario(name=(body.name or f"{kind} {len(body.params)} parâmetros")[:200], kind=kind, params=body.params,
                      result=result, created_by=user.username)
        db.add(sc)
        db.commit()
        sid = sc.id
    return {"id": sid, "kind": kind, "result": result}


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [{"id": s.id, "name": s.name, "kind": s.kind, "params": s.params, "created_by": s.created_by,
             "created_at": iso(s.created_at)}
            for s in db.scalars(select(Scenario).order_by(Scenario.id.desc()).limit(100))]


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    s = db.get(Scenario, scenario_id)
    if s is None:
        raise HTTPException(404, "Cenário não encontrado")
    return {"id": s.id, "name": s.name, "kind": s.kind, "params": s.params, "result": s.result,
            "created_at": iso(s.created_at)}


# --------------------------------------------------------------------------- Riscos
@router.get("/risk/ranking")
def risk_ranking(types: str = "usina,porto,aeroporto", raio_fogo_km: float = 50, limit: int = 50,
                 db: Session = Depends(get_db), _: User = Depends(current_user)):
    return risk.ranking(db, [t for t in types.split(",") if t], RiskParams(raio_fogo_km=raio_fogo_km), limit)


@router.get("/risk/entity/{entity_id}")
def risk_entity(entity_id: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    try:
        return risk.score_one(db, entity_id)
    except KeyError as exc:
        raise HTTPException(404, "Entidade não encontrada") from exc


# --------------------------------------------------------------------------- Governança
@router.get("/auth/config")
def auth_config():
    """Configuração pública de login lida pelo frontend em tempo de execução (sem rebuild)."""
    s = get_settings()
    return {"enabled": s.auth_enabled, "url": s.keycloak_public_url or s.keycloak_url, "realm": s.keycloak_realm,
            "client_id": s.keycloak_client_id, "idp_hint": s.keycloak_idp_hint, "local_maps": s.local_maps}


@router.get("/governance/me")
def me(user: User = Depends(current_user)):
    return {"username": user.username, "roles": user.roles, "email": user.email, "name": user.name,
            "auth_enabled": get_settings().auth_enabled}


@router.get("/governance/policies")
def policies(_: User = Depends(current_user)):
    return {"roles": ROLES, "policies": POLICIES}


@router.get("/governance/audit")
def audit(limit: int = Query(200, le=2000), username: str | None = None, db: Session = Depends(get_db),
          _: User = Depends(require("admin"))):
    q = select(AuditLog)
    if username:
        q = q.where(AuditLog.username == username)
    return [{"id": a.id, "at": a.at.isoformat(), "username": a.username, "roles": a.roles, "method": a.method,
             "path": a.path, "status_code": a.status_code, "duration_ms": a.duration_ms, "client": a.client}
            for a in db.scalars(q.order_by(AuditLog.id.desc()).limit(limit))]


# --------------------------------------------------------------------------- Workflow Studio (Node-RED)
@router.get("/workflows/nodered")
def nodered_status(_: User = Depends(current_user)):
    s = get_settings()
    url = s.nodered_url
    try:
        with httpx.Client(timeout=4) as c:
            flows = c.get(f"{url}/flows", headers={"Node-RED-API-Version": "v2"}).raise_for_status().json()
        nodes = flows.get("flows", flows) if isinstance(flows, dict) else flows
        tabs = [n for n in nodes if n.get("type") == "tab"]
        return {"online": True, "url": s.nodered_public_url, "tabs": [{"id": t["id"], "label": t.get("label")} for t in tabs],
                "nodes": len(nodes)}
    except Exception as exc:
        return {"online": False, "url": s.nodered_public_url, "error": str(exc)}


@router.get("/workflows/schedules")
def schedules(_: User = Depends(current_user)):
    return [{"connector": c.info.key, "name": c.info.name, "schedule_hint": c.info.schedule_hint}
            for c in CONNECTORS.values() if c.run]


@router.post("/workflows/webhook/{name}")
def webhook(name: str, payload: dict[str, Any] | None = None, _: User = Depends(require("analyst"))):
    """Ponto de entrada genérico para automações externas (fica registrado na auditoria)."""
    return {"received": name, "keys": sorted((payload or {}).keys())}
