"""Extrai contagens e pontos aproximados de hospitais. Não exporta dados cadastrais individuais."""

import hashlib
import json
import sys
from pathlib import Path

import duckdb

SHA = "eea2cae8ead61311f87e3405846e5662df3117b8f545e096589e52493d1e81d4"


def extract(file: Path):
    with file.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != SHA:
            raise ValueError("SHA-256 diferente do publicado pelo Ipea para abril de 2026.")
    with duckdb.connect(
        config={"autoload_known_extensions": "false", "autoinstall_known_extensions": "false"}
    ) as db:
        db.read_parquet(str(file)).create_view("cnes")
        rows = db.execute("""
            SELECT CAST(code_muni AS INTEGER), count(distinct co_cnes),
                   count(*) FILTER (WHERE tp_unidade = 2)
            FROM cnes WHERE co_motivo_desab IS NULL AND date_update=202604
            GROUP BY 1 ORDER BY 1
        """).fetchall()
        result = {str(code): [count, basic, []] for code, count, basic in rows}
        hospitals = db.execute("""
            SELECT CAST(code_muni AS INTEGER), tp_unidade,
                   CASE WHEN coords_source='cnes' THEN lon_cnes ELSE lon_geocodebr END AS lon,
                   CASE WHEN coords_source='cnes' THEN lat_cnes ELSE lat_geocodebr END AS lat
            FROM cnes WHERE date_update=202604 AND co_motivo_desab IS NULL AND tp_unidade IN (5,7)
            ORDER BY 1,2,3,4
        """).fetchall()
    if len(result) != 5571 or sum(r[0] for r in result.values()) != 479574 or len(hospitals) != 6574:
        raise ValueError("Totais de controle divergentes")
    for code, kind, x, y in hospitals:
        if not (-74 < x < -32 and -34 < y < 6):
            raise ValueError("Coordenada inválida")
        result[str(code)][2].append([round(x, 3), round(y, 3), kind])
    return result


if __name__ == "__main__":
    print(json.dumps(extract(Path(sys.argv[1])), separators=(",", ":")))
