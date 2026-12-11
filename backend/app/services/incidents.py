"""Triagem por projeto e preservação das evidências que motivaram cada decisão."""

from datetime import UTC, date, datetime, time

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User
from ..models import Entity, Event, Incident, IncidentAction, Project, ProjectMember, utcnow
from . import provenance, risk
from .store import normalize

TERMINAL = {"closed", "dismissed"}
DEMO_DATE = date(2024, 9, 10)


def visible_projects(user: User):
    query = select(Project)
    if not user.has("admin"):
        query = query.join(ProjectMember).where(ProjectMember.username == user.username)
    return query


def access(db: Session, project_id: int, user: User, *, write: bool = False) -> Project:
    project = db.scalar(visible_projects(user).where(Project.id == project_id))
    if project is None or not user.has("viewer"):
        raise HTTPException(404, "Projeto não encontrado")
    if write and not can_edit(db, project.id, user):
        raise HTTPException(403, "Requer acesso de analista ao projeto")
    return project


def can_edit(db: Session, project_id: int, user: User) -> bool:
    if user.has("admin"):
        return True
    member = db.get(ProjectMember, (project_id, user.username))
    return bool(user.has("analyst") and member and member.role == "analyst")


def find(db: Session, incident_id: int, user: User, *, write: bool = False) -> Incident:
    item = db.get(Incident, incident_id)
    if not item:
        raise HTTPException(404, "Caso não encontrado")
    access(db, item.project_id, user, write=write)
    return item


def summary(item: Incident) -> dict:
    e = item.evidence
    fires = e["evidencias"]["focos"]
    return {"id": item.id, "project_id": item.project_id, "asset_id": item.asset_id,
            "asset_name": item.asset_name, "status": item.status, "assignee": item.assignee,
            "version": item.version, "updated_at": provenance.iso(item.updated_at),
            "score": e["score"], "level": e["nivel"], "uf": e["uf"], "demo": e["demo"],
            "count": len(fires), "distance": fires[0]["dist_km"]}


def search(db: Session, user: User, term: str, project_id: int | None = None) -> list[dict]:
    allowed = visible_projects(user).with_only_columns(Project.id, maintain_column_froms=True)
    query = select(Incident).where(Incident.project_id.in_(allowed))
    if project_id is not None:
        query = query.where(Incident.project_id == project_id)
    # Normalizar em Python também funciona para acentos em SQLite.
    query = query.order_by(Incident.updated_at.desc())
    results = []
    lookup = normalize(term)
    for item in db.scalars(query.execution_options(yield_per=100)):
        label = f"#{item.id} {item.asset_name} {item.asset_id} {item.evidence['uf']} {item.assignee or ''}"
        if lookup in normalize(label):
            results.append(summary(item))
            if len(results) == 20:
                break
    return results


def history(db: Session, item: Incident) -> list[dict]:
    rows = db.scalars(select(IncidentAction).where(IncidentAction.incident_id == item.id)
                      .order_by(IncidentAction.id))
    return [{"id": row.id, "at": provenance.iso(row.at), "actor": row.actor, "action": row.action,
             "note": row.note, "previous_evidence": row.previous_evidence} for row in rows]


def change(db: Session, item: Incident, user: User, action: str, note: str, version: int) -> None:
    if item.version != version or item.status in TERMINAL:
        raise HTTPException(409, "O caso mudou ou já foi finalizado. Atualize a página.")
    note = note.strip()
    if action != "claim" and not note:
        raise HTTPException(422, "Escreva um comentário ou uma justificativa.")
    if action == "claim":
        if item.assignee:
            raise HTTPException(409, "Este caso já tem responsável.")
        item.assignee = user.username
        item.status = "investigating"
    elif action in {"close", "dismiss"}:
        if item.assignee and item.assignee != user.username and not user.has("admin"):
            raise HTTPException(403, "Só o responsável ou administrador pode finalizar este caso.")
        item.assignee = item.assignee or user.username
        item.status = "closed" if action == "close" else "dismissed"
    item.updated_at = utcnow()
    db.add(IncidentAction(incident_id=item.id, actor=user.username, action=action, note=note))


def _meaningful_data(evidence: dict) -> dict:
    """Coletas idênticas preservam a versão que motivou a última ação do analista."""
    def values(origin: dict | None) -> dict:
        return {k: v for k, v in (origin or {}).items() if k in {"source", "original_id", "fact_date"}}

    fires = [{**f, "origin": values(f.get("origin"))} for f in evidence["evidencias"]["focos"]]
    return {**evidence, "as_of": None, "origin": values(evidence["origin"]),
            "evidencias": {**evidence["evidencias"], "focos": fires}}


