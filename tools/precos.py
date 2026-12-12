"""Reproduz o recorte de materiais de SP para demonstração local."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.prices import Query, online

if __name__ == "__main__":
    result = {}
    for code in ["461889", "267778", "269603", "269943"]:
        query = Query(code=code, uf="SP", start="2026-01-01", end="2026-09-30")
        result["sp-" + code] = online(query)
    (ROOT / "backend/app/seed/precos.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
