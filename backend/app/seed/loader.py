"""Carrega a ontologia padrão e o grafo de base (regiões, UFs, biomas, portos, usinas, corredores)."""

import json
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Agent, Entity, EntityType
from ..services.store import upsert_entity, upsert_relation
from . import base_data as B

log = logging.getLogger(__name__)
SEED = "seed:mirante"


def load_ontology(db: Session) -> int:
    data = json.loads((Path(__file__).parent / "ontology.json").read_text(encoding="utf-8"))
    for t in data["types"]:
        if db.get(EntityType, t["key"]) is not None:
            continue
        et = EntityType(key=t["key"])
        et.label, et.description = t["label"], t.get("description", "")
        et.icon, et.color = t.get("icon", "circle"), t.get("color", "#64748b")
        et.properties_schema, et.actions = t.get("properties_schema", {}), t.get("actions", [])
        et.markings = t.get("markings", [])
        db.add(et)
    db.flush()
    return len(data["types"])


def relation_kinds() -> dict[str, str]:
    data = json.loads((Path(__file__).parent / "ontology.json").read_text(encoding="utf-8"))
    return data["relation_kinds"]


def load_base_graph(db: Session) -> None:
    upsert_entity(db, "pais:BR", "pais", "Brasil", description="República Federativa do Brasil",
                  properties={"iso3": "BRA", "capital": "Brasília"}, lat=-14.235, lon=-51.925, source=SEED)
    for sigla, nome in B.REGIOES:
        upsert_entity(db, f"regiao:{sigla}", "regiao", f"Região {nome}", properties={"sigla": sigla}, source=SEED)
        upsert_relation(db, f"regiao:{sigla}", "pais:BR", "pertence_a", source=SEED)
    db.flush()
    for sigla, cod, nome, _reg, capital, lat, lon in B.UFS:
        upsert_entity(db, f"uf:{sigla}", "uf", nome, description=f"{nome} ({sigla}), capital {capital}",
                      properties={"sigla": sigla, "codigo_ibge": cod, "capital": capital},
                      tags=[sigla], lat=lat, lon=lon, source=SEED)
    db.flush()
    for sigla, _cod, _n, reg, *_ in B.UFS:
        upsert_relation(db, f"uf:{sigla}", f"regiao:{reg}", "pertence_a", source=SEED)
    for a, vizinhos in B.FRONTEIRAS.items():
        for b in vizinhos:
            if a < b:
                upsert_relation(db, f"uf:{a}", f"uf:{b}", "faz_fronteira", source=SEED)
    for key, nome, area, ufs in B.BIOMAS:
        upsert_entity(db, f"bioma:{key}", "bioma", nome, properties={"area_km2": area}, source=SEED)
        db.flush()
        for uf in ufs:
            upsert_relation(db, f"bioma:{key}", f"uf:{uf}", "abrange", source=SEED)
    for key, nome, uf, lat, lon, perfil in B.PORTOS:
        upsert_entity(db, f"porto:{key}", "porto", nome, properties={"uf": uf, "perfil": perfil},
                      lat=lat, lon=lon, tags=["logistica"], source=SEED)
        db.flush()
        upsert_relation(db, f"porto:{key}", f"uf:{uf}", "localizado_em", source=SEED)
    for key, nome, tipo, uf, lat, lon, mw, fonte in B.USINAS:
        upsert_entity(db, f"usina:{key}", "usina", nome,
                      properties={"tipo": tipo, "uf": uf, "potencia_mw": mw, "fonte": fonte, "fase": "Operação"},
                      lat=lat, lon=lon, tags=["energia", fonte.lower()], source=SEED)
        db.flush()
        upsert_relation(db, f"usina:{key}", f"uf:{uf}", "localizado_em", source=SEED)
    for key, nome, modal, km, nos in B.CORREDORES:
        upsert_entity(db, f"corredor:{key}", "corredor", nome, properties={"modal": modal, "extensao_km": km},
                      tags=["logistica", modal], source=SEED)
        db.flush()
        for i, no in enumerate(nos):
            upsert_relation(db, f"corredor:{key}", no, "conecta", properties={"ordem": i}, source=SEED)
    for sigla, nome, site, regula in B.ORGAOS:
        upsert_entity(db, f"orgao:{sigla}", "orgao", nome, properties={"sigla": sigla, "site": site},
                      tags=[sigla], source=SEED)
        db.flush()
        upsert_relation(db, f"orgao:{sigla}", "pais:BR", "fornece_dados", source=SEED)
        for tipo in regula:
            for ent in db.scalars(select(Entity).where(Entity.type_key == tipo)):
                upsert_relation(db, f"orgao:{sigla}", ent.id, "regula", source=SEED)
    db.flush()


DEFAULT_AGENTS = [
    {
        "name": "Analista de Riscos de Infraestrutura",
        "description": "Avalia exposição de usinas, portos e corredores a queimadas, sismos e eventos naturais.",
        "system_prompt": (
            "Você é um analista de riscos de infraestrutura crítica no Brasil. Use as ferramentas para "
            "consultar ativos, eventos próximos e scores de risco. Seja objetivo, cite números e fontes "
            "(INPE, USGS, NASA EONET) e termine com recomendações práticas."
        ),
        "tools": ["buscar_entidades", "risco_ativo", "ranking_riscos", "eventos_recentes"],
    },
    {
        "name": "Economista Macro",
        "description": "Interpreta indicadores do Banco Central, IBGE e Banco Mundial e simula choques.",
        "system_prompt": (
            "Você é um economista que acompanha a conjuntura brasileira. Consulte séries de indicadores e "
            "simule cenários macro quando útil. Explique premissas e limitações dos modelos."
        ),
        "tools": ["serie_indicador", "listar_indicadores", "simular_cenario_macro"],
    },
    {
        "name": "Planejador Logístico",
        "description": "Analisa a rede de corredores e portos e o impacto de interrupções.",
        "system_prompt": (
            "Você é um planejador logístico. Use o grafo de conhecimento para avaliar rotas, centralidade e o "
            "impacto de interrupções em portos e corredores."
        ),
        "tools": ["buscar_entidades", "vizinhanca_grafo", "simular_interrupcao_logistica"],
    },
]


def seed_all(db: Session) -> None:
    from ..services import platform_seed, security

    security.seed_markings(db)
    load_ontology(db)
    platform_seed.seed(db)
    if (db.scalar(select(func.count()).select_from(Entity)) or 0) == 0:
        log.info("Banco vazio: carregando grafo de base")
        load_base_graph(db)
    if (db.scalar(select(func.count()).select_from(Agent)) or 0) == 0:
        for a in DEFAULT_AGENTS:
            db.add(Agent(**a))
    db.commit()