def _save(db: Session, project: Project, evidence: dict) -> None:
    # Uma ocorrência ativa por usina. Reimportar o mesmo conjunto não reabre decisões.
    last = db.scalar(select(Incident).where(Incident.project_id == project.id,
                                            Incident.asset_id == evidence["id"])
                     .order_by(Incident.id.desc()).limit(1).with_for_update())
    previous = None
    if last:
        old = last.evidence
        old_ids = {f["id"] for f in old["evidencias"]["focos"]}
        new_ids = {f["id"] for f in evidence["evidencias"]["focos"]}
        if last.status in TERMINAL and not new_ids - old_ids:
            return
        if last.status not in TERMINAL:
            if _meaningful_data(old) == _meaningful_data(evidence):
                return
            previous = old
            last.evidence = evidence
            last.asset_name = evidence["name"]
    if previous is None:
        last = Incident(project_id=project.id, asset_id=evidence["id"],
                        asset_name=evidence["name"], evidence=evidence)
        db.add(last)
        db.flush()
    count = evidence["evidencias"]["focos_proximos"]
    label = "foco" if count == 1 else "focos"
    score = str(evidence["score"]).replace(".", ",")
    db.add(IncidentAction(incident_id=last.id, actor="Mirante", action="refresh" if previous else "create",
                          note=f"{count} {label} em até 50 km. Pontuação {score}/100.",
                          previous_evidence=previous))


def synchronize(db: Session, project: Project | None = None) -> None:
    projects = [project] if project else list(db.scalars(select(Project).where(Project.demo.is_(False))))
    params = risk.RiskParams()
    weather = risk.uf_weather(db)
    plants = list(db.scalars(select(Entity).where(Entity.type_key == "usina",
                                                   Entity.lat.is_not(None), Entity.lon.is_not(None))))
    origins = provenance.latest(db, "entity", {e.id for e in plants})
    for day in {p.reference_date for p in projects}:
        cutoff = datetime.combine(day, time.max, UTC) if day else utcnow()
        cache = risk.EventCache(db, params, cutoff)
        if not cache.fires:
            continue
        for plant in plants:
            uf = plant.properties.get("uf")
            targets = [p for p in projects if p.reference_date == day and (not p.uf or p.uf == uf)]
            if not targets:
                continue
            result = risk.score_entity(plant, cache, params, None if day else weather.get(uf), include_fires=True)
            fires = result["evidencias"]["focos"]
            if not fires:
                continue
            sources = provenance.latest(db, "event", {f["id"] for f in fires})
            for fire in fires:
                fire["origin"] = sources.get(fire["id"])
            result.update(uf=uf, demo=False, source=plant.source, origin=origins.get(plant.id),
                          as_of=provenance.iso(cutoff),
                          ceg=plant.properties.get("ceg"), potencia_mw=plant.properties.get("potencia_mw"),
                          reference_date=day.isoformat() if day else None)
            for target in targets:
                _save(db, target, result)


def demo(db: Session, project: Project) -> None:
    """Exemplo isolado. Nenhum evento ou execução fictícia entra na base pública."""
    plant = db.get(Entity, "usina:belo_monte")
    if not plant:
        raise HTTPException(409, "A demonstração requer a usina Belo Monte do cadastro inicial.")
    params = risk.RiskParams()
    cache = risk.EventCache(db, params, datetime.combine(DEMO_DATE, time.max, UTC))
    cache.quakes, cache.natural = [], []
    cache.fires = [
        Event(id=f"demo:{i}", title=f"Foco simulado {i} · Altamira/PA", lat=lat, lon=lon,
              occurred_at=datetime.combine(DEMO_DATE, time(hour), UTC), magnitude=frp, source="simulação")
        for i, (lat, lon, hour, frp) in enumerate([
            (-3.20, -51.70, 10, 120.5), (-3.21, -51.71, 11, 80), (-3.15, -51.8, 14, 53),
        ], 1)
    ]
    result = risk.score_entity(plant, cache, params, include_fires=True)
    result.update(uf="PA", demo=True, source=plant.source, origin=None, reference_date=DEMO_DATE.isoformat())
    _save(db, project, result)
