"""Rotas da operação na borda: configuração, bordas registradas, sincronização, conflitos e pacotes assinados."""

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, require
from ..db import get_db
from ..edge_models import EdgeNode, SyncConflict, TrustedKey
from ..services import packages, sync

router = APIRouter(prefix="/api/borda")
sync_router = APIRouter(prefix="/api/sync")


# --------------------------------------------------------------------------- canal entre nós (token da borda)
def _node(db: Session, node_id: str, authorization: str) -> EdgeNode:
    cfg = sync.config(db)
    if not (cfg.enabled and cfg.role == "central"):
        raise HTTPException(409, "Esta instalação não é uma central.")
    token = authorization.removeprefix("Bearer ").strip()
    return sync.authenticate(db, node_id, token)


class PushIn(BaseModel):
    registros: list[dict[str, Any]] = Field(default_factory=list, max_length=sync.MAX_RECORDS)
    parcial: bool = False


@sync_router.post("/push")
def push(body: PushIn, db: Session = Depends(get_db), x_mirante_no: str = Header(""),
         authorization: str = Header("")):
    node = _node(db, x_mirante_no, authorization)
    return sync.accept_push(db, node, body.registros)


class PullIn(BaseModel):
    cursor: int = 0
    modo: str = "completo"


@sync_router.post("/pull")
def pull(body: PullIn, db: Session = Depends(get_db), x_mirante_no: str = Header(""),
         authorization: str = Header("")):
    node = _node(db, x_mirante_no, authorization)
    if body.modo not in {"completo", "metadados"}:
        raise HTTPException(422, "Modo deve ser completo ou metadados.")
    return sync.build_pull(db, node, body.cursor, body.modo)


