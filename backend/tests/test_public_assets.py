"""Os arquivos locais e a aplicação publicada devem representar os mesmos dados."""

import json
import runpy
from pathlib import Path

from app.services.municipal import territory

ROOT = Path(__file__).resolve().parents[2]


def test_public_workshop_matches_application():
    build = runpy.run_path(str(ROOT / "tools/oficina.py"))["build"]
    assert build() == (ROOT / "site/defesa/index.html").read_text(encoding="utf-8")


def test_globe_matches_municipal_data():
    series = json.loads((ROOT / "frontend/src/lib/populacao-uf.json").read_bytes())
    years = series["years"]
    assert years == [y for y in range(2001, 2027) if y not in (2007, 2010, 2022, 2023)]
    assert len(series["states"]) == 27
    for uf, state in series["states"].items():
        total = territory(uf)["total"]
        assert len(state["values"]) == len(years)
        assert state["values"][-2:] == [total["previous"], total["population"]]
    assert sum(s["values"][-1] for s in series["states"].values()) == 214_211_951


def test_public_prices_use_the_same_ledger():
    build = runpy.run_path(str(ROOT / "tools/mostruario_precos.py"))["build"]
    data = (ROOT / "site/precos/dados.json").read_text(encoding="utf-8")
    assert build() == data
    paper = json.loads(data)["sp-461889"]["lots"]["EMBALAGEM (EMB) · 500 FL"]
    assert paper["3509502"]["median"] == "19.85" and paper[""]["median"] == "19.96"


def test_public_situation_matches_application():
    build = runpy.run_path(str(ROOT / "tools/sala.py"))["build"]
    assert build() == (ROOT / "site/defesa/sala/index.html").read_text(encoding="utf-8")


def test_readiness_tour_matches_released_snapshots():
    from app.services import readiness as r

    base = ROOT / "site/defesa/prontidao"
    sample = json.loads((base / "mirante-continuidade.json").read_bytes())
    assert sample["mode"] == "health" and sample["status"] == "closed"
    assert len(sample["frames"]) == len(r.EXERCISES["health"]["stages"])
    for i, frame in enumerate(sample["frames"]):
        expected = r.snapshot(None, None, "health", i, [])
        assert frame == expected | {"at": frame["at"]}
        assert sample["graphs"][i] == r.graph(frame, sample["events"])
    first = sample["frames"][0]
    event = next(e for e in sample["events"] if e["kind"] == "report")
    claims = r.Claims(rows=event["rows"])
    assert r.grade(first, claims) == event["evaluation"]
    assert claims.rows[0].gap == 24
    claims.rows[0].gap = 0
    assert r.grade(first, claims)["score"] == 75
    assert sample["frames"][-1]["rows"][-1]["gap"] == 25
