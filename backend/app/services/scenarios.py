"""Scenario Lab — simulações transparentes e reprodutíveis.

1. macro: choques de juros, câmbio, commodities e fiscal sobre inflação e atividade (modelo didático
   com elasticidades explícitas + Monte Carlo para bandas de incerteza). NÃO é previsão oficial.
2. logistica: remoção de nós/corredores no grafo e impacto no acesso das UFs aos portos.
3. queimadas: estresse da intensidade de focos de calor sobre o score de risco dos ativos.
"""

import random
import statistics
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, Observation
from . import graph as graph_svc
from . import risk as risk_svc

ELASTICIDADES = {
    "cambio_ipca": 0.08,  # +10% no câmbio -> +0,8 p.p. no IPCA em 12m
    "commodities_ipca": 0.03,
    "selic_ipca": -0.30,  # +1 p.p. Selic -> -0,30 p.p. IPCA (defasado)
    "fiscal_ipca": 0.20,
    "selic_pib": -0.30,
    "cambio_pib": 0.02,
    "commodities_pib": 0.025,
    "fiscal_pib": 0.40,
}


def _phase(m: int, tau: float, lag: int = 0) -> float:
    import math

    if m <= lag:
        return 0.0
    return 1 - math.exp(-(m - lag) / tau)


def macro(db: Session, p: dict[str, Any]) -> dict[str, Any]:
    selic_d = float(p.get("selic_delta_pp", 0))
    cambio = float(p.get("cambio_pct", 0))
    comm = float(p.get("commodities_pct", 0))
    fiscal = float(p.get("fiscal_pp", 0))
    meses = max(3, min(int(p.get("horizonte_meses", 24)), 60))
    n = max(100, min(int(p.get("simulacoes", 1000)), 5000))
    rng = random.Random(int(p.get("seed", 42)))

    base, references = {}, {}
    for key, indicator, fallback in [
        ("selic", "bcb.selic", 10.5), ("ipca_12m", "bcb.ipca_12m", 4.5),
        ("dolar", "bcb.dolar", 5.5), ("pib_crescimento", "wb.pib_crescimento", 2.0),
    ]:
        obs = db.scalar(select(Observation).where(Observation.indicator == indicator, Observation.entity_id == "pais:BR")
                        .order_by(Observation.date.desc()).limit(1))
        base[key] = obs.value if obs else fallback
        references[key] = {"indicator": indicator, "date": obs.date.isoformat() if obs else None}

    def path(el: dict[str, float], noise: float) -> tuple[list[float], list[float]]:
        ipca, pib = [], []
        for m in range(1, meses + 1):
            f_c, f_s = _phase(m, 4), _phase(m, 6, lag=6)
            d_ipca = (el["cambio_ipca"] * cambio + el["commodities_ipca"] * comm) * f_c \
                + el["selic_ipca"] * selic_d * f_s + el["fiscal_ipca"] * fiscal * _phase(m, 8)
            d_pib = el["selic_pib"] * selic_d * _phase(m, 5, lag=3) \
                + (el["cambio_pib"] * cambio + el["commodities_pib"] * comm) * f_c + el["fiscal_pib"] * fiscal * _phase(m, 4)
            ipca.append(base["ipca_12m"] + d_ipca + noise * rng.gauss(0, 0.15) * (m ** 0.5))
            pib.append(base["pib_crescimento"] + d_pib + noise * rng.gauss(0, 0.12) * (m ** 0.5))
        return ipca, pib

    central_ipca, central_pib = path(ELASTICIDADES, 0.0)
    sims_ipca, sims_pib = [], []
    for _ in range(n):
        el = {k: v * max(0.1, rng.gauss(1, 0.3)) for k, v in ELASTICIDADES.items()}
        i, g = path(el, 1.0)
        sims_ipca.append(i)
        sims_pib.append(g)

    def bands(sims: list[list[float]]) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {"p10": [], "p50": [], "p90": []}
        for m in range(meses):
            col = sorted(s[m] for s in sims)
            q = statistics.quantiles(col, n=10)
            out["p10"].append(round(q[0], 3))
            out["p50"].append(round(statistics.median(col), 3))
            out["p90"].append(round(q[-1], 3))
        return out

    return {
        "base": base, "referencias": references,
        "premissas": {"selic_delta_pp": selic_d, "cambio_pct": cambio, "commodities_pct": comm, "fiscal_pp": fiscal,
                      "horizonte_meses": meses, "simulacoes": n, "elasticidades": ELASTICIDADES},
        "meses": list(range(1, meses + 1)),
        "ipca": {"central": [round(v, 3) for v in central_ipca], **bands(sims_ipca)},
        "pib": {"central": [round(v, 3) for v in central_pib], **bands(sims_pib)},
        "selic_projetada": round(base["selic"] + selic_d, 2),
        "dolar_projetado": round(base["dolar"] * (1 + cambio / 100), 3),
        "aviso": "Modelo didático de elasticidades; serve para explorar sensibilidades, não para prever.",
    }


