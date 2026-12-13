"""Lake, transforms, linhagem, vínculos de dados com a ontologia, fontes do cliente e ações."""

import base64
import tempfile
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, current_user, require
from ..db import get_db
from ..models import EntityType
from ..platform_models import (
    ActionType,
    Dataset,
    DatasetTransaction,
    LinkBinding,
    ObjectBinding,
    Source,
    Transform,
)
from ..services import actions, bindings, lake, security, sources

router = APIRouter(prefix="/api", tags=["dados"])


def _err(exc: Exception) -> HTTPException:
    return HTTPException(422, str(exc))


def _dataset(db: Session, user: User, name: str) -> Dataset:
    ds = db.get(Dataset, name)
    if ds is None or name not in lake.readable(db, user):
        raise HTTPException(404, "Dataset inexistente ou sem permissão")
    return ds


def _can_mark(db: Session, user: User, markings: list[str]) -> None:
    clr = security.clearance(db, user)
    if not clr.can_see(markings, security.catalog(db)):
        raise HTTPException(403, "Você só pode aplicar marcações que possui.")


# --------------------------------------------------------------------------- datasets
class DatasetIn(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,79}$")
    description: str = Field("", max_length=500)
    markings: list[str] = []
    checks: list[dict[str, Any]] = []
    primary_key: str | None = None


@router.get("/lake/datasets")
def datasets(db: Session = Depends(get_db), user: User = Depends(current_user)):
    names = set(lake.readable(db, user))
    return [lake.dataset_dict(db, d) for d in db.scalars(select(Dataset).order_by(Dataset.name)) if d.name in names]


