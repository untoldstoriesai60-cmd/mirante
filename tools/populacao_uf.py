"""Converte a tabela 6579 do SIDRA na série temporal local do globo."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.seed.base_data import UFS  # noqa: E402


def convert(path):
    (table,) = json.loads(Path(path).read_bytes())
    assert table["id"] == "9324" and table["unidade"] == "Pessoas"
    (result,) = table["resultados"]
    by_code = {int(row["localidade"]["id"]): row["serie"] for row in result["series"]}
    assert len(result["series"]) == len(by_code) == 27
    years = sorted(by_code[35])
    states = {}
    for uf, code, name, *_ in UFS:
        series = by_code[code]
        assert sorted(series) == years
        values = [int(series[year]) for year in years]
        assert min(values) > 0
        states[uf] = {"name": name, "values": values}
    assert (
        years[-1] == "2026"
        and sum(x["values"][-1] for x in states.values()) == 214211951
    )
    return {"years": [int(y) for y in years], "states": states}


if __name__ == "__main__":
    target = ROOT / "frontend/src/lib/populacao-uf.json"
    target.write_text(
        json.dumps(convert(sys.argv[1]), ensure_ascii=False) + "\n", encoding="utf-8"
    )