def logistica(db: Session, p: dict[str, Any]) -> dict[str, Any]:
    remover = [x for x in p.get("remover", []) if x]
    g = graph_svc.build_nx(db, graph_svc.LOGISTIC_KINDS)
    portos = [n for n, d in g.nodes(data=True) if d.get("type") == "porto"]
    ufs = [n for n, d in g.nodes(data=True) if d.get("type") == "uf"]

    def acesso(graph: nx.Graph) -> dict[str, tuple[int | None, str | None]]:
        res = {}
        alvo = [x for x in portos if x in graph]
        for uf in ufs:
            if uf not in graph:
                res[uf] = (None, None)
                continue
            dist = nx.single_source_shortest_path_length(graph, uf)
            best = min(((dist[x], x) for x in alvo if x in dist), default=(None, None))
            res[uf] = best
        return res

    antes = acesso(g)
    g2 = g.copy()
    g2.remove_nodes_from([r for r in remover if r in g2])
    depois = acesso(g2)
    names = dict(db.execute(select(Entity.id, Entity.name)).all())
    impactos = []
    for uf in ufs:
        (d0, p0), (d1, p1) = antes[uf], depois[uf]
        if (d0, p0) != (d1, p1):
            impactos.append({
                "uf": uf, "nome": names.get(uf, uf), "saltos_antes": d0, "porto_antes": names.get(p0, p0),
                "saltos_depois": d1, "porto_depois": names.get(p1, p1) if p1 else None,
                "isolada": d1 is None,
            })
    return {
        "removidos": [{"id": r, "nome": names.get(r, r)} for r in remover],
        "componentes_antes": nx.number_connected_components(g),
        "componentes_depois": nx.number_connected_components(g2) if g2.number_of_nodes() else 0,
        "ufs_afetadas": sorted(impactos, key=lambda x: (not x["isolada"], -(x["saltos_depois"] or 0))),
        "ufs_isoladas": sum(1 for i in impactos if i["isolada"]),
    }


def queimadas(db: Session, p: dict[str, Any]) -> dict[str, Any]:
    mult = float(p.get("multiplicador", 2.0))
    n = max(50, min(int(p.get("simulacoes", 500)), 5000))
    limiar = float(p.get("limiar", 30))
    rng = random.Random(int(p.get("seed", 7)))
    base = risk_svc.ranking(db, limit=1000)
    base = [b for b in base if b.get("score") is not None]

    if not any(b["evidencias"]["focos_proximos"] for b in base):
        return {"multiplicador": mult, "limiar": limiar, "simulacoes": n, "ativos": [], "distribuicao": [],
                "ativos_acima_limiar_base": None, "ativos_acima_limiar_media": None,
                "aviso": "Sem focos registrados em até 50 km dos ativos nos últimos 7 dias. "
                         "Verifique a cobertura do INPE antes de interpretar a ausência de focos."}

    def stressed_score(b: dict, m: float) -> float:
        c = b["componentes"]
        fogo = risk_svc.fire_component(b["evidencias"]["focos_proximos"], b["evidencias"]["frp_total"], m)
        return fogo + c["sismos"] + c["eventos_naturais"] + c["clima"]

    contagens = []
    excedencia: dict[str, int] = {b["id"]: 0 for b in base}
    for _ in range(n):
        m = mult * rng.lognormvariate(0, 0.25)
        k = 0
        for b in base:
            if stressed_score(b, m) >= limiar:
                k += 1
                excedencia[b["id"]] += 1
        contagens.append(k)
    ativos = sorted(
        [{"id": b["id"], "name": b["name"], "type": b["type"], "score_base": b["score"],
          "score_estressado": round(stressed_score(b, mult), 1), "prob_acima_limiar": round(excedencia[b["id"]] / n, 3)}
         for b in base], key=lambda x: -x["prob_acima_limiar"])
    return {
        "multiplicador": mult, "limiar": limiar, "simulacoes": n,
        "ativos_acima_limiar_base": sum(1 for b in base if b["score"] >= limiar),
        "ativos_acima_limiar_media": round(statistics.mean(contagens), 2) if contagens else 0,
        "distribuicao": contagens,
        "ativos": ativos[:30],
    }


RUNNERS = {"macro": macro, "logistica": logistica, "queimadas": queimadas}
