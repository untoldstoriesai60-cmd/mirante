"""Recortes públicos gerados pelo mesmo cálculo do Núcleo, sem dados de usuários."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services import prices


def build():
    output = {}
    for key, data in prices.samples().items():
        locations = {r["city"]: r["location"] for r in data["rows"]}
        lots = {}
        for pack in data["packs"]:
            areas = {}
            for city in ["", *sorted(locations)]:
                settings = prices.Filters(
                    source=key, fingerprint=data["fingerprint"], pack=pack, city=city
                )
                report = prices.analyze(data, settings)
                if not report["count"] and city:
                    continue
                areas[city] = {
                    "points": report["points"],
                    "median": (report["summary"] or {}).get("median"),
                    "included": report["included"],
                    "sensitivity": (report["summary"] or {}).get("sensitivity"),
                }
            lots[pack] = areas
        output[key] = {
            "code": data["code"],
            "description": data["description"],
            "fingerprint": data["fingerprint"],
            "start": data["start"],
            "end": data["end"],
            "fetched": data["fetched"],
            "urls": data["urls"],
            "lots": lots,
            "locations": locations,
            "rows": {
                r["id"]: {
                    k: r[k]
                    for k in ("city", "date", "item", "price", "quantity", "office")
                }
                for r in data["rows"]
            },
        }
    return json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    (ROOT / "site/precos/dados.json").write_text(build(), encoding="utf-8")
