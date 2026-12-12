"""Códigos do IBGE e contagem de estabelecimentos no recorte histórico do CNES."""

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def cities():
    path = Path(__file__).resolve().parents[1] / "seed" / "cnes2015.json"
    return {
        code[:6]: (uf, name, n, code) for uf, code, name, n in json.loads(path.read_text(encoding="utf-8"))
    }


@lru_cache(maxsize=1)
def network():
    path = Path(__file__).resolve().parents[1] / "seed" / "cnes202604.json"
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for code, (uf, name, _, full) in cities().items():
        units, basic, hospitals = snapshot[full]
        values = {
            "hospitais": len(hospitals),
            "gerais": sum(point[2] == 5 for point in hospitals),
            "especializados": sum(point[2] == 7 for point in hospitals),
            "ubs": basic,
            "unidades": units,
        }
        rows.append({"id": code, "name": name, "uf": uf, "values": values, "hospitals": hospitals})
    return rows


def city_code(raw: str) -> str:
    short = raw[:6]
    info = cities().get(short)
    if not info or raw not in (short, info[3]):
        raise ValueError("Código municipal do IBGE inválido.")
    return short