# --------------------------------------------------------------------------- estado e configuração
@router.get("/estado")
def status(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    out = sync.config_dict(db)
    out["chave_publica"] = packages.public_pem(packages.node_key(db))
    out["impressao"] = packages.fingerprint(out["chave_publica"])
    if out["papel"] == "central":
        out["bordas"] = [sync.node_dict(n) for n in db.scalars(select(EdgeNode).order_by(EdgeNode.id))]
    db.commit()
    return out


class ConfigIn(BaseModel):
    papel: str
    no_id: str = Field(min_length=1, max_length=40)
    no_nome: str = Field("", max_length=160)
    central_url: str = Field("", max_length=300)
    token: str = Field("", max_length=120)
    chave_central: str = Field("", max_length=4000)
    ativo: bool = True


@router.post("/configurar")
def configure(body: ConfigIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    sync.configure(db, role=body.papel, node_id=body.no_id, node_name=body.no_nome, central_url=body.central_url,
                   token=body.token, enabled=body.ativo)
    if body.chave_central.strip():
        packages.trust(db, "Central", body.chave_central, user.username)
        db.commit()
    return sync.config_dict(db)


class LinkIn(BaseModel):
    conexao: bool
    banda_baixa: bool | None = None


@router.post("/conexao")
def link(body: LinkIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    sync.set_link(db, body.conexao, body.banda_baixa)
    return sync.config_dict(db)


class SyncIn(BaseModel):
    modo: str | None = None


@router.post("/sincronizar")
def synchronize(body: SyncIn, db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    if body.modo not in {None, "completo", "metadados"}:
        raise HTTPException(422, "Modo deve ser completo ou metadados.")
    return sync.synchronize(db, mode=body.modo)


# --------------------------------------------------------------------------- bordas registradas (central)
class NodeIn(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    nome: str = Field("", max_length=160)
    habilitacoes: list[str] = []
    escopo: dict[str, Any] = {}
    chave_publica: str = Field("", max_length=4000)


@router.post("/nos", status_code=201)
def register(body: NodeIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    node, token = sync.register_node(db, body.id, body.nome, body.habilitacoes, body.escopo, body.chave_publica,
                                     user.username)
    return {**sync.node_dict(node), "token": token,
            "chave_central": packages.public_pem(packages.node_key(db)),
            "aviso": "Guarde o token: ele não é mostrado de novo."}


@router.post("/nos/{node_id}/revogar")
def revoke(node_id: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    node = db.get(EdgeNode, node_id)
    if node is None:
        raise HTTPException(404, "Borda não encontrada")
    node.revoked = True
    db.commit()
    return sync.node_dict(node)


# --------------------------------------------------------------------------- conflitos e mudanças
@router.get("/conflitos")
def conflicts(status: str | None = "aberto", db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    q = select(SyncConflict).order_by(SyncConflict.id.desc()).limit(200)
    if status:
        q = q.where(SyncConflict.status == status)
    return [sync.conflict_dict(c) for c in db.scalars(q)]


class ResolveIn(BaseModel):
    decisao: str


@router.post("/conflitos/{cid}/resolver")
def resolve(cid: int, body: ResolveIn, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    return sync.resolve_conflict(db, cid, body.decisao, user.username)


@router.get("/mudancas")
def changes(limite: int = Query(100, le=1000), tipos: str | None = None, db: Session = Depends(get_db),
            _: User = Depends(require("analyst"))):
    kinds = [t for t in (tipos or "").split(",") if t]
    return sync.recent_changes(db, limite, kinds or None)


# --------------------------------------------------------------------------- chaves e pacotes
@router.get("/chaves")
def keys(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    pem = packages.public_pem(packages.node_key(db))
    return {"esta_instalacao": {"impressao": packages.fingerprint(pem), "chave_publica": pem},
            "confiaveis": [packages.key_dict(k) for k in db.scalars(select(TrustedKey).order_by(TrustedKey.name))]}


class KeyIn(BaseModel):
    nome: str = Field(min_length=1, max_length=160)
    chave_publica: str = Field(min_length=20, max_length=4000)


@router.post("/chaves", status_code=201)
def add_key(body: KeyIn, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    item = packages.trust(db, body.nome, body.chave_publica, user.username)
    db.commit()
    return packages.key_dict(item)


@router.post("/chaves/{fp}/revogar")
def revoke_key(fp: str, db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    item = db.get(TrustedKey, fp)
    if item is None:
        raise HTTPException(404, "Chave não encontrada")
    item.revoked = True
    db.commit()
    return packages.key_dict(item)


@router.get("/pacotes")
def package_list(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    return packages.list_packages(db)


def _download(pkg_id: str, data: bytes, prefix: str) -> Response:
    return Response(data, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{prefix}-{pkg_id[:8]}.mirpkg"', "X-Pacote": pkg_id})


@router.post("/pacotes/dados")
def export_data(no: str | None = None, db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    pkg_id, data = packages.export_data(db, user.username, no)
    return _download(pkg_id, data, f"dados-{no or sync.config(db).node_id}")


async def _body(request: Request) -> bytes:
    data = await request.body()
    if not data:
        raise HTTPException(422, "Envie o arquivo no corpo da requisição.")
    if len(data) > packages.MAX_BYTES:
        raise HTTPException(413, "Arquivo maior que o limite.")
    return data


@router.post("/pacotes/importar")
async def import_package(request: Request, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    return packages.import_package(db, await _body(request), user.username)


@router.post("/pacotes/atualizacao")
async def build_update(request: Request, versao: str = Query(..., max_length=40), notas: str = Query("", max_length=2000),
                       arquivo: str = Query("artefato.bin", max_length=120), db: Session = Depends(get_db),
                       user: User = Depends(require("admin"))):
    if not packages._safe(arquivo) or "/" in arquivo:
        raise HTTPException(422, "Nome de arquivo inválido.")
    pkg_id, data = packages.build_update(db, versao, notas, {arquivo: await _body(request)}, user.username)
    return _download(pkg_id, data, f"atualizacao-{versao}")


@router.post("/pacotes/{pkg_id}/instalar")
def install(pkg_id: str, db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    return packages.install_update(db, pkg_id, user.username)


# --------------------------------------------------------------------------- cenário: posto de comando sem internet
posto_router = APIRouter(prefix="/api/posto-demo")


@posto_router.get("")
def demo_state(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.state(db)


@posto_router.post("/criar")
def demo_create(db: Session = Depends(get_db), user: User = Depends(require("admin"))):
    from ..services import posto_demo

    return posto_demo.create(db, user)


@posto_router.post("/recomecar")
def demo_reset(db: Session = Depends(get_db), _: User = Depends(require("admin"))):
    from ..services import posto_demo

    return posto_demo.reset(db)


@posto_router.post("/conexao")
def demo_link(body: LinkIn, _: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.set_link(body.conexao, body.banda_baixa)


@posto_router.post("/planejar")
def demo_plan(user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.plan(user)


class DemoReviewIn(BaseModel):
    nota: str = Field("", max_length=2000)


@posto_router.post("/propostas/{pid}/aprovar")
def demo_approve(pid: int, body: DemoReviewIn, user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.review(pid, user, True, body.nota)


@posto_router.post("/propostas/{pid}/rejeitar")
def demo_reject(pid: int, body: DemoReviewIn, user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.review(pid, user, False, body.nota)


@posto_router.post("/central/atualizar")
def demo_central(db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.central_update(db, user)


@posto_router.post("/sincronizar")
def demo_sync(db: Session = Depends(get_db), _: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.synchronize(db)


@posto_router.post("/pendrive")
def demo_media(db: Session = Depends(get_db), user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.by_media(db, user)


@posto_router.post("/conflitos/{cid}/resolver")
def demo_resolve(cid: int, body: ResolveIn, user: User = Depends(require("analyst"))):
    from ..services import posto_demo

    return posto_demo.resolve(cid, body.decisao, user)