@router.post("/lake/datasets", status_code=201)
def create_dataset(body: DatasetIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    if db.get(Dataset, body.name):
        raise HTTPException(409, "Dataset já existe")
    _can_mark(db, user, body.markings)
    ds = lake.ensure(db, body.name, description=body.description, markings=body.markings, checks=body.checks,
                     primary_key=body.primary_key, created_by=user.username)
    db.commit()
    return lake.dataset_dict(db, ds)


class DatasetPatch(BaseModel):
    description: str | None = None
    checks: list[dict[str, Any]] | None = None
    primary_key: str | None = None
    markings: list[str] | None = None


@router.patch("/lake/datasets/{name}")
def patch_dataset(name: str, body: DatasetPatch, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    ds = _dataset(db, user, name)
    if body.description is not None:
        ds.description = body.description
    if body.checks is not None:
        ds.checks = body.checks
    if body.primary_key is not None:
        ds.primary_key = body.primary_key or None
    if body.markings is not None:
        removed = set(ds.markings or []) - set(body.markings)
        if removed and not user.has("admin"):
            raise HTTPException(403, "Só administradores retiram marcações.")
        _can_mark(db, user, body.markings)
        ds.markings = sorted(set(body.markings))
    db.commit()
    return lake.dataset_dict(db, ds)


@router.get("/lake/datasets/{name}")
def dataset(name: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ds = _dataset(db, user, name)
    txs = db.scalars(select(DatasetTransaction).where(DatasetTransaction.dataset == name)
                     .order_by(DatasetTransaction.id.desc()).limit(200))
    return {**lake.dataset_dict(db, ds), "history": [lake.tx_dict(t) for t in txs]}


@router.get("/lake/datasets/{name}/previa")
def dataset_preview(name: str, limit: int = Query(100, le=1000), at: int | None = None,
                    db: Session = Depends(get_db), user: User = Depends(current_user)):
    _dataset(db, user, name)
    try:
        return lake.preview(db, user, name, limit, at)
    except lake.LakeError as exc:
        raise _err(exc) from exc


class Upload(BaseModel):
    filename: str = Field("dados.csv", max_length=200)
    content_base64: str = Field(max_length=40_000_000)
    kind: Literal["APPEND", "SNAPSHOT"] = "APPEND"
    delimiter: str | None = Field(None, max_length=1)
    encoding: Literal["utf-8", "latin-1"] = "utf-8"
    columns: list[str] | None = None
    header: bool = True
    layout: Literal["receita_empresas", "receita_estabelecimentos", "receita_socios"] | None = None


@router.post("/lake/datasets/{name}/enviar", status_code=201)
def upload(name: str, body: Upload, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    _dataset(db, user, name)
    suffix = Path(body.filename).suffix.lower()
    if suffix not in {".csv", ".txt", ".json", ".ndjson", ".parquet"}:
        raise HTTPException(422, "Envie CSV, JSON, NDJSON ou Parquet.")
    try:
        raw = base64.b64decode(body.content_base64, validate=True)
    except Exception as exc:
        raise HTTPException(422, "Conteúdo base64 inválido") from exc
    with tempfile.TemporaryDirectory() as tmpdir:
        path = Path(tmpdir) / ("upload" + suffix)
        path.write_bytes(raw)
        origin = {"envio": body.filename}
        try:
            if suffix in {".csv", ".txt"}:
                opts: dict[str, Any] = {"encoding": body.encoding, "header": body.header}
                if body.delimiter:
                    opts["delim"] = body.delimiter
                columns = body.columns
                if body.layout:  # arquivos abertos do CNPJ: sem cabeçalho, ';', latin-1, sem contatos
                    from ..connectors.investigacao import RECEITA_KEEP, RECEITA_LAYOUTS

                    opts = {"encoding": "latin-1", "header": False, "delim": ";",
                            "names": RECEITA_LAYOUTS[body.layout]}
                    columns = RECEITA_KEEP[body.layout]
                    origin["leiaute"] = body.layout
                tx = lake.write(db, name, csv_path=str(path), csv_options=opts, kind=body.kind, origin=origin,
                                created_by=user.username, columns=columns)
            elif suffix == ".parquet":
                tx = lake.write(db, name, sql="SELECT * FROM read_parquet('" + str(path) + "')", kind=body.kind,
                                origin=origin, created_by=user.username, columns=body.columns)
            else:
                import json

                text = raw.decode("utf-8")
                rows = [json.loads(line) for line in text.splitlines() if line.strip()] if suffix == ".ndjson" \
                    else json.loads(text)
                if not isinstance(rows, list):
                    raise HTTPException(422, "O JSON deve ser uma lista de objetos.")
                tx = lake.write(db, name, rows=[r for r in rows if isinstance(r, dict)], kind=body.kind,
                                origin=origin, created_by=user.username, columns=body.columns)
        except lake.LakeError as exc:
            raise _err(exc) from exc
    return lake.tx_dict(tx)


class Erase(BaseModel):
    where: str = Field(min_length=3, max_length=1000)
    reason: str = Field(min_length=20, max_length=1000)


@router.post("/lake/datasets/{name}/apagar")
def erase(name: str, body: Erase, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    _dataset(db, user, name)
    try:
        return lake.tx_dict(lake.erase(db, name, body.where, user.username, body.reason))
    except lake.LakeError as exc:
        raise _err(exc) from exc


@router.delete("/lake/datasets/{name}", status_code=204)
def drop_dataset(name: str, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    _dataset(db, user, name)
    used = [t.name for t in db.scalars(select(Transform)) if name in t.inputs or t.output == name]
    used += [f"objeto:{b.id}" for b in db.scalars(select(ObjectBinding).where(ObjectBinding.dataset == name))]
    used += [f"fonte:{s.name}" for s in db.scalars(select(Source).where(Source.dataset == name))]
    if used:
        raise HTTPException(409, "Dataset em uso por: " + ", ".join(used))
    lake.drop(db, name)


class QueryIn(BaseModel):
    sql: str = Field(min_length=6, max_length=20000)
    limit: int = Field(1000, ge=1, le=10000)
    at: dict[str, int] | None = None


@router.post("/lake/consulta")
def lake_query(body: QueryIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    try:
        return lake.query(db, user, body.sql, body.limit, body.at)
    except lake.LakeError as exc:
        raise _err(exc) from exc


# --------------------------------------------------------------------------- transforms e linhagem
class TransformIn(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,79}$")
    sql: str = Field(min_length=6, max_length=50000)
    inputs: list[str] = Field(min_length=1)
    output: str
    mode: Literal["snapshot", "incremental"] = "snapshot"
    description: str = ""


def _transform_dict(t: Transform) -> dict[str, Any]:
    return {"name": t.name, "description": t.description, "sql": t.sql, "inputs": t.inputs, "output": t.output,
            "mode": t.mode, "last_inputs": t.last_inputs, "created_by": t.created_by,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None}


@router.get("/lake/transforms")
def transforms(db: Session = Depends(get_db), user: User = Depends(current_user)):
    names = set(lake.readable(db, user))
    return [_transform_dict(t) for t in db.scalars(select(Transform).order_by(Transform.name))
            if set(t.inputs) <= names]


@router.post("/lake/transforms", status_code=201)
def save_transform(body: TransformIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    for i in body.inputs:
        _dataset(db, user, i)
    try:
        t = lake.save_transform(db, body.name, body.sql, body.inputs, body.output, body.mode, user.username,
                                body.description)
    except lake.LakeError as exc:
        raise _err(exc) from exc
    return _transform_dict(t)


@router.post("/lake/transforms/{name}/executar")
def run_transform(name: str, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    t = db.get(Transform, name)
    if t is None:
        raise HTTPException(404, "Transform inexistente")
    for i in t.inputs:
        _dataset(db, user, i)
    try:
        return lake.tx_dict(lake.run_transform(db, name, user.username))
    except lake.LakeError as exc:
        raise _err(exc) from exc


@router.get("/lake/linhagem")
def lineage(db: Session = Depends(get_db), user: User = Depends(current_user)):
    graph = lake.lineage_graph(db)
    hidden = {f"ds:{d.name}" for d in db.scalars(select(Dataset))} - {f"ds:{n}" for n in lake.readable(db, user)}
    graph["nodes"] = [n for n in graph["nodes"] if n["id"] not in hidden]
    graph["edges"] = [e for e in graph["edges"] if e["source"] not in hidden and e["target"] not in hidden]
    return graph


@router.get("/lake/linhagem/coluna")
def column_lineage(dataset: str, column: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    _dataset(db, user, dataset)
    return lake.columns_of(db, dataset, column)


# --------------------------------------------------------------------------- vínculos de dados com a ontologia
class ObjectBindingIn(BaseModel):
    type_key: str
    dataset: str
    id_prefix: str = Field(pattern=r"^[a-z][a-z0-9_]{0,40}$")
    pk_column: str
    title_column: str
    property_map: dict[str, str] = {}
    identifier_map: dict[str, str] = {}
    lat_column: str | None = None
    lon_column: str | None = None
    markings: list[str] = []


class LinkBindingIn(BaseModel):
    kind: str
    dataset: str
    source_prefix: str
    source_column: str
    target_prefix: str
    target_column: str
    valid_from_column: str | None = None
    valid_to_column: str | None = None
    property_map: dict[str, str] = {}


@router.get("/ontologia/vinculos-dados")
def object_bindings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    names = set(lake.readable(db, user))
    return {"objetos": [bindings.binding_dict(b) for b in db.scalars(select(ObjectBinding)) if b.dataset in names],
            "vinculos": [bindings.link_dict(b) for b in db.scalars(select(LinkBinding)) if b.dataset in names]}


@router.post("/ontologia/vinculos-dados/objetos", status_code=201)
def create_object_binding(body: ObjectBindingIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    _dataset(db, user, body.dataset)
    if db.get(EntityType, body.type_key) is None:
        raise HTTPException(422, "Tipo de objeto inexistente")
    _can_mark(db, user, body.markings)
    b = ObjectBinding(**body.model_dump(), created_by=user.username)
    try:
        bindings.validate_object_binding(db, b)
    except lake.LakeError as exc:
        raise _err(exc) from exc
    db.add(b)
    db.commit()
    return bindings.binding_dict(b)


@router.post("/ontologia/vinculos-dados/objetos/{bid}/materializar")
def materialize_objects(bid: int, completo: bool = False, db: Session = Depends(get_db),
                        user: User = Depends(require("analyst"))):
    b = db.get(ObjectBinding, bid)
    if b is None:
        raise HTTPException(404, "Vínculo inexistente")
    _dataset(db, user, b.dataset)
    try:
        return bindings.materialize_objects(db, b, full=completo)
    except lake.LakeError as exc:
        raise _err(exc) from exc


@router.delete("/ontologia/vinculos-dados/objetos/{bid}", status_code=204)
def delete_object_binding(bid: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    b = db.get(ObjectBinding, bid)
    if b:
        db.delete(b)
        db.commit()


@router.post("/ontologia/vinculos-dados/vinculos", status_code=201)
def create_link_binding(body: LinkBindingIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    ds = _dataset(db, user, body.dataset)
    cols = {c["name"] for c in ds.schema or []}
    missing = [c for c in [body.source_column, body.target_column, body.valid_from_column, body.valid_to_column,
                           *body.property_map.values()] if c and c not in cols]
    if missing:
        raise HTTPException(422, "Colunas inexistentes: " + ", ".join(missing))
    lb = LinkBinding(**body.model_dump(), created_by=user.username)
    db.add(lb)
    db.commit()
    return bindings.link_dict(lb)


@router.post("/ontologia/vinculos-dados/vinculos/{bid}/materializar")
def materialize_links(bid: int, completo: bool = False, db: Session = Depends(get_db),
                      user: User = Depends(require("analyst"))):
    lb = db.get(LinkBinding, bid)
    if lb is None:
        raise HTTPException(404, "Vínculo inexistente")
    _dataset(db, user, lb.dataset)
    return bindings.materialize_links(db, lb, full=completo)


@router.delete("/ontologia/vinculos-dados/vinculos/{bid}", status_code=204)
def delete_link_binding(bid: int, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    lb = db.get(LinkBinding, bid)
    if lb:
        db.delete(lb)
        db.commit()


# --------------------------------------------------------------------------- fontes do cliente
class SourceIn(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,79}$")
    kind: Literal["sql", "rest", "pasta", "envio"]
    dataset: str = Field(pattern=r"^[a-z][a-z0-9_]{1,79}$")
    config: dict[str, Any] = {}
    mode: Literal["append", "snapshot"] = "append"
    markings: list[str] = []
    schedule_minutes: int | None = Field(None, ge=5, le=10080)
    description: str = ""
    primary_key: str | None = None


@router.get("/fontes")
def list_sources(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return {"fontes": [sources.source_dict(s) for s in db.scalars(select(Source).order_by(Source.name))],
            "conexoes": sources.connections()}


@router.post("/fontes", status_code=201)
def create_source(body: SourceIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    _can_mark(db, user, body.markings)
    try:
        src, token = sources.create(db, body.name, body.kind, body.dataset, body.config, mode=body.mode,
                                    markings=body.markings, schedule_minutes=body.schedule_minutes,
                                    description=body.description, primary_key=body.primary_key, user=user.username)
    except lake.LakeError as exc:
        raise _err(exc) from exc
    out = sources.source_dict(src)
    if token:
        out["token"] = token  # mostrado uma única vez
    return out


@router.post("/fontes/{name}/sincronizar")
def sync_source(name: str, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    src = db.get(Source, name)
    if src is None:
        raise HTTPException(404, "Fonte inexistente")
    try:
        txs = sources.sync(db, src, user.username)
    except (lake.LakeError, OSError) as exc:
        raise _err(exc) from exc
    except Exception as exc:
        raise HTTPException(502, "Falha ao ler a fonte. Veja a mensagem registrada na fonte.") from exc
    return {"fonte": sources.source_dict(db.get(Source, name)), "transacoes": [lake.tx_dict(t) for t in txs]}


@router.delete("/fontes/{name}", status_code=204)
def delete_source(name: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    src = db.get(Source, name)
    if src:
        db.delete(src)
        db.commit()


@router.post("/fontes/{name}/envio", status_code=201)
def push(name: str, payload: Any = Body(...), x_mirante_fonte_token: str = Header(""), db: Session = Depends(get_db)):
    """Recebe registros de um sistema externo. Autenticado pelo token da própria fonte."""
    try:
        tx = sources.push(db, name, x_mirante_fonte_token, payload)
    except PermissionError as exc:
        raise HTTPException(401, str(exc)) from exc
    except lake.LakeError as exc:
        raise _err(exc) from exc
    return {"transacao": tx.id, "linhas": tx.rows}


# --------------------------------------------------------------------------- ações
class ActionIn(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,60}$")
    label: str
    description: str = ""
    target_type: str | None = None
    parameters: list[dict[str, Any]] = []
    criteria: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = Field(min_length=1)
    writeback: str | None = None
    requires_justification: bool = False


class Submission(BaseModel):
    parameters: dict[str, Any] = {}
    justification: str = ""


@router.get("/acoes")
def list_actions(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [actions.action_dict(a) for a in db.scalars(select(ActionType).order_by(ActionType.label))]


@router.post("/acoes", status_code=201)
def save_action(body: ActionIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    try:
        actions.validate_definition(body.model_dump())
    except ValueError as exc:
        raise _err(exc) from exc
    a = db.get(ActionType, body.key)
    if a is None:
        a = ActionType(key=body.key, created_by=user.username, version=0)
        db.add(a)
    for k, v in body.model_dump().items():
        if k != "key":
            setattr(a, k, v)
    a.version = (a.version or 0) + 1
    db.commit()
    return actions.action_dict(a)


@router.post("/acoes/{key}/validar")
def check_action(key: str, body: Submission, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    a = db.get(ActionType, key)
    if a is None:
        raise HTTPException(404, "Ação inexistente")
    try:
        failures = actions.evaluate(db, a, user, body.parameters)
    except ValueError as exc:
        raise _err(exc) from exc
    return {"ok": not failures, "falhas": failures}


@router.post("/acoes/{key}/enviar")
def submit_action(key: str, body: Submission, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return actions.submit(db, key, user, body.parameters, body.justification)


@router.get("/acoes/registro")
def action_log(acao: str | None = None, entidade: str | None = None, limit: int = Query(100, le=500),
               db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return actions.history(db, acao, entidade, limit)
