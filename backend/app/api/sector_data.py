"""Recortes nacionais somente com valores agregados e referências a objetos públicos."""

import csv
import hashlib
import io
import json
import math
import re
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..models import Entity, Event, HealthBatch, Observation, utcnow
from ..services import incidents
from ..services.cities import cities, city_code, network
from ..services.provenance import iso
from ..services.territory import STATES
from ..services.twins import Strict, manifest
from .studio import _commit, _get

router = APIRouter(prefix="/api/projects/{project_id}")
HEALTH = {
    "unidades": "Estabelecimentos",
    "leitos": "Leitos",
    "leitos_sus": "Leitos SUS",
    "profissionais": "Profissionais",
    "equipamentos": "Equipamentos",
    "internacoes": "Internações",
    "gastos": "Gastos (R$)",
    "casos": "Casos notificados",
    "populacao": "População",
}


class Upload(Strict):
    source: str = Field(min_length=3, max_length=150)
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    csv: str = Field(min_length=5, max_length=1_000_000)


def parse_upload(raw):
    rows = []
    seen = set()
    reader = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), delimiter=";", strict=True)
    fields = reader.fieldnames or []
    if (
        len(fields) < 2
        or len(set(fields)) != len(fields)
        or "municipio" not in fields
        or set(fields) - {"municipio", *HEALTH}
    ):
        raise ValueError("Use os campos do modelo, separados por ponto e vírgula. Apenas totais municipais.")
    for i, row in enumerate(reader, 2):
        if None in row or None in row.values():
            raise ValueError(f"Linha {i} com número incorreto de colunas.")
        raw_code = row.pop("municipio").strip()
        try:
            code = city_code(raw_code)
        except ValueError as exc:
            raise ValueError(f"Linha {i}. {exc}") from exc
        if code in seen:
            raise ValueError(f"Município repetido na linha {i}.")
        seen.add(code)
        vals = {}
        for k, v in row.items():
            if not v.strip():
                continue
            v = v.strip().replace(",", ".")
            if not re.fullmatch(r"[0-9]{1,13}(?:[.][0-9]{1,2})?" if k == "gastos" else r"[0-9]{1,9}", v):
                raise ValueError(f"Valor inválido para {k} na linha {i}.")
            vals[k] = float(v) if k == "gastos" else int(v)
        if not vals or vals.get("leitos_sus", 0) > vals.get("leitos", math.inf):
            raise ValueError(f"Confira os totais da linha {i}.")
        if vals.get("populacao") and "leitos" in vals:
            vals["cobertura"] = round(vals["leitos"] * 1000 / vals["populacao"], 2)
        uf, name, _, _ = cities()[code]
        rows.append({"id": code, "name": name, "uf": uf, "values": vals})
    if not rows:
        raise ValueError("O arquivo está vazio.")
    return sorted(rows, key=lambda r: r["id"])


@router.post("/health-batches")
def import_health(
    project_id: int,
    body: Upload,
    commit: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require("analyst")),
):
    incidents.access(db, project_id, user, write=True)
    if body.period > date.today().strftime("%Y-%m") or body.period < "1900-01":
        raise HTTPException(422, "Confira o mês de referência.")
    try:
        rows = parse_upload(body.csv)
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
    digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    batch = HealthBatch(
        project_id=project_id,
        owner=user.username,
        source=body.source,
        period=body.period,
        checksum=digest,
        rows=rows,
    )
    if commit:
        db.add(batch)
        _commit(db)
    return {"count": len(rows), "sample": rows[:5], "checksum": digest, "id": batch.id}


@router.get("/health-batches")
def batches(project_id: int, db: Session = Depends(get_db), user: User = Depends(require("viewer"))):
    incidents.access(db, project_id, user)
    return [
        {
            "id": b.id,
            "source": b.source,
            "period": b.period,
            "at": iso(b.created_at),
            "owner": b.owner,
            "checksum": b.checksum,
        }
        for b in db.scalars(
            select(HealthBatch)
            .where(HealthBatch.project_id == project_id)
            .order_by(HealthBatch.period.desc(), HealthBatch.id.desc())
        )
    ]


def data(title, columns, rows, **kwargs):
    return {"title": title, "columns": columns, "rows": rows, **kwargs}


