"""Marcações obrigatórias, habilitações, checkpoints de finalidade e registro de acesso a dados pessoais.

Regras, na linha dos controles obrigatórios descritos pela Palantir e adaptadas à LAI e à LGPD:
- Classificações (ostensivo < reservado < secreto < ultrassecreto) são hierárquicas.
- Controles (dados pessoais, sigilo fiscal...) são conjuntivos: é preciso ter todos os aplicados.
- Papéis não substituem marcações. No modo local de usuário único a pessoa tem todas as habilitações.
- Controles com checkpoint exigem finalidade, base legal e justificativa registradas antes da leitura.
- Marcação desconhecida nega o acesso.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import User
from ..models import Entity, EntityType, Relation
from ..platform_models import (
    Checkpoint,
    Identifier,
    Marking,
    MarkingGrant,
    PersonalDataAccess,
    RetentionPolicy,
    TrackPoint,
)

DEFAULT_MARKINGS = [
    ("OSTENSIVO", "Ostensivo", "Informação de acesso público.", "classificacao", 0, "#15803d", False),
    ("RESERVADO", "Reservado", "Classificação da LAI, art. 24, prazo de até 5 anos.", "classificacao", 1,
     "#a16207", False),
    ("SECRETO", "Secreto", "Classificação da LAI, art. 24, prazo de até 15 anos.", "classificacao", 2,
     "#c2410c", False),
    ("ULTRASSECRETO", "Ultrassecreto", "Classificação da LAI, art. 24, prazo de até 25 anos.", "classificacao", 3,
     "#b91c1c", False),
    ("DADOS_PESSOAIS", "Dados pessoais", "LGPD, art. 5º, I. A leitura exige finalidade e base legal registradas.",
     "controle", 0, "#6d28d9", True),
    ("DADOS_SENSIVEIS", "Dados pessoais sensíveis", "LGPD, art. 5º, II, e art. 11.", "controle", 0, "#9d174d", True),
    ("DADOS_SAUDE", "Dados de saúde de pacientes", "LGPD, art. 11, e sigilo profissional. Só para a equipe que "
     "presta o cuidado ou faz a gestão do leito.", "controle", 0, "#be123c", True),
    ("SIGILO_FISCAL", "Sigilo fiscal", "Código Tributário Nacional, art. 198.", "controle", 0, "#0f766e", True),
    ("INVESTIGACAO", "Investigação", "Apuração em curso. Compartilhar só com a equipe designada.", "controle", 0,
     "#1d4ed8", True),
    ("DEFESA", "Defesa", "Informação de interesse da defesa nacional.", "controle", 0, "#334155", False),
]

PURPOSES = {
    "politica_publica": "Execução de política pública",
    "controle_externo": "Controle interno ou externo de contratações",
    "investigacao": "Investigação ou apuração de infração",
    "seguranca_publica": "Segurança pública",
    "defesa_nacional": "Defesa nacional",
    "defesa_civil": "Proteção e defesa civil, tutela da vida",
    "processo": "Exercício regular de direitos em processo",
    "atendimento_titular": "Atendimento a pedido do titular",
    "integridade_terceiros": "Integridade e due diligence de terceiros",
    "prevencao_lavagem": "Prevenção à lavagem de dinheiro e ao financiamento do terrorismo",
    "protecao_credito": "Análise e proteção do crédito",
    "execucao_contrato": "Execução de contrato com o titular",
    "tutela_saude": "Tutela da saúde: assistência, gestão de leitos e regulação",
}

LEGAL_BASES = {
    "lgpd_7_ii": "LGPD, art. 7º, II: cumprimento de obrigação legal ou regulatória",
    "lgpd_7_iii": "LGPD, art. 7º, III: execução de políticas públicas pela administração",
    "lgpd_7_vi": "LGPD, art. 7º, VI: exercício regular de direitos em processo",
    "lgpd_7_vii": "LGPD, art. 7º, VII: proteção da vida ou da incolumidade física",
    "lgpd_11_ii_a": "LGPD, art. 11, II, a: dado sensível para obrigação legal",
    "lgpd_11_ii_e": "LGPD, art. 11, II, e: dado sensível para proteção da vida ou da incolumidade física",
    "lgpd_23": "LGPD, art. 23: tratamento pelo poder público em suas atribuições legais",
    "lgpd_4_iii": "LGPD, art. 4º, III: segurança pública, defesa nacional ou investigação penal",
    "lgpd_7_par3": "LGPD, art. 7º, §§ 3º e 4º: dado tornado público, com finalidade compatível",
    "lgpd_7_v": "LGPD, art. 7º, V: execução de contrato do qual o titular seja parte",
    "lgpd_7_ix": "LGPD, art. 7º, IX: legítimo interesse do controlador ou de terceiro",
    "lgpd_7_x": "LGPD, art. 7º, X: proteção do crédito",
    "lgpd_11_ii_f": "LGPD, art. 11, II, f: tutela da saúde por profissionais, serviços de saúde ou autoridade sanitária",
}

# Finalidades e bases por segmento da instalação (services/edition.py). Pessoa de direito privado não usa
# as bases próprias do poder público (art. 7º, III, e art. 23) nem a exceção do art. 4º, III (art. 4º, § 2º).
SEGMENT_PURPOSES = {
    "governo": ("politica_publica", "controle_externo", "investigacao", "seguranca_publica", "defesa_nacional",
                "defesa_civil", "tutela_saude", "processo", "atendimento_titular"),
    "empresas": ("integridade_terceiros", "prevencao_lavagem", "protecao_credito", "execucao_contrato",
                 "tutela_saude", "processo", "atendimento_titular"),
}
SEGMENT_BASES = {
    "governo": ("lgpd_7_ii", "lgpd_7_iii", "lgpd_7_vi", "lgpd_7_vii", "lgpd_11_ii_a", "lgpd_11_ii_e", "lgpd_11_ii_f",
                "lgpd_23", "lgpd_4_iii", "lgpd_7_par3"),
    "empresas": ("lgpd_7_ii", "lgpd_7_v", "lgpd_7_vi", "lgpd_7_vii", "lgpd_7_ix", "lgpd_7_x", "lgpd_11_ii_a",
                 "lgpd_11_ii_e", "lgpd_11_ii_f", "lgpd_7_par3"),
}
# Bases aceitas para cada controle de dado sensível: dado sensível só se trata pelas hipóteses do art. 11 (ou pela
# exceção do art. 4º, III). Dado de saúde de paciente segue o art. 11, II, f, quando quem acessa presta o cuidado ou
# faz a gestão do serviço, e as alíneas a (obrigação legal) e e (proteção da vida).
SENSITIVE_BASES = {
    "DADOS_SENSIVEIS": {"lgpd_11_ii_a", "lgpd_11_ii_e", "lgpd_11_ii_f", "lgpd_4_iii"},
    "DADOS_SAUDE": {"lgpd_11_ii_f", "lgpd_11_ii_a", "lgpd_11_ii_e"},
}
# Finalidades aceitas para cada controle (as demais seguem as regras gerais).
CONTROL_PURPOSES = {"DADOS_SAUDE": {"tutela_saude", "atendimento_titular", "processo"}}


def purposes() -> dict[str, str]:
    """Finalidades aceitas nesta instalação."""
    from .edition import current
    return {k: PURPOSES[k] for k in SEGMENT_PURPOSES[current().segment]}


def legal_bases() -> dict[str, str]:
    """Bases legais aceitas nesta instalação."""
    from .edition import current
    return {k: LEGAL_BASES[k] for k in SEGMENT_BASES[current().segment]}

# Finalidades de segurança pública e defesa só com a exceção do art. 4º, III, e vice-versa.
EXCEPTION_PURPOSES = {"seguranca_publica", "defesa_nacional", "investigacao"}
MAX_CHECKPOINT_HOURS = 12
REDACTED = "Dados pessoais protegidos"

_lock = threading.Lock()
_catalog: dict[str, Marking] = {}


def seed_markings(db: Session) -> None:
    for key, label, desc, cat, level, color, checkpoint in DEFAULT_MARKINGS:
        if db.get(Marking, key) is None:
            db.add(Marking(key=key, label=label, description=desc, category=cat, level=level, color=color,
                           requires_checkpoint=checkpoint))
    db.flush()
    invalidate()


def invalidate() -> None:
    with _lock:
        _catalog.clear()


def catalog(db: Session) -> dict[str, Marking]:
    with _lock:
        if not _catalog:
            for m in db.scalars(select(Marking)):
                db.expunge(m)
                _catalog[m.key] = m
        return dict(_catalog)


def marking_key(markings: Iterable[str]) -> str:
    return "|".join(sorted({m.upper() for m in markings if m}))


def apply_markings(entity: Entity, markings: Iterable[str]) -> None:
    merged = sorted({*(entity.markings or []), *(m.upper() for m in markings if m)})
    entity.markings = merged
    entity.marking_key = marking_key(merged)


def replace_markings(entity: Entity, markings: Iterable[str]) -> None:
    entity.markings = sorted({m.upper() for m in markings if m})
    entity.marking_key = marking_key(entity.markings)


@dataclass(frozen=True)
class Clearance:
    username: str
    level: int
    controls: frozenset[str]
    unrestricted: bool = False

    def can_see(self, markings: Iterable[str], cat: dict[str, Marking]) -> bool:
        if self.unrestricted:
            return all(m in cat for m in markings)
        for key in markings:
            spec = cat.get(key)
            if spec is None:
                return False
            if spec.category == "classificacao" and spec.level > self.level:
                return False
            if spec.category == "controle" and key not in self.controls:
                return False
        return True


def clearance(db: Session, user: User) -> Clearance:
    cat = catalog(db)
    if user.local:
        return Clearance(user.username, max((m.level for m in cat.values()), default=0),
                         frozenset(k for k, m in cat.items() if m.category == "controle"), True)
    keys = {g.upper() for g in user.grants}
    keys |= set(db.scalars(select(MarkingGrant.marking).where(MarkingGrant.username == user.username)))
    level = max((cat[k].level for k in keys if k in cat and cat[k].category == "classificacao"), default=0)
    controls = frozenset(k for k in keys if k in cat and cat[k].category == "controle")
    return Clearance(user.username, level, controls)


def allowed_keys(db: Session, clr: Clearance) -> list[str]:
    """Combinações de marcação existentes que a pessoa pode ver (sempre inclui a vazia)."""
    cat = catalog(db)
    combos = set(db.scalars(select(Entity.marking_key).distinct()))
    return sorted({""} | {c for c in combos if c and clr.can_see(c.split("|"), cat)})


def visible_filter(db: Session, clr: Clearance):
    return Entity.marking_key.in_(allowed_keys(db, clr))


def visible_ids(db: Session, clr: Clearance, ids: Iterable[str]) -> set[str]:
    ids = list(set(ids))
    if not ids:
        return set()
    cat = catalog(db)
    out = set()
    for start in range(0, len(ids), 500):
        for eid, key in db.execute(select(Entity.id, Entity.marking_key).where(Entity.id.in_(ids[start:start + 500]))):
            if not key or clr.can_see(key.split("|"), cat):
                out.add(eid)
    return out


def checkpoint_markings(markings: Iterable[str], cat: dict[str, Marking]) -> list[str]:
    return [m for m in markings if m in cat and cat[m].requires_checkpoint]


def active_checkpoints(db: Session, username: str) -> dict[str, Checkpoint]:
    now = datetime.now(UTC)
    rows = db.scalars(select(Checkpoint).where(Checkpoint.username == username, Checkpoint.revoked.is_(False))
                      .order_by(Checkpoint.id))
    out = {}
    for c in rows:
        expires = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=UTC)
        if expires > now:
            out[c.marking] = c
    return out


def checkpoint_required(markings: list[str], cat: dict[str, Marking]) -> HTTPException:
    m = markings[0]
    allowed_purposes, allowed_bases = purposes(), legal_bases()
    if m in CONTROL_PURPOSES:
        allowed_purposes = {k: v for k, v in allowed_purposes.items() if k in CONTROL_PURPOSES[m]}
    if m in SENSITIVE_BASES:
        allowed_bases = {k: v for k, v in allowed_bases.items() if k in SENSITIVE_BASES[m]}
    return HTTPException(428, {
        "checkpoint": m, "label": cat[m].label,
        "message": f"Registre a finalidade e a base legal para acessar dados marcados como {cat[m].label}.",
        "purposes": allowed_purposes, "legal_bases": allowed_bases,
    })


def guard_entity(db: Session, user: User, entity: Entity, action: str = "ler", detail: str = "") -> None:
    """Nega com 404 o que a pessoa não pode ver e exige checkpoint para controles sensíveis."""
    cat = catalog(db)
    clr = clearance(db, user)
    markings = entity.markings or []
    if not clr.can_see(markings, cat):
        raise HTTPException(404, "Entidade não encontrada")
    needed = checkpoint_markings(markings, cat)
    if not needed:
        return
    active = active_checkpoints(db, user.username)
    missing = [m for m in needed if m not in active]
    if missing:
        raise checkpoint_required(missing, cat)
    for m in needed:
        db.add(PersonalDataAccess(username=user.username, entity_id=entity.id, checkpoint_id=active[m].id,
                                  action=action[:24], detail=detail[:500]))
    db.commit()


def presenter(db: Session, user: User):
    """Função que resume entidades para listas, ocultando o nome sem checkpoint ativo."""
    cat = catalog(db)
    active = active_checkpoints(db, user.username)
    logged: list[PersonalDataAccess] = []

    def present(e: Entity, payload: dict[str, Any]) -> dict[str, Any]:
        needed = checkpoint_markings(e.markings or [], cat)
        payload["markings"] = e.markings or []
        if needed and any(m not in active for m in needed):
            payload.update(name=REDACTED, description="", properties={}, redacted=True)
            return payload
        for m in needed:
            logged.append(PersonalDataAccess(username=user.username, entity_id=e.id,
                                             checkpoint_id=active[m].id, action="listar"))
        return payload

    def flush() -> None:
        if logged:
            db.add_all(logged)
            db.commit()
            logged.clear()

    present.flush = flush  # type: ignore[attr-defined]
    return present


def redact_properties(db: Session, user: User, type_key: str, props: dict[str, Any]) -> dict[str, Any]:
    """Propriedades com marcação própria no esquema do tipo somem para quem não tem a marcação."""
    et = db.get(EntityType, type_key)
    schema = (et.properties_schema if et else {}) or {}
    cat = catalog(db)
    clr = clearance(db, user)
    active = None
    out = {}
    for k, v in (props or {}).items():
        mark = (schema.get(k) or {}).get("marking")
        if mark:
            if not clr.can_see([mark], cat):
                continue
            if cat[mark].requires_checkpoint:
                active = active if active is not None else active_checkpoints(db, user.username)
                if mark not in active:
                    out[k] = "[protegido]"
                    continue
        out[k] = v
    return out


def open_checkpoint(db: Session, user: User, marking: str, purpose: str, legal_basis: str, justification: str,
                    hours: int, reference: str = "") -> Checkpoint:
    cat = catalog(db)
    if marking not in cat or not cat[marking].requires_checkpoint:
        raise HTTPException(422, "Esta marcação não exige checkpoint.")
    if not clearance(db, user).can_see([marking], cat):
        raise HTTPException(403, "Você não tem habilitação para esta marcação.")
    if legal_basis == "lgpd_4_iii" and legal_basis not in legal_bases():
        raise HTTPException(422, "A exceção do art. 4º, III, não vale para pessoa de direito privado "
                                 "(LGPD, art. 4º, § 2º).")
    if purpose not in purposes() or legal_basis not in legal_bases():
        raise HTTPException(422, "Escolha uma finalidade e uma base legal da lista desta instalação.")
    if (legal_basis == "lgpd_4_iii") != (purpose in EXCEPTION_PURPOSES):
        raise HTTPException(422, "A exceção do art. 4º, III, cobre apenas segurança pública, defesa e investigação.")
    if marking == "DADOS_SENSIVEIS" and legal_basis not in SENSITIVE_BASES[marking]:
        raise HTTPException(422, "Dados sensíveis exigem base do art. 11 ou a exceção do art. 4º, III.")
    if marking == "DADOS_SAUDE" and legal_basis not in SENSITIVE_BASES[marking]:
        raise HTTPException(422, "Dados de saúde de pacientes exigem a base do art. 11, II, f (tutela da saúde), "
                                 "a (obrigação legal) ou e (proteção da vida).")
    if marking in CONTROL_PURPOSES and purpose not in CONTROL_PURPOSES[marking]:
        raise HTTPException(422, "Dados de saúde de pacientes só podem ser abertos para tutela da saúde, atendimento "
                                 "ao titular ou processo.")
    if len(justification.strip()) < 20:
        raise HTTPException(422, "Descreva a justificativa com pelo menos 20 caracteres.")
    hours = max(1, min(hours, MAX_CHECKPOINT_HOURS))
    item = Checkpoint(username=user.username, marking=marking, purpose=purpose, legal_basis=legal_basis,
                      justification=justification.strip(), reference=reference.strip()[:120],
                      expires_at=datetime.now(UTC) + timedelta(hours=hours))
    db.add(item)
    db.commit()
    return item


def checkpoint_dict(c: Checkpoint) -> dict[str, Any]:
    return {"id": c.id, "username": c.username, "marking": c.marking, "purpose": c.purpose,
            "purpose_label": PURPOSES.get(c.purpose, c.purpose), "legal_basis": c.legal_basis,
            "legal_basis_label": LEGAL_BASES.get(c.legal_basis, c.legal_basis), "justification": c.justification,
            "reference": c.reference, "created_at": _iso(c.created_at), "expires_at": _iso(c.expires_at),
            "revoked": c.revoked}


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


def pseudonym(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def subject_report(db: Session, entity: Entity) -> dict[str, Any]:
    """Relatório para atender o titular (LGPD, arts. 18 e 19): dados, origens, vínculos e acessos."""
    rels = db.scalars(select(Relation).where((Relation.source_id == entity.id) | (Relation.target_id == entity.id)))
    accesses = db.scalars(select(PersonalDataAccess).where(PersonalDataAccess.entity_id == entity.id)
                          .order_by(PersonalDataAccess.id.desc()).limit(500))
    checkpoints = {c.id: c for c in db.scalars(select(Checkpoint).where(Checkpoint.id.in_(
        select(PersonalDataAccess.checkpoint_id).where(PersonalDataAccess.entity_id == entity.id))))}
    return {
        "titular": {"id": entity.id, "nome": entity.name, "tipo": entity.type_key, "propriedades": entity.properties,
                    "origem": entity.source, "marcacoes": entity.markings,
                    "atualizado_em": _iso(entity.updated_at)},
        "identificadores": [{"esquema": i.scheme, "valor": i.value, "origem": i.source}
                            for i in db.scalars(select(Identifier).where(Identifier.entity_id == entity.id))],
        "vinculos": [{"tipo": r.kind, "origem": r.source_id, "destino": r.target_id, "fonte": r.source,
                      "inicio": r.valid_from.isoformat() if r.valid_from else None,
                      "fim": r.valid_to.isoformat() if r.valid_to else None} for r in rels],
        "acessos": [{"em": _iso(a.at), "acao": a.action,
                     "finalidade": PURPOSES.get(checkpoints[a.checkpoint_id].purpose) if a.checkpoint_id in checkpoints
                     else None,
                     "base_legal": LEGAL_BASES.get(checkpoints[a.checkpoint_id].legal_basis)
                     if a.checkpoint_id in checkpoints else None} for a in accesses],
        "observacao": "Os nomes de quem acessou ficam no registro interno e são fornecidos conforme o art. 19.",
    }


def apply_retention(db: Session, policy: RetentionPolicy, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=policy.days)
    result: dict[str, Any] = {"alvo": policy.target, "acao": policy.action}
    if policy.target == "acesso":
        n = db.execute(delete(PersonalDataAccess).where(PersonalDataAccess.at < cutoff)).rowcount
        result["removidos"] = n
    elif policy.target == "trilha":
        n = db.execute(delete(TrackPoint).where(TrackPoint.t < cutoff)).rowcount
        result["removidos"] = n
    else:
        stmt = select(Entity).where(Entity.updated_at < cutoff)
        if policy.type_key:
            stmt = stmt.where(Entity.type_key == policy.type_key)
        if policy.marking:
            stmt = stmt.where(Entity.marking_key.like(f"%{policy.marking}%"))
        count = 0
        for e in db.scalars(stmt):
            if policy.action == "excluir":
                db.execute(delete(Relation).where((Relation.source_id == e.id) | (Relation.target_id == e.id)))
                db.delete(e)
            else:
                e.name = f"Titular anonimizado {pseudonym(e.id)[:8]}"
                e.description = ""
                e.properties = {k: v for k, v in (e.properties or {}).items() if k in {"uf", "municipio_ibge"}}
                e.search_text = ""
                db.execute(delete(Identifier).where(Identifier.entity_id == e.id))
            count += 1
        result["entidades"] = count
    policy.last_run_at = now
    policy.last_result = result
    db.commit()
    return result
