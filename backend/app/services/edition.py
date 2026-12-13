"""Edição da instalação: segmento, produtos e módulos ligados.

O mesmo código atende governo e empresas. Cada instalação diz para quem foi entregue e o que foi contratado.
O servidor recusa as rotas dos módulos desligados e o frontend esconde as telas correspondentes.

Como o código é Apache-2.0, isto organiza cada entrega. Não é uma trava de licença.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..config import get_settings

SEGMENTS = {
    "governo": "Governo",
    "empresas": "Empresas",
}

PRODUCTS = {
    "atlas": "Atlas",
    "nucleo": "Núcleo",
    "ia": "IA",
    "infra": "Infra",
    "defesa": "Defesa",
    "saude": "Saúde",
}

GOV = frozenset({"governo"})
ALL = frozenset(SEGMENTS)


@dataclass(frozen=True)
class Module:
    key: str
    name: str
    product: str
    paths: tuple[str, ...]
    api: tuple[str, ...] = ()
    segments: frozenset[str] = ALL
    note: str = ""
    _patterns: tuple[re.Pattern[str], ...] = field(default=(), init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_patterns", tuple(re.compile(p) for p in self.api))

    def matches(self, path: str) -> bool:
        return any(p.search(path) for p in self._patterns)


# Módulos que podem ser desligados um a um. O restante de cada produto segue o produto.
MODULES: tuple[Module, ...] = (
    Module("cop", "Quadro operacional", "defesa", ("/defesa/cop",), (r"^/api/cop(/|$)",), GOV,
           "Trilhas, alertas, rotas e pedidos de observação por satélite."),
    Module("abrigos", "Sala de situação e turnos", "defesa", ("/defesa/sala", "/defesa/turnos"),
           (r"^/api/projects/[^/]+/shelter-plans(/|$)",), GOV, "Planos de abrigo e passagem de turno."),
    Module("exercicios", "Oficina humanitária", "defesa", ("/defesa", "/defesa/rodadas"),
           (r"^/api/projects/[^/]+/relief-exercises(/|$)",), GOV, "Exercícios de resposta e rodadas de revisão."),
    Module("posto", "Posto de comando na borda", "defesa", ("/defesa/posto",), (r"^/api/posto-demo(/|$)",), GOV,
           "Cenário de posto de comando sem internet: IA local governada, fila de mudanças e sincronização."),
    Module("prontidao", "Prontidão institucional", "defesa", ("/defesa/prontidao",), (), GOV,
           "Quadro de prontidão. A ontologia de continuidade, no Núcleo, continua disponível."),
    Module("precos", "Pesquisa de preços", "nucleo", ("/nucleo/precos", "/ia/laboratorio"),
           (r"^/api/projects/[^/]+/research(/|$)",), GOV,
           "Pesquisa de preços para contratações públicas (IN SEGES/ME nº 65/2021)."),
    Module("hospital", "Operação hospitalar", "saude",
           ("/saude", "/saude/leitos", "/saude/alocacao", "/saude/altas", "/saude/cirurgias", "/saude/escala",
            "/saude/integracao"),
           (r"^/api/hospital(/|$)",), ALL,
           "Central de leitos, alocação, regulação, altas, centro cirúrgico, escala de enfermagem e integração HL7."),
    Module("rede_saude", "Rede de saúde", "saude", ("/saude/rede",), (r"^/api/saude-rede(/|$)",), ALL,
           "Visão agregada de vários hospitais, sem dados de pacientes, para secretarias e redes."),
)
MODULE_BY_KEY = {m.key: m for m in MODULES}


@dataclass(frozen=True)
class Edition:
    key: str
    name: str
    segment: str
    products: tuple[str, ...]
    description: str


EDITIONS: dict[str, Edition] = {e.key: e for e in (
    Edition("completa", "Completa (demonstração)", "governo", tuple(PRODUCTS),
            "Todos os produtos ligados, para avaliação e desenvolvimento."),
    Edition("governo", "Governo", "governo", ("atlas", "nucleo", "ia", "infra"),
            "Prefeituras, estados, órgãos de controle e de política pública."),
    Edition("defesa", "Defesa e defesa civil", "governo", ("atlas", "nucleo", "ia", "infra", "defesa"),
            "Governo com o produto Defesa: quadro operacional, abrigos, exercícios e prontidão."),
    Edition("empresas", "Empresas", "empresas", ("atlas", "nucleo", "ia", "infra"),
            "Integração de dados, investigação de terceiros, risco territorial e IA para empresas."),
    Edition("saude_publica", "Saúde pública", "governo", ("atlas", "nucleo", "ia", "infra", "saude"),
            "Secretarias de saúde e hospitais da administração pública: operação hospitalar e visão da rede."),
    Edition("hospitais", "Hospitais privados e filantrópicos", "empresas", ("nucleo", "ia", "infra", "saude"),
            "Hospitais de direito privado, inclusive os filantrópicos que atendem o SUS."),
)}


def _split(value: str) -> list[str]:
    return [v.strip().lower() for v in (value or "").split(",") if v.strip()]


@dataclass(frozen=True)
class Installation:
    edition: Edition
    customer: str
    products: tuple[str, ...]
    modules_off: frozenset[str]

    @property
    def segment(self) -> str:
        return self.edition.segment

    def product_on(self, product: str) -> bool:
        return product in self.products

    def module_on(self, key: str) -> bool:
        m = MODULE_BY_KEY[key]
        return (self.product_on(m.product) and self.segment in m.segments and key not in self.modules_off)

    def blocked_module(self, path: str) -> Module | None:
        for m in MODULES:
            if m.api and m.matches(path) and not self.module_on(m.key):
                return m
        return None

    def describe(self) -> dict[str, Any]:
        return {
            "edicao": self.edition.key,
            "edicao_nome": self.edition.name,
            "edicao_descricao": self.edition.description,
            "segmento": self.segment,
            "segmento_nome": SEGMENTS[self.segment],
            "cliente": self.customer,
            "produtos": list(self.products),
            "modulos": [{"chave": m.key, "nome": m.name, "produto": m.product, "telas": list(m.paths),
                         "ligado": self.module_on(m.key), "segmentos": sorted(m.segments), "nota": m.note}
                        for m in MODULES],
            "telas_desligadas": sorted({p for m in MODULES if not self.module_on(m.key) for p in m.paths}),
            "edicoes": [{"chave": e.key, "nome": e.name, "segmento": e.segment, "produtos": list(e.products),
                         "descricao": e.description} for e in EDITIONS.values()],
        }


class EditionError(ValueError):
    pass


def resolve(edition: str, customer: str = "", products: str = "", modules_off: str = "") -> Installation:
    ed = EDITIONS.get((edition or "completa").strip().lower())
    if ed is None:
        raise EditionError(f"Edição desconhecida: {edition!r}. Use uma de: {', '.join(EDITIONS)}.")
    chosen = _split(products) or list(ed.products)
    unknown = [p for p in chosen if p not in PRODUCTS]
    if unknown:
        raise EditionError(f"Produto desconhecido: {', '.join(unknown)}. Use: {', '.join(PRODUCTS)}.")
    if ed.segment != "governo" and "defesa" in chosen:
        raise EditionError("O produto Defesa só pode ser ligado em instalações do segmento governo.")
    off = _split(modules_off)
    bad = [m for m in off if m not in MODULE_BY_KEY]
    if bad:
        raise EditionError(f"Módulo desconhecido: {', '.join(bad)}. Use: {', '.join(MODULE_BY_KEY)}.")
    ordered = tuple(p for p in PRODUCTS if p in chosen)
    return Installation(ed, (customer or "").strip()[:120], ordered, frozenset(off))


def current() -> Installation:
    s = get_settings()
    return resolve(s.edicao, s.cliente, s.produtos, s.modulos_desligados)
