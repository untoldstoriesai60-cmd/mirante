"""Confere o SHA-256 e repete a aritmética das linhas aceitas. Usa só a biblioteca padrão."""

import argparse
import hashlib
import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def verify(memory, expected):
    payload = memory["payload"]
    if (
        memory["kind"] != "study"
        or digest(payload) != expected
        or expected != memory["digest"]
    ):
        raise ValueError("Identificação da memória divergente.")
    batch, filters, result = payload["batch"], payload["filters"], payload["analysis"]
    body = {
        k: v
        for k, v in batch.items()
        if k not in {"fingerprint", "fetched", "hashes", "urls"}
    }
    if (
        digest(body) != batch["fingerprint"]
        or batch["fingerprint"] != filters["fingerprint"]
    ):
        raise ValueError("Edição do lote divergente.")
    if result["method"] != "mediana-por-compra/v1":
        raise ValueError("Método não suportado.")
    groups = defaultdict(list)
    for row in batch["rows"]:
        if row["id"] not in result["reasons"]:
            groups[row["purchase"]].append(Decimal(row["price"]))
    if (
        len(groups) < 3
        or len(groups) != result["count"]
        or sum(map(len, groups.values())) != result["included"]
    ):
        raise ValueError("Contagem de itens ou compras divergente.")
    center = median(median(values) for values in groups.values())
    total = (center * filters["quantity"]).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    summary = result["summary"]
    if center != Decimal(summary["median"]) or total != Decimal(summary["total"]):
        raise ValueError("Mediana ou total divergente.")
    return len(groups), center, total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "arquivo", type=Path, help="JSON completo exportado em Memórias"
    )
    parser.add_argument(
        "sha256", help="SHA-256 da memória obtido por um canal de confiança"
    )
    args = parser.parse_args()
    try:
        if args.arquivo.stat().st_size > 16 * 1024 * 1024:
            parser.error("Arquivo maior que 16 MB.")
        n, price, cost = verify(json.loads(args.arquivo.read_bytes()), args.sha256)
    except (
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        ArithmeticError,
        RecursionError,
    ) as exc:
        parser.error(f"Não foi possível confirmar a memória. {exc}")
    print(
        f"SHA-256 e cálculo conferidos · {n} compras · mediana {price:f} BRL · total {cost:f} BRL"
    )
    print(
        "A conferência parte das exclusões registradas. Revise a fonte e os critérios separadamente."
    )
