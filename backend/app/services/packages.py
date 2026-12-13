"""Pacotes offline assinados: dados e atualizações que viajam em mídia física entre central e borda.

Formato (.mirpkg, um zip):
- manifesto.json: identificador, tipo (dados | atualizacao), origem, destino, versão e o SHA-256 de cada arquivo.
- assinatura.json: chave (impressão digital) e assinatura Ed25519 do manifesto em forma canônica.
- conteudo/...: os arquivos listados no manifesto.

Na importação: a chave precisa estar entre as confiáveis e não revogada; a assinatura e todos os hashes precisam
bater; arquivo fora do manifesto, caminho suspeito ou pacote já importado são recusados; pacote com destino
só entra no nó de destino. Nada é aplicado antes de tudo isso passar.

Atualização: o pacote é preparado numa pasta, o comando de instalação do operador roda, a verificação de saúde
confere o resultado e, se falhar, o comando de reversão roda. Os comandos vêm da configuração do servidor.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import shlex
import subprocess
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..edge_models import EdgeNode, PackageRecord, SyncConfig, TrustedKey
from . import sync

FORMAT = 1
MAX_BYTES = 512 * 1024 * 1024
MAX_FILES = 2000


# --------------------------------------------------------------------------- chaves
def _key_path(node: str) -> Path:
    name = f"no_ed25519-{node}.pem" if node else "no_ed25519.pem"
    return Path(get_settings().chaves_dir) / name


def node_key(db: Session) -> Ed25519PrivateKey:
    """Chave de assinatura deste nó. Cada identificador de nó tem a sua."""
    cfg = db.get(SyncConfig, 1)
    return private_key(cfg.node_id if cfg and cfg.node_id else "")


def private_key(node: str = "") -> Ed25519PrivateKey:
    path = _key_path(node)
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise RuntimeError("A chave do nó não é Ed25519.")
        return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    path.chmod(0o600)
    return key


def public_pem(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def fingerprint(pem: str) -> str:
    pub = serialization.load_pem_public_key(pem.encode())
    if not isinstance(pub, Ed25519PublicKey):
        raise HTTPException(422, "A chave pública precisa ser Ed25519.")
    raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:32]


def trust(db: Session, name: str, pem: str, by: str) -> TrustedKey:
    try:
        fp = fingerprint(pem)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "Chave pública inválida.") from exc
    item = db.get(TrustedKey, fp)
    if item is None:
        item = TrustedKey(fingerprint=fp, name=name.strip()[:160] or fp, public_key=pem.strip(), added_by=by)
        db.add(item)
    else:
        item.revoked = False
    db.flush()
    return item


def key_dict(k: TrustedKey) -> dict[str, Any]:
    return {"impressao": k.fingerprint, "nome": k.name, "adicionada_por": k.added_by,
            "adicionada_em": k.added_at.isoformat() if k.added_at else None, "revogada": k.revoked}


# --------------------------------------------------------------------------- montagem e verificação
def _canonical(manifest: dict[str, Any]) -> bytes:
    return json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def build(db: Session, kind: str, files: dict[str, bytes], *, target: str = "", version: str = "",
          extra: dict[str, Any] | None = None, by: str = "system") -> tuple[str, bytes]:
    cfg = sync.config(db)
    key = node_key(db)
    pkg_id = uuid.uuid4().hex
    manifest = {
        "formato": FORMAT, "id": pkg_id, "tipo": kind, "origem": cfg.node_id or "sem-no", "destino": target,
        "versao": version, "criado_em": datetime.now(UTC).isoformat(), "chave": fingerprint(public_pem(key)),
        "arquivos": [{"caminho": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                     for name, data in sorted(files.items())],
        **(extra or {}),
    }
    signature = {"chave": manifest["chave"], "algoritmo": "Ed25519",
                 "assinatura": base64.b64encode(key.sign(_canonical(manifest))).decode()}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifesto.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        z.writestr("assinatura.json", json.dumps(signature))
        for name, data in files.items():
            z.writestr(f"conteudo/{name}", data)
    data = buf.getvalue()
    db.add(PackageRecord(id=pkg_id, direction="gerado", kind=kind, origin=manifest["origem"], target=target,
                         signer=manifest["chave"], version=version, bytes=len(data), status="gerado",
                         detail={"arquivos": len(files)}, by=by))
    db.commit()
    return pkg_id, data


def _safe(name: str) -> bool:
    p = PurePosixPath(name)
    return bool(name) and not p.is_absolute() and ".." not in p.parts and "\\" not in name


def verify(db: Session, data: bytes) -> tuple[dict[str, Any], dict[str, bytes], TrustedKey]:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Pacote maior que o limite.")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise HTTPException(422, "O arquivo não é um pacote do Mirante.") from exc
    with z:
        names = z.namelist()
        if len(names) > MAX_FILES + 2 or "manifesto.json" not in names or "assinatura.json" not in names:
            raise HTTPException(422, "Pacote sem manifesto ou assinatura.")
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES:
            raise HTTPException(413, "Conteúdo descompactado maior que o limite.")
        try:
            manifest = json.loads(z.read("manifesto.json"))
            signature = json.loads(z.read("assinatura.json"))
        except ValueError as exc:
            raise HTTPException(422, "Manifesto ou assinatura ilegível.") from exc
        key = db.get(TrustedKey, str(signature.get("chave", "")))
        if key is None or key.revoked:
            raise HTTPException(403, "Pacote assinado por chave que esta instalação não confia.")
        if signature.get("algoritmo") != "Ed25519" or manifest.get("chave") != key.fingerprint:
            raise HTTPException(403, "Assinatura não corresponde ao manifesto.")
        try:
            pub = serialization.load_pem_public_key(key.public_key.encode())
            pub.verify(base64.b64decode(signature.get("assinatura", "")), _canonical(manifest))
        except (InvalidSignature, ValueError, TypeError) as exc:
            raise HTTPException(403, "Assinatura inválida: o pacote foi alterado ou não veio dessa chave.") from exc
        if manifest.get("formato") != FORMAT or manifest.get("tipo") not in {"dados", "atualizacao"}:
            raise HTTPException(422, "Formato de pacote desconhecido.")
        listed = {f["caminho"]: f for f in manifest.get("arquivos", [])}
        present = {n[len("conteudo/"):] for n in names if n.startswith("conteudo/") and not n.endswith("/")}
        extra = [n for n in names if n not in {"manifesto.json", "assinatura.json"} and not n.startswith("conteudo/")]
        if extra or present != set(listed) or not all(_safe(n) for n in listed):
            raise HTTPException(422, "O pacote tem arquivos fora do manifesto.")
        files: dict[str, bytes] = {}
        for name, spec in listed.items():
            content = z.read(f"conteudo/{name}")
            if hashlib.sha256(content).hexdigest() != spec.get("sha256") or len(content) != spec.get("bytes"):
                raise HTTPException(422, f"Hash de {name} não confere.")
            files[name] = content
    return manifest, files, key


# --------------------------------------------------------------------------- pacotes de dados
def export_data(db: Session, by: str, node_id: str | None = None) -> tuple[str, bytes]:
    """Na borda: a fila local para a central. Na central: o que uma borda deve receber desde o último envio."""
    cfg = sync.config(db)
    if not cfg.enabled:
        raise HTTPException(409, "Ative a sincronização para gerar pacotes de dados.")
    if cfg.role == "borda":
        records = sync.outbox(db)
        target = ""
        extra = {"ate": max((r["seq"] for r in records), default=cfg.pushed_seq)}
    else:
        node = db.get(EdgeNode, node_id or "")
        if node is None or node.revoked:
            raise HTTPException(404, "Borda não encontrada")
        pull = sync.build_pull(db, node, node.package_cursor)
        records = pull["registros"]
        target = node.id
        extra = {"cursor": pull["cursor"]}
        node.package_cursor = pull["cursor"]
        db.commit()
    body = json.dumps({"registros": records}, ensure_ascii=False, default=str).encode()
    return build(db, "dados", {"mudancas.json": body}, target=target, extra=extra, by=by)


def import_package(db: Session, data: bytes, by: str) -> dict[str, Any]:
    manifest, files, key = verify(db, data)
    cfg = sync.config(db)
    if db.get(PackageRecord, manifest["id"]) is not None:
        raise HTTPException(409, "Este pacote já foi importado ou gerado aqui.")
    if manifest.get("destino") and manifest["destino"] != cfg.node_id:
        raise HTTPException(422, f"Pacote destinado a {manifest['destino']}, não a esta instalação.")
    record = PackageRecord(id=manifest["id"], direction="importado", kind=manifest["tipo"],
                           origin=manifest.get("origem", ""), target=manifest.get("destino", ""),
                           signer=key.fingerprint, version=manifest.get("versao", ""), bytes=len(data),
                           status="rejeitado", by=by)
    try:
        if manifest["tipo"] == "dados":
            result = _import_data(db, cfg, manifest, files)
            record.status, record.detail = "aplicado", result
        else:
            result = _stage_update(manifest, files)
            record.status, record.detail = "preparado", result
    except HTTPException as exc:
        db.rollback()
        record.detail = {"erro": exc.detail}
        db.add(record)
        db.commit()
        raise
    db.add(record)
    db.commit()
    return package_dict(record)


def _import_data(db: Session, cfg, manifest: dict[str, Any], files: dict[str, bytes]) -> dict[str, Any]:
    if not cfg.enabled:
        raise HTTPException(409, "Ative a sincronização antes de importar dados.")
    try:
        records = json.loads(files["mudancas.json"])["registros"]
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, "Pacote de dados sem mudancas.json válido.") from exc
    if cfg.role == "central":
        node = db.get(EdgeNode, manifest.get("origem", ""))
        if node is None or node.revoked:
            raise HTTPException(403, "Pacote de uma borda que esta central não registrou.")
        return sync.accept_push(db, node, records)
    result = sync.apply_records(db, records)
    cfg = sync.config(db)
    cfg.cursor_full = max(cfg.cursor_full, int(manifest.get("cursor", 0)))
    db.commit()
    return result


# --------------------------------------------------------------------------- atualizações
def build_update(db: Session, version: str, notes: str, files: dict[str, bytes], by: str) -> tuple[str, bytes]:
    if not version.strip() or not all(ch.isalnum() or ch in ".-_" for ch in version):
        raise HTTPException(422, "Versão: letras, números, ponto, hífen e sublinhado.")
    release = json.dumps({"versao": version, "notas": notes, "arquivos": sorted(files)}, ensure_ascii=False).encode()
    return build(db, "atualizacao", {**files, "release.json": release}, version=version, by=by)


def _stage_update(manifest: dict[str, Any], files: dict[str, bytes]) -> dict[str, Any]:
    version = manifest.get("versao") or ""
    if not version or not all(ch.isalnum() or ch in ".-_" for ch in version):
        raise HTTPException(422, "Pacote de atualização sem versão válida.")
    folder = Path(get_settings().atualizacoes_dir) / version
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        dest = (folder / name).resolve()
        if folder.resolve() not in dest.parents:
            raise HTTPException(422, "Caminho de arquivo inválido.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
    return {"pasta": str(folder), "arquivos": sorted(files)}


def _run(command: str, folder: str) -> dict[str, Any]:
    args = shlex.split(command) + [folder]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=900, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"codigo": -1, "saida": str(exc)}
    return {"codigo": p.returncode, "saida": (p.stdout + p.stderr)[-4000:]}


def health(db: Session) -> dict[str, Any]:
    url = get_settings().saude_url
    if url:
        try:
            r = httpx.get(url, timeout=20)
            return {"ok": r.status_code == 200, "detalhe": f"{url} respondeu {r.status_code}"}
        except httpx.HTTPError as exc:
            return {"ok": False, "detalhe": f"{url}: {exc}"}
    try:
        db.execute(text("SELECT 1"))
        return {"ok": True, "detalhe": "banco de dados respondeu"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detalhe": str(exc)}


def install_update(db: Session, pkg_id: str, by: str) -> dict[str, Any]:
    record = db.get(PackageRecord, pkg_id)
    if record is None or record.kind != "atualizacao" or record.direction != "importado":
        raise HTTPException(404, "Atualização não encontrada")
    if record.status not in {"preparado", "revertido"}:
        raise HTTPException(409, f"Atualização em estado {record.status}.")
    s = get_settings()
    if not s.comando_atualizacao:
        raise HTTPException(409, "Configure MIRANTE_COMANDO_ATUALIZACAO no servidor para instalar atualizações.")
    folder = record.detail.get("pasta", "")
    steps = {"instalacao": _run(s.comando_atualizacao, folder)}
    ok = steps["instalacao"]["codigo"] == 0
    if ok:
        steps["saude"] = health(db)
        ok = steps["saude"]["ok"]
    if ok:
        record.status = "instalado"
    else:
        steps["reversao"] = _run(s.comando_reversao, folder) if s.comando_reversao else {
            "codigo": None, "saida": "Sem comando de reversão configurado."}
        record.status = "revertido"
    record.detail = {**record.detail, "etapas": steps, "por": by, "em": datetime.now(UTC).isoformat()}
    db.commit()
    return package_dict(record)


def package_dict(p: PackageRecord) -> dict[str, Any]:
    return {"id": p.id, "direcao": p.direction, "tipo": p.kind, "origem": p.origin, "destino": p.target,
            "chave": p.signer, "versao": p.version, "bytes": p.bytes, "status": p.status, "detalhe": p.detail,
            "por": p.by, "em": p.at.isoformat() if p.at else None}


def list_packages(db: Session, limit: int = 50) -> list[dict]:
    return [package_dict(p) for p in db.scalars(select(PackageRecord).order_by(PackageRecord.at.desc()).limit(limit))]
