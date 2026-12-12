"""Configuração central da plataforma (variáveis de ambiente com prefixo MIRANTE_)."""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MIRANTE_", env_file=".env", extra="ignore")

    app_name: str = "Mirante"
    database_url: str = "postgresql+psycopg://mirante:mirante@localhost:5432/mirante"

    # IA local (Ollama)
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_embed_model: str = "nomic-embed-text"
    embed_dim: int = 768
    llm_timeout: float = 180.0

    # Autenticação (Keycloak). Desligada por padrão para uso individual local.
    auth_enabled: bool = False
    keycloak_url: str = "http://localhost:8080"
    keycloak_realm: str = "mirante"
    keycloak_client_id: str = "mirante-web"
    # URL pública (vista pelo navegador) usada no "iss" dos tokens; padrão = keycloak_url
    keycloak_public_url: str | None = None
    # Alias de um provedor OIDC já homologado no Keycloak do operador.
    keycloak_idp_hint: str = ""
    bulletin_key: SecretStr = SecretStr("")

    @field_validator("bulletin_key")
    @classmethod
    def validate_bulletin_key(cls, value):
        if value and len(value.get_secret_value().encode()) < 32:
            raise ValueError("A chave dos informes precisa ter ao menos 32 bytes.")
        return value

    # Token de serviço para automações (Node-RED) quando a autenticação está ligada
    automation_token: str | None = None

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Automação (URL interna usada pela API e URL pública aberta no navegador)
    nodered_url: str = "http://localhost:1880"
    nodered_public_url: str = "http://localhost:1880"

    # Coleta de dados
    http_timeout: float = 45.0
    user_agent: str = "Mirante/0.1 (plataforma open source de inteligencia; uso nao comercial)"
    seed_on_startup: bool = True
    ingest_worker: bool = True
    local_maps: bool = False

    # Endereços e credenciais ficam no servidor. A interface recebe apenas os nomes.
    import_apis: dict[str, str] = {}
    import_databases: dict[str, dict[str, str]] = {}


@lru_cache
def get_settings() -> Settings:
    return Settings()
