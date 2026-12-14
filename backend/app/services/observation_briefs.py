"""Fichas de observação ambiental. O servidor confere cada fonte antes de congelar a comparação."""

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, defer
from sqlalchemy.orm.exc import StaleDataError

from ..auth import User
from ..models import Project
from ..platform_models import AreaOfInterest, ObservationBrief
from . import coleta, cop, incidents


def _check_project(db: Session, user: User, area: AreaOfInterest, project: int | None):
    if area.project_id is not None and area.project_id != project:
        raise HTTPException(409, "A ficha deve permanecer no projeto da área.")
    if project is not None:
        incidents.access(db, project, user, write=True)


def _note(user: User, text: str) -> dict:
    if len(text.strip()) < 5:
        raise HTTPException(422, "Escreva uma nota com ao menos cinco caracteres.")
    return {"autor": user.username, "em": cop.iso(cop.now()), "texto": text.strip()}


def save(db: Session, user: User, area: AreaOfInterest, data: dict) -> dict:
    project = data["projeto"]
    _check_project(db, user, area, project)
    if cop.area_revision(area) != data["revisao"]:
        raise HTTPException(409, "A área mudou. Atualize a consulta antes de guardar.")
    note = _note(user, data["nota"])
    ids = [entry["item_id"] for entry in data["cenas"]]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "Escolha duas cenas diferentes ou guarde uma só.")
    scenes = []
    for entry in data["cenas"]:
        scene = coleta.measure_scene(area, entry["item_id"], data["cobertura_min"], data["nuvens_max"],
                                     with_rgb=entry["cor_sha256"] is not None)
        if (scene["scl"]["sha256"] != entry["sha256"] or not scene.get("cobertura")
                or scene["scl"].get("rgb", {}).get("sha256") != entry["cor_sha256"]):
            raise HTTPException(409, "A cena mudou ou deixou de cobrir a área. Meça novamente.")
        scenes.append(scene)
    # A consulta ao INPE pode levar alguns segundos. Confira o acesso e a área mais uma vez.
    db.refresh(area, with_for_update=True)
    if not area.active or not cop._visible(db, user)(area.markings) or cop.area_revision(area) != data["revisao"]:
        raise HTTPException(409, "A área mudou durante a consulta.")
    _check_project(db, user, area, project)
    snapshot = {"area": cop.aoi_dict(area), "cenas": scenes, "cobertura_min": data["cobertura_min"],
                "nuvens_max": data["nuvens_max"], "metodo": "Sentinel-2 L2A · SCL 20 m · v1"}
    brief = ObservationBrief(area_id=area.id, area_name=area.name, project_id=project, created_by=user.username,
                             markings=area.markings, snapshot=snapshot, question=data["pergunta"], notes=[note])
    db.add(brief)
    db.commit()
    return detail(db, user, brief.id)


def _permitted(user: User):
    b = ObservationBrief
    return select(b, AreaOfInterest).join(AreaOfInterest, b.area_id == AreaOfInterest.id).where(or_(
        and_(b.project_id.is_(None), b.created_by == user.username),
        b.project_id.in_(incidents.visible_projects(user).with_only_columns(Project.id, maintain_column_froms=True)),
    ), or_(AreaOfInterest.project_id.is_(None), AreaOfInterest.project_id == b.project_id))


def _summary(brief: ObservationBrief) -> dict:
    return {"id": brief.id, "projeto": brief.project_id, "nome": brief.area_name, "pergunta": brief.question,
            "autor": brief.created_by, "em": cop.iso(brief.created_at), "versao": brief.version}


def recent(db: Session, user: User) -> list[dict]:
    ok = cop._visible(db, user)
    stmt = _permitted(user).options(defer(ObservationBrief.snapshot), defer(ObservationBrief.notes))
    rows = db.execute(stmt.order_by(ObservationBrief.id.desc()).execution_options(yield_per=50))
    result = []
    for b, area in rows:
        if ok(b.markings) and ok(area.markings):
            result.append(_summary(b))
            if len(result) == 50:
                break
    return result


def detail(db: Session, user: User, key: int, note: str | None = None, version: int | None = None) -> dict:
    row = db.execute(_permitted(user).where(ObservationBrief.id == key)).first()
    ok = cop._visible(db, user)
    if not row or not ok(row[0].markings) or not ok(row[1].markings):
        raise HTTPException(404, "Ficha não encontrada.")
    b, area = row
    editable = user.has("analyst") and (b.project_id is None or incidents.can_edit(db, b.project_id, user))
    if note is not None:
        if not editable:
            raise HTTPException(403, "Requer edição no projeto.")
        if b.version != version:
            raise HTTPException(409, "Outra pessoa atualizou a ficha. Reabra para ler as notas.")
        b.notes = [*b.notes, _note(user, note)]
        try:
            db.commit()
        except StaleDataError as exc:
            db.rollback()
            raise HTTPException(409, "Outra pessoa atualizou a ficha. Reabra para ler as notas.") from exc
    return {**_summary(b), **b.snapshot, "notas": b.notes, "pode_editar": editable,
            "area_alterada": not area.active or cop.area_revision(area) != b.snapshot["area"]["revision"]}
