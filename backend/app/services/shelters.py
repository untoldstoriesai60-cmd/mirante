"""Simulação fixa de acolhimento civil. Sem cadastro de pessoas, coordenadas reais ou despacho."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .twins import Strict


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def exercise():
    scenario = json.loads((Path(__file__).resolve().parents[1] / "seed" / "cedro.json").read_bytes())
    return {**scenario, "fingerprint": digest(scenario)}


class Entry(Strict):
    site: Literal["A", "B", "C", "D", "E"]
    step: int = Field(strict=True, ge=0, le=8)
    modules: int = Field(strict=True, ge=0, le=5)
    packs: int = Field(strict=True, ge=0, le=8)
    reason: Literal["demand", "anticipate", "stock", "revision"]


class Plan(Strict):
    format: Literal["mirante.abrigo/v1"]
    fingerprint: str = Field(pattern="^[0-9a-f]{64}$")
    entries: list[Entry] = Field(max_length=45)

    @model_validator(mode="after")
    def check(self):
        case = exercise()
        if self.fingerprint != case["fingerprint"]:
            raise ValueError("Edição incompatível.")
        if len({(e.site, e.step) for e in self.entries}) != len(self.entries):
            raise ValueError("Turno e abrigo repetidos.")
        if any(not (e.modules or e.packs) for e in self.entries):
            raise ValueError("Alocação vazia.")
        if (
            sum(e.modules for e in self.entries) > case["modules"]
            or sum(e.packs for e in self.entries) > case["packs"]
        ):
            raise ValueError("Reserva insuficiente.")
        for s in case["sites"]:
            if sum(e.modules for e in self.entries if e.site == s["id"]) > s["limit"]:
                raise ValueError("Excesso de módulos no abrigo.")
        self.entries.sort(key=lambda e: (e.step, e.site))
        return self


def simulate(plan: Plan):
    """Une duas séries independentes. Demanda de vagas por instante e fluxo de kits."""
    case = exercise()
    entries = {(e.site, e.step): e for e in plan.entries}
    capacity = {s["id"]: s["beds"] for s in case["sites"]}
    stocks = {s["id"]: s["opening"] for s in case["sites"]}
    frames = []
    for step in range(len(case["levels"])):
        rows = []
        for site in case["sites"]:
            key = site["id"]
            change = entries.get((key, step))
            capacity[key] += change.modules * case["unit"] if change else 0
            available = stocks[key] + site["receipts"][step] + (change.packs * case["unit"] if change else 0)
            need = site["requests"][step]
            people = site["people"][step]
            stocks[key] = max(0, available - need)
            rows.append(
                dict(
                    site=key,
                    capacity=capacity[key],
                    people=people,
                    gap=None if people is None else max(0, people - capacity[key]),
                    available=available,
                    given=min(need, available),
                    stock=stocks[key],
                    missing=max(0, need - available),
                )
            )
        frames.append(
            dict(
                rows=rows,
                step=step,
                reported=sum(r["people"] is not None for r in rows),
                gap=sum(r["gap"] or 0 for r in rows),
                missing=sum(r["missing"] for r in rows),
            )
        )
    return dict(
        frames=frames,
        peak=max(f["gap"] for f in frames),
        shortage=sum(f["missing"] for f in frames),
        absent=sum(len(case["sites"]) - f["reported"] for f in frames),
        modules=case["modules"] - sum(e.modules for e in plan.entries),
        packs=case["packs"] - sum(e.packs for e in plan.entries),
    )
