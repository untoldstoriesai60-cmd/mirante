"""Publicação estática sem conexão com o banco. Só usa referências públicas versionadas."""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.municipal import EDITION, territory  # noqa: E402
from app.services.territory import STATES  # noqa: E402


def save(file, data):
    file.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def publish():
    target = ROOT / "site/atlas/dados"
    target.mkdir(parents=True, exist_ok=True)
    for uf in sorted(STATES):
        data = territory(uf)
        save(target / (uf + ".json"), data)
        shutil.copyfile(
            ROOT / "frontend/public/municipios" / (uf + ".geojson"),
            target / (uf + ".geojson"),
        )
    save(target / "estados.json", dict(sorted(STATES.items())))
    cities = [row for row in territory("PA")["rows"] if row["hospitals"] == 0]
    fields = ("population", "previous", "units", "general", "specialized", "basic")
    save(
        ROOT / "biblioteca/para-sem-hospitais.json",
        {
            "format": "mirante.municipios/v2",
            "edition": EDITION,
            "criteria": {
                "uf": "PA",
                "regiao": "",
                "medida": "population",
                "regra": "none",
                "min": 0,
            },
            "ids": sorted(row["id"] for row in cities),
            "values": {row["id"]: {key: row[key] for key in fields} for row in cities},
        },
    )


if __name__ == "__main__":
    publish()
