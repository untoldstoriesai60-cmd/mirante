"""Perfil municipal. As taxas usam a população total da mesma seleção."""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .cities import cities, network

EDITION = "IBGE 2025/2026 · CNES 04/2026 · Ipea/geobr v2.0.0"


def aggregate(rows):
    result = {
        key: sum(row[key] for row in rows)
        for key in ("previous", "population", "hospitals", "basic", "units")
    }
    result.update(count=len(rows), without=sum(row["hospitals"] == 0 for row in rows))
    return rates(result)


def rates(r):
    r.update(
        growth=round((r["population"] / r["previous"] - 1) * 100, 3),
        hospitals100k=round(r["hospitals"] * 100000 / r["population"], 3),
        basic10k=round(r["basic"] * 10000 / r["population"], 3),
    )
    return r


@lru_cache(maxsize=1)
def profiles():
    metadata = json.loads((Path(__file__).resolve().parents[1] / "seed" / "municipios.json").read_bytes())
    output = {}
    for city in network():
        full = cities()[city["id"]][3]
        previous, population, region, name = metadata[full]
        n = city["values"]
        output[full] = rates(
            dict(
                id=full,
                uf=city["uf"],
                name=city["name"],
                region=region,
                regionName=name,
                previous=previous,
                population=population,
                hospitals=n["hospitais"],
                basic=n["ubs"],
                general=n["gerais"],
                specialized=n["especializados"],
                units=n["unidades"],
            )
        )
    return output


@lru_cache(maxsize=27)
def territory(uf):
    rows = [r for r in profiles().values() if r["uf"] == uf]
    regions = defaultdict(list)
    for row in rows:
        regions[row["region"]].append(row)
    return {
        "uf": uf,
        "edition": EDITION,
        "rows": rows,
        "total": aggregate(rows),
        "regions": {key: aggregate(group) for key, group in regions.items()},
        "country": aggregate(list(profiles().values())),
    }
