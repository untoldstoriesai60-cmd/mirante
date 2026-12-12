"""Contagem diária de UASGs ativas. Não persiste nomes nem identificadores individuais."""

from datetime import UTC, datetime

from ..services.store import ensure_indicator, upsert_observations
from ..services.territory import STATES
from .base import IngestContext

URL = "https://dadosabertos.compras.gov.br/modulo-uasg/1_consultarUasg"


def uasg(ctx: IngestContext, params: dict):
    uf = str(params.get("uf", "")).strip().upper()
    if uf not in STATES:
        raise ValueError("Informe uma UF.")
    codes = set()
    cities = set()
    missing = 0
    total = pages = None
    page = 1
    while True:
        data = ctx.get_json(URL, params={"pagina": page, "siglaUf": uf, "statusUasg": "true"})
        if page == 1:
            total, pages = data["totalRegistros"], data["totalPaginas"]
            if (
                not isinstance(pages, int)
                or not 1 <= pages <= 100
                or not isinstance(total, int)
                or total <= 0
            ):
                raise ValueError("Paginação inválida no Compras.gov.br.")
        if (
            data["totalRegistros"] != total
            or data["totalPaginas"] != pages
            or data["paginasRestantes"] != pages - page
            or not data["resultado"]
        ):
            raise ValueError("A paginação mudou durante a coleta. Repita a consulta.")
        for item in data["resultado"]:
            code = item["codigoUasg"]
            if item["siglaUf"] != uf or not code or code in codes or item["statusUasg"] is not True:
                raise ValueError("UASG repetida ou incompatível com o recorte.")
            codes.add(code)
            if city := item.get("codigoMunicipioIbge"):
                cities.add(city)
            else:
                missing += 1
        if page == pages:
            break
        page += 1
    if len(codes) != total:
        raise ValueError("Contagem incompleta de UASGs.")
    key = "compras.uasg_ativas"
    day = datetime.now(UTC).date()
    ensure_indicator(
        ctx.db,
        key,
        "Unidades de serviços gerais ativas no Compras.gov.br",
        unit="UASGs",
        source="Compras.gov.br",
        frequency="diária",
        description="Unidades distintas na UF no dia da consulta UTC. Não mede compras ou pagamentos.",
    )
    upsert_observations(ctx.db, key, [("uf:" + uf, day, total)])
    return {
        "uf": uf,
        "observacoes": 1,
        "unidades": total,
        "municipios_identificados": len(cities),
        "sem_municipio": missing,
        "paginas": pages,
        "indicador": key,
    }
