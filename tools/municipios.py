"""Prepara a referência municipal offline do Atlas. Veja docs/municipios.md."""

import hashlib
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import duckdb
import shapely

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "backend/app/seed"
GEO = ROOT / "frontend/public/municipios"
SHA = "ff04dfce55b7b90293a9bceccf1b9c79de27666f9f1277b3568818296ddb5e9d"
TOTAL = {2025: 213421037, 2026: 214211951}


def write(file, data):
    file.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def population(path, year, codes):
    table = json.loads((path / f"pop{year % 100}").read_bytes())[0]
    if table["id"] != "9324":
        raise ValueError("Variável de população incorreta.")
    series = table["resultados"][0]["series"]
    result = {row["localidade"]["id"]: int(row["serie"][str(year)]) for row in series}
    if (
        len(series) != len(codes)
        or result.keys() != codes
        or min(result.values()) < 1
        or sum(result.values()) != TOTAL[year]
    ):
        raise ValueError(f"Confira a revisão do IBGE para {year}.")
    return result


def shapes(file, mapshaper):
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA:
            raise ValueError("Confira o arquivo do Ipea/geobr.")
    with duckdb.connect(
        config={"autoload_known_extensions": False, "autoinstall_known_extensions": False}
    ) as db:
        db.execute("SET enable_geoparquet_conversion=false")
        db.read_parquet(str(file)).create_view("borders")
        rows = db.execute("""
            SELECT CAST(code_muni AS INTEGER),geometry FROM borders
            WHERE year=2025 AND code_muni NOT IN (4300001,4300002)
            ORDER BY 1
        """).fetchall()
    features = [
        {
            "type": "Feature",
            "properties": {"id": str(code)},
            "geometry": shapely.geometry.mapping(shapely.from_wkb(wkb)),
        }
        for code, wkb in rows
    ]
    with tempfile.TemporaryDirectory() as tmp:
        write(Path(tmp) / "shape.geojson", {"type": "FeatureCollection", "features": features})
        subprocess.run(
            [
                mapshaper,
                "shape.geojson",
                "-snap",
                "interval=0.0004",
                "-clean",
                "-simplify",
                "7%",
                "keep-shapes",
                "-clean",
                "-o",
                "format=geojson",
                "precision=0.0001",
                "smooth.geojson",
            ],
            cwd=tmp,
            check=True,
        )
        data = json.loads((Path(tmp) / "smooth.geojson").read_bytes())["features"]
    return data


def prepare(path, mapshaper):
    codes = {c: uf for uf, c, *_ in json.loads((SEED / "cnes2015.json").read_bytes())}
    regional = {str(r["municipio-id"]): r for r in json.loads((path / "locality").read_bytes())}
    if len(codes) != 5571 or regional.keys() != codes.keys():
        raise ValueError("Códigos municipais incompatíveis.")
    old, now = [population(path, y, codes.keys()) for y in TOTAL]
    meta = {}
    for code, uf in sorted(codes.items()):
        city = regional[code]
        if uf != city["UF-sigla"]:
            raise ValueError("UF incompatível.")
        meta[code] = [old[code], now[code], str(city["regiao-imediata-id"]), city["regiao-imediata-nome"]]
    data = shapes(path / "geo25", mapshaper)
    if len(data) != len(codes) or {f["properties"]["id"] for f in data} != codes.keys():
        raise ValueError("Cobertura incompleta da malha.")
    by_state = defaultdict(list)
    for f in data:
        geo = shapely.geometry.shape(f["geometry"])
        if not geo.is_valid:
            geo = geo.buffer(0)
            f["geometry"] = shapely.geometry.mapping(geo)
        if geo.is_empty or not geo.is_valid or geo.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"Geometria inválida. {f['properties']}")
        by_state[codes[f["properties"]["id"]]].append(f)
    GEO.mkdir(parents=True, exist_ok=True)
    for uf, collection in by_state.items():
        write(GEO / (uf + ".geojson"), {"type": "FeatureCollection", "features": collection})
    write(SEED / "municipios.json", meta)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), sys.argv[2])
