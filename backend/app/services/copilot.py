"""AI Copilot: RAG sobre a base local (entidades, indicadores, eventos) com modelo rodando no Ollama."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..connectors import CONNECTORS
from ..models import EntityType, Event, Indicator, Observation, Relation
from . import llm
from . import risk as risk_svc
from .search import text_search
from .store import normalize

SYSTEM = (
    "Você é o Copiloto do Mirante, uma plataforma de inteligência estratégica sobre o Brasil que roda 100% no "
    "computador do usuário. Responda em português do Brasil, de forma objetiva e estruturada. Use SOMENTE o "
    "contexto fornecido e o conhecimento geral consolidado; quando um dado não estiver no contexto, diga isso "
    "claramente e sugira qual conector do Data Hub ativar. Cite a fonte (IBGE, BCB, INPE, USGS, NASA, ANEEL, "
    "GDELT, Banco Mundial, Open-Meteo, OpenStreetMap) ao mencionar números. Nunca invente indicadores, "
    "conectores, entidades ou números que não estejam no contexto."
)

# Palavras que indicam pergunta sobre risco/exposição e sobre tipos de ativo
_RISK_WORDS = {"risco", "riscos", "exposta", "expostas", "exposto", "expostos", "exposicao", "queimada", "queimadas",
               "fogo", "incendio", "incendios", "focos", "ameaca", "ameacas", "vulneravel", "vulneraveis", "perigo",
               "sismo", "sismos", "terremoto", "terremotos", "evento", "eventos"}
_TYPE_WORDS = {"usina": "usina", "usinas": "usina", "hidreletrica": "usina", "hidreletricas": "usina",
               "porto": "porto", "portos": "porto", "aeroporto": "aeroporto", "aeroportos": "aeroporto"}


def ontology_types(db: Session) -> list[str]:
    return [k for (k,) in db.execute(select(EntityType.key)).all()]


def build_context(db: Session, question: str, max_entities: int = 8) -> tuple[str, list[dict[str, Any]]]:
    parts: list[str] = []
    refs: list[dict[str, Any]] = []
    # 1) entidades relevantes (busca textual por termos da pergunta)
    found = []
    stop = {"como", "estao", "esta", "quais", "qual", "sobre", "entre", "pelo", "pela", "isso", "onde",
            "quando", "brasil", "dados", "hoje", "atual", "situacao", "queimadas", "risco", "riscos"}
    terms = {t.strip("?.,!") for t in normalize(question).split()}
    types = [t for t in ontology_types(db) if t != "municipio"]
    for term in sorted({t for t in terms if len(t) > 2 and t not in stop}, key=len, reverse=True)[:6]:
        for e in text_search(db, term, types=types, limit=3):
            if e.id not in {f.id for f in found}:
                found.append(e)
    for e in found[:max_entities]:
        rels = db.scalars(select(Relation).where(Relation.source_id == e.id).limit(8))
        props = {k: v for k, v in (e.properties or {}).items() if k not in {"previsao_7d"}}
        parts.append(f"[Entidade {e.id}] {e.name} ({e.type_key}) — {e.description}. Propriedades: {props}. "
                     f"Relações: {', '.join(f'{r.kind}->{r.target_id}' for r in rels)}")
        refs.append({"type": "entity", "id": e.id, "name": e.name})
    # 1b) ranking de risco quando a pergunta é sobre exposição/risco de ativos
    asked_types = sorted({_TYPE_WORDS[t] for t in terms if t in _TYPE_WORDS})
    if terms & _RISK_WORDS or asked_types:
        top = [r for r in risk_svc.ranking(db, types=asked_types or None, limit=10) if r.get("score")]
        if top:
            parts.append("[Ranking de risco por proximidade de eventos (score 0-100; queimadas INPE 7 dias em 50 km, "
                         "sismos USGS 30 dias em 500 km, eventos NASA EONET 30 dias em 300 km, clima Open-Meteo)]")
            for r in top:
                ev = r.get("evidencias", {})
                comp = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in (r.get("componentes") or {}).items() if v)
                parts.append(f"- {r['name']} ({r['type']}): risco {r['score']:g} de 100, nível {r['nivel']}"
                             f" (vem de: {comp or 'nenhum evento'}); {ev.get('focos_proximos', 0)} focos de calor"
                             f" a até 50 km nos últimos 7 dias")
                refs.append({"type": "entity", "id": r["id"], "name": r["name"]})
    # 2) indicadores nacionais mais recentes
    for ind in db.scalars(select(Indicator)):
        o = db.execute(select(Observation.date, Observation.value).where(
            Observation.indicator == ind.key, Observation.entity_id == "pais:BR")
            .order_by(Observation.date.desc()).limit(1)).first()
        if o:
            parts.append(f"[Indicador {ind.key}] {ind.label}: {o[1]:.4g} {ind.unit} em {o[0]} (fonte: {ind.source})")
    # 3) panorama de eventos recentes
    now = datetime.now(UTC)
    fires = db.execute(select(Event.entity_id, func.count()).where(
        Event.kind == "fire", Event.occurred_at >= now - timedelta(days=7)).group_by(Event.entity_id)
        .order_by(func.count().desc()).limit(8)).all()
    if fires:
        parts.append("[Queimadas 7 dias, INPE] " + ", ".join(f"{(u or '?').replace('uf:', '')}: {c}" for u, c in fires))
    for ev in db.scalars(select(Event).where(Event.kind.in_(["earthquake", "natural_event"]))
                         .order_by(Event.occurred_at.desc()).limit(6)):
        parts.append(f"[Evento {ev.source}] {ev.title} em {ev.occurred_at:%Y-%m-%d}"
                     + (f" (magnitude {ev.magnitude})" if ev.magnitude else ""))
    for ev in db.scalars(select(Event).where(Event.kind == "news").order_by(Event.occurred_at.desc()).limit(6)):
        parts.append(f"[Notícia GDELT {ev.occurred_at:%Y-%m-%d}] {ev.title}")
        refs.append({"type": "news", "id": ev.id, "name": ev.title, "url": ev.url})
    parts.append("[Conectores disponíveis no Data Hub] " + ", ".join(
        f"{c.info.key} ({c.info.name})" for c in CONNECTORS.values() if c.info.status == "ready"))
    return "\n".join(parts), refs


def _messages(db: Session, question: str, history: list[dict[str, str]]) -> tuple[list[dict], list[dict]]:
    ctx, refs = build_context(db, question)
    msgs = [{"role": "system", "content": SYSTEM},
            *[{"role": h["role"], "content": h["content"]} for h in history[-8:] if h.get("role") in {"user", "assistant"}],
            {"role": "user", "content": f"Contexto da base local:\n{ctx or '(vazio)'}\n\nPergunta: {question}"}]
    return msgs, refs


def answer_stream(db: Session, question: str, history: list[dict[str, str]] | None = None,
                  model: str | None = None) -> tuple[Iterator[str], list[dict]]:
    msgs, refs = _messages(db, question, history or [])
    return llm.chat_stream(msgs, model=model), refs
