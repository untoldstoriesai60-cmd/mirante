"""Agent Studio: agentes com ferramentas sobre a base local, orquestrados com LangGraph + Ollama (tool calling).

O grafo do agente é: llm -> (tool_calls?) -> tools -> llm ... -> fim. Se o LangGraph não estiver instalado,
um laço equivalente em Python puro é usado.

IA governada, na linha do que a Palantir documenta para o AIP:
- As ferramentas rodam com as permissões de quem pediu. O modelo só pede a chamada.
- Objetos marcados entram se a habilitação permitir. Controles da LGPD exigem checkpoint ativo de quem pediu;
  sem ele, a IA recebe o objeto sem nome nem propriedades. Cada leitura fica no registro de acesso.
- A IA não altera nada: ela propõe ações, que esperam aprovação de uma pessoa.
- Cada execução grava pergunta, ferramentas, objetos lidos, marcações, modelo e resposta.
"""

import json
import operator
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, TypedDict

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..config import get_settings
from ..models import Agent, Entity, Event, Indicator
from ..platform_models import ActionType, PersonalDataAccess
from . import analytics, graph, llm, risk, scenarios, security
from .search import text_search


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": self.parameters}}


@dataclass
class Ctx:
    """Contexto de uma execução: quem pediu, o que a IA leu e o que propôs."""

    db: Session
    user: User | None = None
    agent: str = ""
    task: str = ""
    kind: str = "agente"
    reads: dict[str, list[str]] = field(default_factory=dict)
    redacted: set[str] = field(default_factory=set)
    proposals: list[int] = field(default_factory=list)
    _cache: dict[str, Any] = field(default_factory=dict)

    @property
    def cat(self):
        if "cat" not in self._cache:
            self._cache["cat"] = security.catalog(self.db)
        return self._cache["cat"]

    @property
    def clearance(self) -> security.Clearance | None:
        if self.user is None:
            return None
        if "clr" not in self._cache:
            self._cache["clr"] = security.clearance(self.db, self.user)
        return self._cache["clr"]

    @property
    def active(self):
        if self.user is None:
            return {}
        if "active" not in self._cache:
            self._cache["active"] = security.active_checkpoints(self.db, self.user.username)
        return self._cache["active"]

    def allowed(self) -> list[str]:
        if self.clearance is None:
            return [""]
        if "allowed" not in self._cache:
            self._cache["allowed"] = security.allowed_keys(self.db, self.clearance)
        return self._cache["allowed"]

    def visible(self, e: Entity | None) -> bool:
        if e is None:
            return False
        if not e.marking_key:
            return True
        return self.clearance is not None and self.clearance.can_see(e.markings or [], self.cat)

    def missing(self, e: Entity) -> list[str]:
        return [m for m in security.checkpoint_markings(e.markings or [], self.cat) if m not in self.active]

    def read(self, e: Entity) -> bool:
        """Registra a leitura. Devolve False quando falta checkpoint e o objeto deve ir sem conteúdo."""
        if self.missing(e):
            self.redacted.add(e.id)
            return False
        if e.markings:
            self.reads[e.id] = list(e.markings)
            for m in security.checkpoint_markings(e.markings, self.cat):
                self.db.add(PersonalDataAccess(username=self.user.username, entity_id=e.id,
                                               checkpoint_id=self.active[m].id, action=f"ia:{self.agent}"[:24],
                                               detail=self.task[:500]))
        return True

    def present(self, e: Entity, payload: dict[str, Any]) -> dict[str, Any]:
        if e.markings:
            payload["marcacoes"] = list(e.markings)
        if not self.read(e):
            payload.update(nome=security.REDACTED, descricao="", protegido=True)
        return payload


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or []}


S = {"type": "string"}
N = {"type": "number"}


def _buscar(ctx: Ctx, consulta: str, tipo: str | None = None) -> list[dict]:
    return [ctx.present(e, {"id": e.id, "nome": e.name, "tipo": e.type_key, "descricao": e.description[:200]})
            for e in text_search(ctx.db, consulta, types=[tipo] if tipo else None, limit=10, allowed=ctx.allowed())]


