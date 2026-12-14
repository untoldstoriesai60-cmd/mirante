"""Exercício civil de continuidade no RS. Horas discretas e demanda finita, sem integração de despacho."""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HORIZON = 72
DEADLINE = 24
VERSION = "distribuicao-rs/1"
Plan = Literal["aguardar", "serra", "vale", "rede"]


class Assumptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    pedidos: int = Field(3600, ge=100, le=15000)
    parada_h: int = Field(36, ge=1, le=72)
    atraso_h: int = Field(0, ge=0, le=24)
    estoque_pct: int = Field(100, ge=0, le=100)
    caxias: bool = True
    santa_cruz: bool = True


@dataclass(frozen=True)
class Hub:
    nome: str
    capacidade: int  # pedidos por hora completa, sem reposição dos apoios
    estoque: int
    preparo_h: int
    transito_h: int
    fixo: int
    unitario: int


HUBS = {
    "canoas": Hub("Canoas", 180, 0, 0, 2, 0, 0),
    "caxias": Hub("Caxias do Sul", 120, 1800, 2, 4, 4200, 8),
    "santa_cruz": Hub("Santa Cruz do Sul", 80, 1440, 2, 5, 2800, 10),
}
PLANS = {
    "aguardar": ("Só Canoas", ()),
    "serra": ("Apoio de Caxias", ("caxias",)),
    "vale": ("Apoio de Santa Cruz", ("santa_cruz",)),
    "rede": ("Dois apoios", ("caxias", "santa_cruz")),
}


def resources(p: Assumptions) -> dict:
    result = {}
    for key, hub in HUBS.items():
        primary = key == "canoas"
        enabled = primary or getattr(p, key)
        result[key] = {
            **asdict(hub), "disponivel": enabled,
            "estoque": p.pedidos if primary else (hub.estoque * p.estoque_pct // 100 if enabled else 0),
            "preparo_h": p.parada_h if primary else hub.preparo_h,
            "transito_h": hub.transito_h + (0 if primary else p.atraso_h),
        }
    return result


def simulate(p: Assumptions, plan: Plan) -> dict:
    """Reserva lotes pela primeira chegada possível. Não duplica pedidos entre CDs.

    Um lote que se entrega na hora t saiu em t - trânsito. Primeiro hora de preparo,
    depois uma hora completa de processamento. Custos são adicionais à operação normal.
    """
    hubs = resources(p)
    name, support = PLANS[plan]
    allowed = all(hubs[k]["disponivel"] and hubs[k]["estoque"] > 0 for k in support)
    if not allowed:
        return {"id": plan, "nome": name, "viavel": False}
    order = sorted(("canoas", *support), key=lambda k: hubs[k]["unitario"])
    deliveries = {key: [0] * (HORIZON + 1) for key in HUBS}
    shipped = [0] * (HORIZON + 1)
    allocated = dict.fromkeys(HUBS, 0)
    left = p.pedidos
    cost = 0
    for t in range(1, HORIZON + 1):
        for key in order:
            hub = hubs[key]
            departure = t - hub["transito_h"]
            if departure <= hub["preparo_h"] or not left:
                continue
            n = min(hub["capacidade"], hub["estoque"] - allocated[key], left)
            if n:
                if not allocated[key]:
                    cost += hub["fixo"]
                cost += n * hub["unitario"]
                allocated[key] += n
                deliveries[key][t] = n
                shipped[departure] += n
                left -= n
    running = dict.fromkeys(HUBS, 0)
    departed = 0
    timeline = []
    finish = None
    for t in range(HORIZON + 1):
        departed += shipped[t]
        for key in HUBS:
            running[key] += deliveries[key][t]
        total = sum(running.values())
        if finish is None and total == p.pedidos:
            finish = t
        timeline.append({"hora": t, "entregues": total, "por_cd": running.copy(), "em_transito": departed - total,
                         "pendentes": p.pedidos - total, "sem_expedir": p.pedidos - departed})
    return {"id": plan, "nome": name, "viavel": True, "serie": timeline, "custo": cost, "fim_h": finish,
            "pendentes_24h": timeline[DEADLINE]["pendentes"], "pendentes_72h": left}


def rank(plan: dict) -> tuple:
    return plan["pendentes_24h"], plan["pendentes_72h"], plan["custo"], plan["fim_h"] or HORIZON + 1


def compare(p: Assumptions) -> dict:
    plans = [simulate(p, key) for key in PLANS]
    best = min((s for s in plans if s["viavel"]), key=rank)
    return {"parametros": p.model_dump(), "planos": plans, "sugerido": best["id"], "centros": resources(p),
            "horizonte_h": HORIZON, "prazo_h": DEADLINE, "versao": VERSION}


def study(p: Assumptions) -> dict:
    res = compare(p)
    matrix = []
    for hours in sorted({12, 36, 72, p.parada_h}):
        for delay in sorted({0, 4, 8, p.atraso_h}):
            variant = p.model_copy(update={"parada_h": hours, "atraso_h": delay})
            plans = [simulate(variant, k) for k in PLANS]
            best = min((s for s in plans if s["viavel"]), key=rank)
            matrix.append({"parada_h": hours, "atraso_h": delay, "sugerido": best["id"],
                           "pendentes_24h": best["pendentes_24h"], "custo": best["custo"]})
    res["sensibilidade"] = matrix
    raw = json.dumps(res, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return {**res, "revisao": hashlib.sha256(raw).hexdigest()}