def health(db, project_id, batch, year):
    if batch:
        item = _get(db, HealthBatch, batch, project_id)
        cols = {**HEALTH, "cobertura": "Leitos / mil hab."}
        return data(
            f"{item.source} · {item.period} · Lote do projeto #{item.id}",
            {k: v for k, v in cols.items() if any(k in row["values"] for row in item.rows)},
            item.rows,
        )
    if not year:
        return data(
            "CNES · Ministério da Saúde e Ipea/geobr · abril de 2026",
            {
                "hospitais": "Hospitais gerais e especializados",
                "gerais": "Hospitais gerais",
                "especializados": "Hospitais especializados",
                "ubs": "Centros de saúde e UBS",
                "unidades": "Todos os estabelecimentos",
            },
            network(),
            url="https://github.com/ipea/geobr_prep_data/releases/tag/v2.0.0",
            snapshot="202604",
        )
    if year != 2015:
        groups = {}
        q = select(Observation).where(
            Observation.date == date(year, 1, 1), Observation.indicator.like("ams.%")
        )
        for p in db.scalars(q):
            code = p.entity_id.split(":")[-1]
            if p.entity_id.startswith("uf:") and code in STATES:
                uf, name = code, STATES[code]
            elif p.entity_id.startswith("ams:") and code in cities():
                uf, name, _, _ = cities()[code]
            else:
                continue
            row = groups.setdefault(
                code, {"id": code, "uf": uf, "name": name, "values": {}, "region": p.entity_id}
            )
            row["values"][p.indicator[4:]] = p.value
        return data(
            f"IBGE · Assistência Médico-Sanitária · {year}",
            {
                "leitos": "Leitos",
                "leitos_sus": "Leitos SUS",
                "tomografos": "Tomógrafos",
                "unidades": "Estabelecimentos",
            },
            list(groups.values()),
            connector="ibge_ams",
            indicator="ams",
        )
    return data(
        "CNES · Ipea/geobr · 2015",
        {"unidades": "Estabelecimentos"},
        [
            {"id": code, "uf": uf, "name": name, "values": {"unidades": n}}
            for code, (uf, name, n, _) in cities().items()
            if n is not None
        ],
        url="https://github.com/ipea/geobr/blob/master/r-package/R/read_health_facilities.R",
    )


@router.get("/sector-data/{key}")
def sector_data(
    project_id: int,
    key: str,
    batch: int | None = None,
    year: Literal["2005", "2009", "2015"] | None = None,
    period: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require("viewer")),
):
    incidents.access(db, project_id, user)
    source = manifest(db, project_id, key).source
    if source == "saude":
        return health(db, project_id, batch, int(year) if year else None)
    if source in ("agro", "industria"):
        name, indicator, unit, connector = (
            ("PAM · Soja em grão", "ibge.soja", "Produção (t)", "ibge_soja")
            if source == "agro"
            else ("PIM-PF · Indústria geral", "ibge.pim", "Índice (2022 = 100)", "ibge_pim")
        )
        q = select(Observation).where(Observation.indicator == indicator, Observation.entity_id.like("uf:%"))
        periods = list(
            db.scalars(q.with_only_columns(Observation.date).distinct().order_by(Observation.date.desc()))
        )
        day = period or (periods[0] if periods else None)
        rows = [
            {
                "id": p.entity_id,
                "uf": p.entity_id[3:],
                "name": STATES[p.entity_id[3:]],
                "entity": p.entity_id,
                "values": {"value": p.value},
            }
            for p in db.scalars(q.where(Observation.date == day))
            if p.entity_id[3:] in STATES
        ]
        label = day.strftime("%Y" if source == "agro" else "%m/%Y") if day else "aguardando coleta"
        return data(
            f"IBGE · {name} · {label}",
            {"value": unit},
            rows,
            periods=periods,
            indicator=indicator,
            connector=connector,
        )
    if source in ("logistica", "energia"):
        power = source == "energia"
        kind = "usina" if power else "porto"
        rows = []
        for e in db.scalars(select(Entity).where(Entity.type_key == kind)):
            uf = e.properties.get("uf")
            if uf not in STATES:
                continue
            values = {"count": 1}
            if power and isinstance(e.properties.get("potencia_mw"), (int, float)):
                values["mw"] = e.properties["potencia_mw"]
            rows.append(
                {"id": e.id, "name": e.name, "entity": e.id, "uf": uf, "values": values, "source": e.source}
            )
        if power:
            return data(
                "Usinas cadastradas · catálogo local",
                {"mw": "Potência (MW)", "count": "Usinas"},
                rows,
                connector="aneel_usinas",
            )
        return data("Portos cadastrados · catálogo local", {"count": "Portos"}, rows)
    if source in ("ambiental", "governo"):
        fire = source == "ambiental"
        kind, connector = ("fire", "inpe_queimadas") if fire else ("bid", "pncp_editais")
        start = utcnow().date() - timedelta(days=29)
        from ..services.territory import EventScope

        filters, _ = EventScope(kind=kind, days=30).resolve()
        q = select(Event.entity_id, func.count()).where(*filters).group_by(Event.entity_id)
        rows = [
            {"id": k, "name": STATES[k[3:]], "uf": k[3:], "values": {"count": n}}
            for k, n in db.execute(q)
            if k and k.startswith("uf:") and k[3:] in STATES
        ]
        return data(
            f"{'INPE' if fire else 'PNCP'} · desde {start} · 30 dias UTC",
            {"count": "Focos" if fire else "Avisos publicados"},
            rows,
            kind=kind,
            connector=connector,
        )
    return data("Dados operacionais do projeto", {}, [])