def _detalhes(ctx: Ctx, id: str) -> dict:
    e = ctx.db.get(Entity, id)
    if not ctx.visible(e):
        return {"erro": f"entidade {id} não encontrada"}
    if not ctx.read(e):
        labels = ", ".join(ctx.cat[m].label for m in ctx.missing(e))
        return {"id": e.id, "tipo": e.type_key, "protegido": True, "marcacoes": e.markings,
                "aviso": f"Quem pediu não tem checkpoint ativo para {labels}. Conteúdo omitido."}
    props = (security.redact_properties(ctx.db, ctx.user, e.type_key, e.properties or {}) if ctx.user
             else e.properties)
    out = {"id": e.id, "nome": e.name, "tipo": e.type_key, "descricao": e.description, "propriedades": props,
           "lat": e.lat, "lon": e.lon, "fonte": e.source}
    if e.markings:
        out["marcacoes"] = e.markings
    return out


def _vizinhanca(ctx: Ctx, id: str) -> dict:
    if not ctx.visible(ctx.db.get(Entity, id)):
        return {"erro": f"entidade {id} não encontrada"}
    nb = graph.neighborhood(ctx.db, id, depth=1, limit=60, allowed=ctx.allowed())
    names = {n["data"]["id"]: n["data"]["label"] for n in nb["nodes"]}
    for e in ctx.db.scalars(select(Entity).where(Entity.id.in_(list(names)), Entity.marking_key != "")):
        if not ctx.read(e):
            names[e.id] = security.REDACTED
    return {"relacoes": [{"de": names.get(e["data"]["source"]), "tipo": e["data"]["kind"],
                          "para": names.get(e["data"]["target"])} for e in nb["edges"]][:60]}


def _acoes(ctx: Ctx) -> list[dict]:
    return [{"chave": a.key, "nome": a.label, "descricao": a.description,
             "parametros": [{"chave": p["key"], "tipo": p["type"], "obrigatorio": bool(p.get("required")),
                             **({"tipo_objeto": p["object_type"]} if p.get("object_type") else {})}
                            for p in a.parameters or []]}
            for a in ctx.db.scalars(select(ActionType).order_by(ActionType.key))]


def _propor(ctx: Ctx, acao: str, parametros: dict | str | None = None, justificativa: str = "") -> dict:
    from . import ai_governance

    if isinstance(parametros, str):
        try:
            parametros = json.loads(parametros or "{}")
        except ValueError:
            return {"erro": "parametros deve ser um objeto JSON"}
    try:
        p = ai_governance.propose(ctx, acao, parametros or {}, justificativa)
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, dict):
            detail = detail.get("message") or "; ".join(detail.get("criteria", [])) or json.dumps(detail)
        return {"erro": str(detail)}
    return {"proposta": p.id, "status": p.status,
            "mensagem": "Proposta registrada. Nada muda até uma pessoa aprovar."}


def _serie(ctx: Ctx, indicador: str, entidade: str = "pais:BR", ultimos: int = 24) -> dict:
    s = analytics.series(ctx.db, indicador, entidade)
    return {**{k: s[k] for k in ("indicator", "label", "unit", "source")}, "pontos": s["points"][-int(ultimos):]}


def _indicadores(ctx: Ctx) -> list[dict]:
    return [{"chave": i.key, "nome": i.label, "unidade": i.unit, "fonte": i.source}
            for i in ctx.db.scalars(select(Indicator))]


def _eventos(ctx: Ctx, tipo: str | None = None, dias: int = 7, limite: int = 20) -> list[dict]:
    q = select(Event).where(Event.occurred_at >= datetime.now(UTC) - timedelta(days=int(dias)))
    if tipo:
        q = q.where(Event.kind == tipo)
    return [{"titulo": e.title, "tipo": e.kind, "data": e.occurred_at.isoformat(), "magnitude": e.magnitude,
             "fonte": e.source} for e in ctx.db.scalars(q.order_by(Event.occurred_at.desc()).limit(int(limite)))]


def _risco(ctx: Ctx, id: str) -> dict:
    if not ctx.visible(ctx.db.get(Entity, id)):
        return {"erro": f"entidade {id} não encontrada"}
    return risk.score_one(ctx.db, id)


def _ranking(ctx: Ctx, tipos: str = "usina,porto,aeroporto") -> list[dict]:
    return [{k: r.get(k) for k in ("id", "name", "type", "score", "nivel", "componentes")}
            for r in risk.ranking(ctx.db, [t.strip() for t in tipos.split(",")], limit=15)]


