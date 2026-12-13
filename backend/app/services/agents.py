"""Agent Studio: agentes com ferramentas sobre a base local, orquestrados com LangGraph + Ollama (tool calling).

O grafo do agente é: llm -> (tool_calls?) -> tools -> llm ... -> fim. Se o LangGraph não estiver instalado,
um laço equivalente em Python puro é usado.
"""

import json
import operator
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Agent, Entity, Event, Indicator
from . import analytics, graph, llm, risk, scenarios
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


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or []}


S = {"type": "string"}
N = {"type": "number"}


def _buscar(db: Session, consulta: str, tipo: str | None = None) -> list[dict]:
    return [{"id": e.id, "nome": e.name, "tipo": e.type_key, "descricao": e.description[:200]}
            for e in text_search(db, consulta, types=[tipo] if tipo else None, limit=10)]


def _detalhes(db: Session, id: str) -> dict:
    e = db.get(Entity, id)
    if not e or e.marking_key:  # agentes não leem objetos marcados
        return {"erro": f"entidade {id} não encontrada"}
    return {"id": e.id, "nome": e.name, "tipo": e.type_key, "descricao": e.description, "propriedades": e.properties,
            "lat": e.lat, "lon": e.lon, "fonte": e.source}


def _vizinhanca(db: Session, id: str) -> dict:
    nb = graph.neighborhood(db, id, depth=1, limit=60)
    names = {n["data"]["id"]: n["data"]["label"] for n in nb["nodes"]}
    return {"relacoes": [{"de": names.get(e["data"]["source"]), "tipo": e["data"]["kind"],
                          "para": names.get(e["data"]["target"])} for e in nb["edges"]][:60]}


def _serie(db: Session, indicador: str, entidade: str = "pais:BR", ultimos: int = 24) -> dict:
    s = analytics.series(db, indicador, entidade)
    return {**{k: s[k] for k in ("indicator", "label", "unit", "source")}, "pontos": s["points"][-int(ultimos):]}


def _indicadores(db: Session) -> list[dict]:
    return [{"chave": i.key, "nome": i.label, "unidade": i.unit, "fonte": i.source} for i in db.scalars(select(Indicator))]


def _eventos(db: Session, tipo: str | None = None, dias: int = 7, limite: int = 20) -> list[dict]:
    q = select(Event).where(Event.occurred_at >= datetime.now(UTC) - timedelta(days=int(dias)))
    if tipo:
        q = q.where(Event.kind == tipo)
    return [{"titulo": e.title, "tipo": e.kind, "data": e.occurred_at.isoformat(), "magnitude": e.magnitude,
             "fonte": e.source} for e in db.scalars(q.order_by(Event.occurred_at.desc()).limit(int(limite)))]


def _risco(db: Session, id: str) -> dict:
    return risk.score_one(db, id)


def _ranking(db: Session, tipos: str = "usina,porto,aeroporto") -> list[dict]:
    return [{k: r.get(k) for k in ("id", "name", "type", "score", "nivel", "componentes")}
            for r in risk.ranking(db, [t.strip() for t in tipos.split(",")], limit=15)]


def _macro(db: Session, selic_delta_pp: float = 0, cambio_pct: float = 0, commodities_pct: float = 0,
           fiscal_pp: float = 0, horizonte_meses: int = 12) -> dict:
    r = scenarios.macro(db, {"selic_delta_pp": selic_delta_pp, "cambio_pct": cambio_pct,
                             "commodities_pct": commodities_pct, "fiscal_pp": fiscal_pp,
                             "horizonte_meses": horizonte_meses, "simulacoes": 300})
    return {"base": r["base"], "ipca_final": {k: r["ipca"][k][-1] for k in ("p10", "central", "p90")},
            "pib_final": {k: r["pib"][k][-1] for k in ("p10", "central", "p90")}, "aviso": r["aviso"]}


def _logistica(db: Session, remover: list[str] | str) -> dict:
    if isinstance(remover, str):
        remover = [x.strip() for x in remover.split(",")]
    return scenarios.logistica(db, {"remover": remover})


def _sql(db: Session, sql: str) -> dict:
    r = analytics.run_sql(db, sql, limit=50)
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
    Tool("consulta_sql", "SQL analítico (DuckDB) nas tabelas observations, indicators, entities, events, relations.",
         _obj({"sql": S}, ["sql"]), _sql),
]}


def _call_tool(db: Session, name: str, args: Any) -> tuple[str, Any]:
    tool = TOOLS.get(name)
    if tool is None:
        return json.dumps({"erro": f"ferramenta desconhecida: {name}"}, ensure_ascii=False), None
    if isinstance(args, str):
        try:
            args = json.loads(args or "{}")
        except ValueError:
            args = {}
    try:
        result = tool.fn(db, **(args or {}))
    except Exception as exc:  # o agente recebe o erro e pode se corrigir
        result = {"erro": f"{type(exc).__name__}: {exc}"}
    return json.dumps(result, ensure_ascii=False, default=str)[:8000], result


class AgentState(TypedDict):
    messages: Annotated[list[dict[str, Any]], operator.add]
    steps: int


def run_agent(db: Session, agent: Agent, task: str, max_steps: int = 6) -> dict[str, Any]:
    tools = [TOOLS[t] for t in agent.tools if t in TOOLS] or list(TOOLS.values())
    schemas = [t.schema() for t in tools]
    allowed = {t.name for t in tools}
    trace: list[dict[str, Any]] = []
    sys_prompt = (agent.system_prompt + "\n\nResponda em português do Brasil. Use as ferramentas para obter dados "
                  "da base local antes de concluir. Ids de entidade seguem o padrão tipo:chave (ex.: uf:SP, "
                  "porto:santos).")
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
            if name not in allowed:
                content, result = json.dumps({"erro": f"ferramenta não habilitada: {name}"}, ensure_ascii=False), None
            else:
                content, result = _call_tool(db, name, fn.get("arguments"))
            trace.append({"tool": name, "args": fn.get("arguments"), "result_preview": content[:600]})
            out.append({"role": "tool", "content": content, "tool_name": name})
        return {"messages": out}

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        return "tools" if last.get("tool_calls") and state["steps"] < max_steps else "end"

    engine = "langgraph"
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
    answer = next((m.get("content") for m in reversed(messages) if m.get("role") == "assistant" and m.get("content")),
                  "")
    return {"agent": agent.name, "engine": engine, "answer": answer, "trace": trace,
            "steps": sum(1 for m in messages if m.get("role") == "assistant")}
