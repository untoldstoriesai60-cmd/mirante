"""Governança: autenticação via Keycloak (OIDC/JWT), RBAC por papéis e trilha de auditoria.

Com MIRANTE_AUTH_ENABLED=false (padrão para uso individual) todo acesso é tratado como o usuário local
"local" com papel admin — ainda assim auditado.
"""

import logging
import time
from dataclasses import dataclass, field
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware

from .config import get_settings
from .db import SessionLocal
from .models import AuditLog

log = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)

ROLES = ["viewer", "analyst", "admin"]
POLICIES = {
    "viewer": ["Ler dashboards, mapas, grafo, busca e analytics", "Usar o Copiloto de IA", "Salvar painéis pessoais"],
    "analyst": ["Tudo de viewer", "Executar coletas de dados", "Criar/editar entidades e relações",
                "Rodar cenários e agentes", "Executar SQL analítico", "Importar séries",
                "Compartilhar painéis, executar pipelines e revisar propostas conforme acesso ao projeto"],
    "admin": ["Tudo de analyst", "Editar ontologia (tipos)", "Gerenciar agentes", "Ver trilha de auditoria",
              "Sincronizar grafo AGE"],
}


@dataclass
class User:
    username: str
    roles: list[str] = field(default_factory=list)
    email: str | None = None
    name: str | None = None
    # Habilitações e marcações vindas do provedor de identidade (papéis "habilitacao:X" e "marcacao:X").
    grants: list[str] = field(default_factory=list)
    local: bool = False

    def has(self, role: str) -> bool:
        if "admin" in self.roles:
            return True
        if role == "viewer":
            return bool(set(self.roles) & {"viewer", "analyst"})
        return role in self.roles


LOCAL_USER = User(username="local", roles=["admin"], name="Usuário local", local=True)


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    s = get_settings()
    return jwt.PyJWKClient(f"{s.keycloak_url}/realms/{s.keycloak_realm}/protocol/openid-connect/certs",
                           cache_keys=True)


def decode_token(token: str) -> User:
    s = get_settings()
    key = _jwks_client().get_signing_key_from_jwt(token).key
    claims = jwt.decode(token, key, algorithms=["RS256"], options={"verify_aud": False},
                        issuer=f"{s.keycloak_public_url or s.keycloak_url}/realms/{s.keycloak_realm}")
    realm = claims.get("realm_access", {}).get("roles", [])
    roles = [r for r in realm if r in ROLES]
    grants = [r.split(":", 1)[1].upper() for r in realm if r.startswith(("habilitacao:", "marcacao:"))]
    return User(username=claims.get("preferred_username", claims.get("sub", "?")), roles=roles,
                email=claims.get("email"), name=claims.get("name"), grants=grants)


def current_user(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    s = get_settings()
    if not s.auth_enabled:
        user = LOCAL_USER
    elif s.automation_token and request.headers.get("X-Mirante-Token") == s.automation_token:
        user = User(username="automacao", roles=["analyst"], name="Automação (Node-RED)")
    else:
        if cred is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token ausente", {"WWW-Authenticate": "Bearer"})
        try:
            user = decode_token(cred.credentials)
        except Exception as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Token inválido: {exc}") from exc
    request.state.user = user
    return user


def require(role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if not user.has(role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requer papel '{role}'")
        return user

    return dep


class AuditMiddleware(BaseHTTPMiddleware):
    """Registra toda operação que altera estado (POST/PUT/PATCH/DELETE) e todo acesso negado."""

    async def dispatch(self, request: Request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} or response.status_code in {401, 403}:
            user: User | None = getattr(request.state, "user", None)
            try:
                with SessionLocal() as db:
                    db.add(AuditLog(
                        username=user.username if user else "anônimo", roles=user.roles if user else [],
                        method=request.method, path=request.url.path,
                        status_code=response.status_code, duration_ms=round((time.perf_counter() - t0) * 1000, 1),
                        client=request.client.host if request.client else "",
                    ))
                    db.commit()
            except Exception:  # auditoria nunca derruba a requisição
                log.exception("Falha ao gravar auditoria")
        return response