def _macro(ctx: Ctx, selic_delta_pp: float = 0, cambio_pct: float = 0, commodities_pct: float = 0,
           fiscal_pp: float = 0, horizonte_meses: int = 12) -> dict:
    r = scenarios.macro(ctx.db, {"selic_delta_pp": selic_delta_pp, "cambio_pct": cambio_pct,
                             "commodities_pct": commodities_pct, "fiscal_pp": fiscal_pp,
                             "horizonte_meses": horizonte_meses, "simulacoes": 300})
    return {"base": r["base"], "ipca_final": {k: r["ipca"][k][-1] for k in ("p10", "central", "p90")},
            "pib_final": {k: r["pib"][k][-1] for k in ("p10", "central", "p90")}, "aviso": r["aviso"]}


def _logistica(ctx: Ctx, remover: list[str] | str) -> dict:
    if isinstance(remover, str):
        remover = [x.strip() for x in remover.split(",")]
    return scenarios.logistica(ctx.db, {"remover": remover})


def _sql(ctx: Ctx, sql: str) -> dict:
    r = analytics.run_sql(ctx.db, sql, limit=50)
    return {"colunas": r["columns"], "linhas": r["rows"]}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("buscar_entidades", "Busca entidades (UFs, usinas, portos, corredores, órgãos...) por texto.",
         _obj({"consulta": S, "tipo": S}, ["consulta"]), _buscar),
    Tool("detalhes_entidade", "Retorna propriedades completas de uma entidade pelo id (ex.: uf:SP).",
         _obj({"id": S}, ["id"]), _detalhes),
    Tool("vizinhanca_grafo", "Lista as relações de uma entidade no grafo de conhecimento.",
         _obj({"id": S}, ["id"]), _vizinhanca),
    Tool("listar_indicadores", "Lista os indicadores disponíveis na base.", _obj({}), _indicadores),
    Tool("serie_indicador", "Série temporal de um indicador (ex.: bcb.selic, bcb.ipca_12m, bcb.dolar).",
         _obj({"indicador": S, "entidade": S, "ultimos": N}, ["indicador"]), _serie),
    Tool("eventos_recentes", "Eventos recentes: fire, earthquake, natural_event ou news.",
         _obj({"tipo": S, "dias": N, "limite": N}), _eventos),
    Tool("risco_ativo", "Score de risco operacional (0-100) de um ativo com decomposição.",
         _obj({"id": S}, ["id"]), _risco),
    Tool("ranking_riscos", "Ranking dos ativos mais expostos. tipos: lista separada por vírgula.",
         _obj({"tipos": S}), _ranking),
    Tool("simular_cenario_macro", "Simula choques de Selic (p.p.), câmbio (%), commodities (%) e fiscal (p.p.).",
         _obj({"selic_delta_pp": N, "cambio_pct": N, "commodities_pct": N, "fiscal_pp": N, "horizonte_meses": N}),
         _macro),
    Tool("simular_interrupcao_logistica", "Remove nós (ex.: porto:santos, corredor:br163) e mede impacto.",
         _obj({"remover": {"type": "array", "items": S}}, ["remover"]), _logistica),
    Tool("consulta_sql", "SQL analítico (DuckDB) nas tabelas observations, indicators, entities, events, relations. "
         "Só contém dados ostensivos (sem marcação).", _obj({"sql": S}, ["sql"]), _sql),
    Tool("acoes_disponiveis", "Lista os tipos de ação que podem ser propostos, com seus parâmetros.", _obj({}), _acoes),
    Tool("propor_acao", "Propõe uma ação da ontologia (ex.: realocar famílias entre abrigos). A ação NÃO é executada: "
         "fica pendente até uma pessoa aprovar. Use acoes_disponiveis para ver chaves e parâmetros.",
         _obj({"acao": S, "parametros": {"type": "object"}, "justificativa": S}, ["acao", "parametros", "justificativa"]),
         _propor),
]}
# Ferramentas que só existem quando o agente as habilita explicitamente.
OPT_IN = {"propor_acao"}


