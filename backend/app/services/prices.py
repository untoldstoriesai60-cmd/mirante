"""Pesquisa exploratória de materiais do Compras.gov.br por apresentação e compra."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from statistics import median, quantiles
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException
from pydantic import Field, model_validator

from ..config import get_settings
from ..models import utcnow
from .territory import STATES
from .twins import Strict

API = "https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial"
EDITION = "compras.material/v1"
METHOD = "mediana-por-compra/v1"
REASONS = {
    "ambiguous": "Mesmo item com vários resultados",
    "unit": "Apresentação incompleta",
    "result": "Resultado ausente ou posterior ao corte",
    "invalid": "Preço ou quantidade não positivos",
    "pack": "Outra apresentação",
    "place": "Outro município",
    "size": "Fora da faixa de quantidade",
    "manual": "Exclusão justificada",
}


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Query(Strict):
    code: str = Field(pattern=r"^[1-9][0-9]{0,8}$")
    uf: str
    start: date
    end: date

    @model_validator(mode="after")
    def check(self):
        if self.uf not in STATES or not 0 <= (self.end - self.start).days <= 365:
            raise ValueError("Selecione uma UF e até 366 dias consecutivos.")
        if self.end > utcnow().date():
            raise ValueError("Use uma data de corte até hoje.")
        return self

    def url(self, page):
        return (
            API
            + "?"
            + urlencode(
                dict(
                    pagina=page,
                    tamanhoPagina=500,
                    tipo="codigoItemCatalogo",
                    codigo=self.code,
                    estado=self.uf,
                    dataCompraInicio=self.start,
                    dataCompraFim=self.end,
                )
            )
        )


class Filters(Strict):
    source: str = Field(pattern=r"^(sp-[0-9]{6}|l[1-9][0-9]{0,15})$")
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    pack: str = Field(min_length=1, max_length=160)
    city: str = Field("", pattern=r"^([0-9]{7})?$")
    minimum: int = Field(0, ge=0, le=1000000000, strict=True)
    maximum: int | None = Field(None, gt=0, le=1000000000, strict=True)
    quantity: int = Field(1, gt=0, le=100000000, strict=True)
    excluded: dict[str, str] = Field(default_factory=dict, max_length=1500)

    @model_validator(mode="after")
    def check(self):
        if self.maximum is not None and self.maximum < self.minimum:
            raise ValueError("A quantidade máxima deve ser maior ou igual à mínima.")
        if any(
            not k.isdigit() or not 5 <= len(v.strip()) <= 240 or "\x00" in v for k, v in self.excluded.items()
        ):
            raise ValueError("Justifique cada exclusão em 5 a 240 caracteres.")
        return self


def number(value):
    n = Decimal(str(value))
    if not n.is_finite() or abs(n) > 10**12 or n.as_tuple().exponent < -8:
        raise ValueError("Número inválido")
    return format(n.normalize(), "f")


def clean(raw, query):
    """Lista positiva. O identificador longo da compra nunca passa por um float no navegador."""

    def label(key):
        return " ".join((raw.get(key) or "").upper().split())

    receipt = str(raw["idCompraItem"])
    row = str(raw["idItemCompra"])
    purchased = date.fromisoformat(raw["dataCompra"])
    result = raw.get("dataResultado")
    if result:
        result = date.fromisoformat(result).isoformat()
    if not (
        str(raw["codigoItemCatalogo"]) == query.code
        and raw["estado"] == query.uf
        and query.start <= purchased <= query.end
        and re.fullmatch("[0-9]{22}", receipt)
        and re.fullmatch("[0-9]{1,18}", row)
        and int(receipt[:-5]) == int(raw["idCompra"])
    ):
        raise ValueError("Identificação ou escopo inconsistente")
    unit = label("nomeUnidadeFornecimento")
    symbol = label("siglaUnidadeFornecimento")
    size = number(raw.get("capacidadeUnidadeFornecimento") or 0)
    measure = label("siglaUnidadeMedida")
    pack = ""
    if unit and symbol and Decimal(size) >= 0:
        if Decimal(size) > 0 and measure:
            pack = f"{unit} ({symbol}) · {size} {measure}"
        elif size == "0" and not measure and symbol not in {"EMB", "PCT", "CX", "FR", "GL", "BOL", "KIT"}:
            pack = f"{unit} ({symbol})"
    return dict(
        id=row,
        item=receipt,
        purchase=receipt[:-5],
        date=purchased.isoformat(),
        result=result,
        pack=pack,
        city=str(raw["codigoMunicipio"]),
        location=label("municipio"),
        office=label("nomeUasg"),
        uasg=str(raw["codigoUasg"]),
        quantity=number(raw["quantidade"]),
        price=number(raw["precoUnitario"]),
    )


def collect(query, fetch, asof):
    rows = []
    hashes = []
    urls = []
    total = None
    descriptions = set()
    for page in range(1, 4):
        url = query.url(page)
        content = fetch(url)
        data = json.loads(content, parse_float=Decimal)
        count = data["totalRegistros"]
        if type(count) is not int or count < 0:
            raise ValueError("Resposta incompleta")
        if count == 0:
            if page > 1:
                raise ValueError("A fonte mudou durante a coleta")
            raise HTTPException(422, "Nenhum item na consulta. Confira o CATMAT, a UF e o período.")
        if count > 1500:
            raise HTTPException(
                422, "Mais de 1.500 resultados. Encurte o período para evitar uma amostra parcial."
            )
        pages = (count + 499) // 500
        result = data["resultado"]
        if (
            total not in (None, count)
            or pages != data["totalPaginas"]
            or len(result) != min(500, count - len(rows))
            or data["paginasRestantes"] != pages - page
        ):
            raise ValueError("Paginação inconsistente")
        total = count
        urls.append(url)
        hashes.append(hashlib.sha256(content).hexdigest())
        for raw in result:
            rows.append(clean(raw, query))
            descriptions.add(" ".join(raw["descricaoItem"].split()))
        if page == pages:
            break
    if len(rows) != total or len({r["id"] for r in rows}) != total or len(descriptions) != 1:
        raise ValueError("Lote incompleto, repetido ou com descrições distintas")
    rows.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    repeated = Counter(r["item"] for r in rows)
    for r in rows:
        r["issue"] = (
            "ambiguous"
            if repeated[r["item"]] > 1
            else "unit"
            if not r["pack"]
            else "result"
            if not r["result"] or r["result"] > query.end.isoformat()
            else "invalid"
            if min(Decimal(r["price"]), Decimal(r["quantity"])) <= 0
            else ""
        )
    packs = Counter(r["pack"] for r in rows if not r["issue"])
    if not packs:
        raise HTTPException(
            422, "A consulta não trouxe apresentações comparáveis com resultado até a data de corte."
        )
    payload = dict(
        format=EDITION,
        **query.model_dump(mode="json"),
        description=descriptions.pop(),
        packs=dict(packs.most_common()),
        rows=rows,
    )
    return dict(**payload, urls=urls, hashes=hashes, fetched=asof, fingerprint=digest(payload))


def online(query):
    settings = get_settings()
    try:
        with httpx.Client(
            timeout=min(settings.http_timeout, 30), headers={"User-Agent": settings.user_agent}
        ) as client:
            return collect(
                query, lambda url: client.get(url).raise_for_status().content, utcnow().isoformat()
            )
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as error:
        raise HTTPException(
            502, "O Compras.gov.br não respondeu com um lote completo e consistente. Nada foi salvo."
        ) from error


@lru_cache(maxsize=1)
def samples():
    return json.loads((Path(__file__).resolve().parents[1] / "seed" / "precos.json").read_bytes())


def sensitivity(groups, prices):
    # Para uma sequência ordenada, tirar o maior dá a menor mediana possível.
    # Tirar o menor dá a maior. Assim cobrimos todas as remoções em duas passagens.
    entries = [Decimal(row["price"]) for group in groups.values() for row in group]
    return dict(
        by_item=format(median(entries), "f"),
        without_one=(
            [format(median(prices[:-1]), "f"), format(median(prices[1:]), "f")] if len(prices) > 3 else None
        ),
    )


def analyze(data, filters):
    if data["fingerprint"] != filters.fingerprint:
        raise HTTPException(409, "A fonte mudou. Reabra a pesquisa antes de continuar.")
    if filters.pack not in data["packs"]:
        raise HTTPException(422, "Apresentação indisponível nesta fonte.")
    if filters.city and not any(r["city"] == filters.city for r in data["rows"]):
        raise HTTPException(422, "Município ausente neste lote.")
    excluded = dict(filters.excluded)
    reasons = {}
    groups = defaultdict(list)
    for row in data["rows"]:
        key = row["id"]
        n = Decimal(row["quantity"])
        issue = row["issue"]
        if not issue:
            if row["pack"] != filters.pack:
                issue = "pack"
            elif filters.city and filters.city != row["city"]:
                issue = "place"
            elif n < filters.minimum or (filters.maximum is not None and n > filters.maximum):
                issue = "size"
            elif key in excluded:
                excluded.pop(key)
                issue = "manual"
        if issue:
            reasons[key] = issue
        else:
            groups[row["purchase"]].append(row)
    if excluded:
        raise HTTPException(422, "A exclusão deve corresponder a uma linha elegível.")
    points = []
    for purchase, items in groups.items():
        price = median([Decimal(x["price"]) for x in items])
        points.append((price, purchase, [x["id"] for x in items]))
    points.sort()
    prices = [p[0] for p in points]
    warnings = []
    summary = None
    if len(prices) >= 3:
        center = median(prices)
        summary = dict(
            low=format(prices[0], "f"),
            high=format(prices[-1], "f"),
            median=format(center, "f"),
            mean=format(
                (sum(prices) / len(prices)).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP), "f"
            ),
            sensitivity=sensitivity(groups, prices),
            total=str((center * filters.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        )
        if len(prices) >= 4:
            q1, _, q3 = quantiles(prices, method="inclusive")
            fence = Decimal("1.5") * (q3 - q1)
            warnings = [
                key for price, _, ids in points if not q1 - fence <= price <= q3 + fence for key in ids
            ]
    return dict(
        method=METHOD,
        summary=summary,
        included=len(data["rows"]) - len(reasons),
        count=len(points),
        reasons=reasons,
        counts=dict(Counter(reasons.values())),
        warnings=warnings,
        points=[dict(price=format(p, "f"), purchase=k, ids=ids) for p, k, ids in points],
    )
