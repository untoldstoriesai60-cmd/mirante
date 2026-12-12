"""Gêmeos de capacidade. As ações permanecem no projeto e a simulação é pura."""

import json
from decimal import ROUND_CEILING, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from ..models import Extension, Twin, TwinRecord
from .provenance import iso
from .territory import STATES, EventScope

Quantity = Annotated[int, Field(strict=True, ge=0, le=100_000_000)]
Label = Annotated[str, Field(min_length=1, max_length=80)]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,49}$")]
Action = Literal["measure", "pause", "resume", "transfer"]
SEED = Path(__file__).resolve().parents[1] / "seed"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Part(Strict):
    type: Literal["events", "cases", "intro", "alerts", "contracts", "facilities", "documents"]
    title: str = Field("", max_length=100)
    text: str = Field("", max_length=800)
    kind: str = Field("", max_length=40)
    uf: str = ""
    wide: bool = False

    @model_validator(mode="after")
    def valid(self):
        EventScope(uf=self.uf)
        return self


class Exercise(Strict):
    """Parâmetros opcionais de um exercício fictício. A instalação não cria registros."""

    capacity: Quantity
    demand: Quantity
    days: int = Field(strict=True, ge=1, le=30)
    growth: int = Field(strict=True, ge=-50, le=25)
    addition: Quantity
    start: int = Field(strict=True, ge=1, le=30)

    @model_validator(mode="after")
    def valid(self):
        if self.start > self.days:
            raise ValueError("O reforço deve ocorrer dentro do exercício.")
        return self


class Manifest(Strict):
    format: Literal["mirante.solution/v1"]
    key: Key
    name: Label
    unit: Label
    object: Label
    capacity: Label
    demand: Label
    description: str = Field(min_length=1, max_length=300)
    guide: str = Field(min_length=1, max_length=800)
    source: Literal["saude", "logistica", "ambiental", "energia", "governo", "industria", "agro", "none"]
    items: list[Part] = Field(max_length=10)
    actions: list[Action] = Field(min_length=1, max_length=4)
    exercise: Exercise | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.exercise and (self.source != "none" or self.actions != ["measure"]):
            raise ValueError("Exercícios aceitam apenas medição e não usam uma fonte setorial.")
        if len(set(self.actions)) != len(self.actions) or ("pause" in self.actions) != (
            "resume" in self.actions
        ):
            raise ValueError("Use ações distintas e mantenha pausa e retomada juntas.")
        return self


@lru_cache(maxsize=1)
def builtins():
    return {
        d["key"]: Manifest.model_validate(d)
        for d in json.loads((SEED / "solutions.json").read_text(encoding="utf-8"))
    }


def manifest(db, project_id, key):
    if key in builtins():
        return builtins()[key]
    ext = db.scalar(select(Extension).where(Extension.project_id == project_id, Extension.key == key))
    if not ext:
        raise HTTPException(404, "Solução indisponível neste projeto.")
    return Manifest.model_validate(ext.manifest)


class NewTwin(Strict):
    name: str = Field(min_length=1, max_length=120)
    sector: Key
    capacity: Quantity
    demand: Quantity
    uf: str = ""
    entity: str = Field("", max_length=160)
    facility: int | None = Field(None, gt=0)
    note: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def valid(self):
        if (self.uf and self.uf not in STATES) or (self.entity and self.facility):
            raise ValueError("Confira UF e origem do cadastro.")
        return self


class Command(Strict):
    action: Action
    version: int = Field(gt=0)
    note: str = Field(min_length=1, max_length=500)
    capacity: Quantity | None = None
    demand: Quantity | None = None
    target: int | None = Field(None, gt=0)
    target_version: int | None = Field(None, gt=0)
    amount: Quantity | None = None

    @model_validator(mode="after")
    def valid(self):
        expected = {
            "measure": {"demand", "capacity"},
            "transfer": {"target", "target_version", "amount"},
        }.get(self.action, set())
        actual = {
            k
            for k in ["capacity", "demand", "amount", "target", "target_version"]
            if getattr(self, k) is not None
        }
        if actual != expected or self.amount == 0:
            raise ValueError("Parâmetros incompatíveis com a ação selecionada.")
        return self


def state(item: Twin):
    return {
        "id": item.id,
        "name": item.name,
        "sector": item.sector,
        "version": item.version,
        "context": item.context,
        "capacity": item.capacity,
        "demand": item.demand,
        "active": item.active,
        "updated_at": iso(item.updated_at),
    }


def log_record(db, item, kind, actor, note, detail):
    db.add(TwinRecord(twin_id=item.id, kind=kind, actor=actor, note=note, detail=detail))


def version(item, v):
    if v != item.version:
        raise HTTPException(409, "O gêmeo mudou. Recarregue os dados antes de decidir.")


def effect(item, cmd, other=None):
    version(item, cmd.version)
    before = [state(item)]
    after = [before[0].copy()]
    if cmd.action == "measure":
        after[0].update(capacity=cmd.capacity, demand=cmd.demand)
    elif cmd.action == "transfer":
        version(other, cmd.target_version)
        if item.id == other.id or item.project_id != other.project_id or item.sector != other.sector:
            raise HTTPException(422, "Selecione outro gêmeo da mesma solução.")
        if not other.active or cmd.amount > item.demand or cmd.amount + other.demand > other.capacity:
            raise HTTPException(422, "Confira demanda de origem e espaço no destino ativo.")
        before.append(state(other))
        after.append(before[1].copy())
        after[0]["demand"] -= cmd.amount
        after[1]["demand"] += cmd.amount
    else:
        after[0]["active"] = cmd.action == "resume"
    if before == after:
        raise HTTPException(409, "A ação não altera o estado atual.")
    for row in after:
        row["version"] += 1
        row.pop("updated_at")
    return {"before": before, "after": after}


class Scenario(Strict):
    version: int = Field(gt=0)
    days: int = Field(ge=1, le=90)
    growth: float = Field(ge=-50, le=25)
    outage: float = Field(ge=0, le=100)
    addition: Quantity
    start: int = Field(ge=1, le=90)
    name: str = Field("", max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if self.start > self.days:
            raise ValueError("A expansão precisa começar no período simulado.")
        return self


def simulate(item, plan):
    version(item, plan.version)
    base = item.capacity if item.active else 0
    factor = Decimal(1) + Decimal(str(plan.growth)) / 100
    available = int(base * (Decimal(1) - Decimal(str(plan.outage)) / 100))
    rows = []
    for day in range(1, plan.days + 1):
        demand = int((item.demand * factor**day).to_integral_value(rounding=ROUND_CEILING))
        if demand > 9_000_000_000_000:
            raise HTTPException(422, "Reduza o horizonte ou o crescimento projetado.")
        capacity = available + (plan.addition if day >= plan.start else 0)
        rows.append(
            {
                "day": day,
                "demand": demand,
                "capacity": capacity,
                "gap": max(0, demand - capacity),
                "baseline_gap": max(0, demand - base),
            }
        )
    return {
        "base": state(item),
        "inputs": plan.model_dump(),
        "days": rows,
        "peak": max(r["gap"] for r in rows),
        "critical": sum(r["gap"] > 0 for r in rows),
        "baseline": max(r["baseline_gap"] for r in rows),
    }