def _call_tool(ctx: Ctx, name: str, args: Any) -> tuple[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        return json.dumps({"erro": f"ferramenta desconhecida: {name}"}, ensure_ascii=False), None
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            args = {}
    try:
        result = tool.fn(ctx, **(args or {}))
    except Exception as exc:  # o agente recebe o erro e pode se corrigir
        result = {"erro": f"{type(exc).__name__}: {exc}"}
    return json.dumps(result, ensure_ascii=False, default=str)[:8000], result


class AgentState(TypedDict):
    messages: Annotated[list[dict[str, Any]], operator.add]
    steps: int


def enabled_tools(agent: Agent) -> list[Tool]:
    """Ferramentas do agente. Sem lista, todas as de leitura; propor ações só quando habilitado."""
    chosen = [TOOLS[t] for t in agent.tools or [] if t in TOOLS]
    return chosen or [t for t in TOOLS.values() if t.name not in OPT_IN]


def run_agent(db: Session, agent: Agent, task: str, max_steps: int = 6, *, user: User | None = None,
              kind: str = "agente", log: bool = True) -> dict[str, Any]:
    """Executa o agente com as permissões de `user`. Sem usuário, só dados ostensivos e nenhuma proposta."""
    from . import ai_governance

    tools = enabled_tools(agent)
    schemas = [t.schema() for t in tools]
    allowed = {t.name for t in tools}
    ctx = Ctx(db=db, user=user, agent=agent.name, task=task, kind=kind)
    trace: list[dict[str, Any]] = []
    model = agent.model or get_settings().ollama_model
    started = time.perf_counter()
    sys_prompt = (agent.system_prompt + "\n\nResponda em português do Brasil. Use as ferramentas para obter dados "
                  "da base local antes de concluir. Ids de entidade seguem o padrão tipo:chave (ex.: uf:SP, "
                  "porto:santos). Você não altera dados: para mudar algo, proponha uma ação e diga que ela "
                  "aguarda aprovação.")
    initial = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": task}]

    def llm_node(state: AgentState) -> dict[str, Any]:
        msg = llm.chat(state["messages"], model=agent.model, tools=schemas)
        msg = {k: v for k, v in msg.items() if k in {"role", "content", "tool_calls"}}
        return {"messages": [msg], "steps": state["steps"] + 1}

    def tools_node(state: AgentState) -> dict[str, Any]:
        out = []
        for tc in state["messages"][-1].get("tool_calls") or []:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            before = set(ctx.reads) | ctx.redacted
            if name not in allowed:
                content, result = json.dumps({"erro": f"ferramenta não habilitada: {name}"}, ensure_ascii=False), None
            else:
                content, result = _call_tool(ctx, name, fn.get("arguments"))
            touched = sorted((set(ctx.reads) | ctx.redacted) - before)
            trace.append({"tool": name, "args": fn.get("arguments"), "result_preview": content[:600],
                          "lidos": [i for i in touched if i in ctx.reads],
                          "protegidos": [i for i in touched if i in ctx.redacted]})
            out.append({"role": "tool", "content": content, "tool_name": name})
        return {"messages": out}

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        return "tools" if last.get("tool_calls") and state["steps"] < max_steps else "end"

    engine = "langgraph"
    try:
        try:
            from langgraph.graph import END, START, StateGraph

            g = StateGraph(AgentState)
            g.add_node("llm", llm_node)
            g.add_node("tools", tools_node)
            g.add_edge(START, "llm")
            g.add_conditional_edges("llm", route, {"tools": "tools", "end": END})
            g.add_edge("tools", "llm")
            final = g.compile().invoke({"messages": initial, "steps": 0}, {"recursion_limit": max_steps * 2 + 4})
            messages = final["messages"]
        except ImportError:
            engine = "python"
            state: AgentState = {"messages": initial, "steps": 0}
            while True:
                upd = llm_node(state)
                state = {"messages": state["messages"] + upd["messages"], "steps": upd["steps"]}
                if route(state) == "end":
                    break
                state = {"messages": state["messages"] + tools_node(state)["messages"], "steps": state["steps"]}
            messages = state["messages"]
    except Exception as exc:
        if log:
            ai_governance.record_run(db, ctx, kind=kind, model=model, engine=engine, answer="", steps=trace,
                                     status="erro", error=str(exc), started=started)
        raise
    answer = next((m.get("content") for m in reversed(messages) if m.get("role") == "assistant" and m.get("content")),
                  "")
    out = {"agent": agent.name, "engine": engine, "answer": answer, "trace": trace,
           "steps": sum(1 for m in messages if m.get("role") == "assistant"),
           "proposals": list(ctx.proposals), "lidos": sorted(ctx.reads), "protegidos": sorted(ctx.redacted)}
    if log:
        run = ai_governance.record_run(db, ctx, kind=kind, model=model, engine=engine, answer=answer, steps=trace,
                                       status="ok", error="", started=started)
        out["run_id"] = run.id
    else:
        db.commit()
    return out
