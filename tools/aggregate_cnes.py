"""Gera a referência municipal do CNES 2015 publicada pelo Ipea. Uso em docs/solucoes.md."""

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

SHA = "054bbc09218493c25d6363024f723c09921d878172363c6c2d469f150c06480e"


def aggregate(geo, cities):
    if hashlib.sha256(geo.read_bytes()).hexdigest() != SHA:
        raise ValueError("Arquivo diferente do GeoPackage revisado.")
    places = json.loads(cities.read_bytes())
    with sqlite3.connect(geo.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as db:
        rows = db.execute("""SELECT abbrev_state, code_muni, count(distinct code_cnes)
                              FROM cnes_sf_2015 GROUP BY abbrev_state, code_muni ORDER BY 1,2""")
        counts = {(uf, str(code)): n for uf, code, n in rows}
    result = []
    for place in places:
        uf, code = place["UF-sigla"], str(place["municipio-id"])
        result.append([uf, code, place["municipio-nome"], counts.get((uf, code[:6]))])
    if len(counts) != 5570 or sum(r[3] or 0 for r in result) != 360177:
        raise ValueError("Totais de controle divergentes")
    return sorted(result)


if __name__ == "__main__":
    print(
        json.dumps(aggregate(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False, separators=(",", ":"))
    )
