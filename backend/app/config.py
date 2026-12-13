"""Configuração central da plataforma (variáveis de ambiente com prefixo MIRANTE_)."""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MIRANTE_", env_file=".env", extra="ignore")

    app_name: str = "Mirante"
    database_url: str = "postgresql+psycopg://mirante:mirante@localhost:5432/mirante"

    # Edição da instalação (docs/comercial.md): completa, governo, defesa, empresas, saude_publica ou hospitais.
    edicao: str = "completa"
    # Nome do cliente desta instalação, exibido em Infra → Monitoramento.
    cliente: str = ""
    # Produtos ligados, separados por vírgula. Vazio usa os produtos da edição.
    produtos: str = ""
    # Módulos desligados, separados por vírgula: cop, abrigos, exercicios, prontidao, precos, hospital, rede_saude.
    modulos_desligados: str = ""
    # Saúde (docs/hospitais.md): chave para pseudonimizar identificadores de pacientes e cifrar nomes em repouso.
    # Vazia, o Mirante gera uma chave e a guarda no próprio banco, o que só serve para avaliação.
    saude_chave: SecretStr = SecretStr("")
    # Horas sem confirmação no prontuário até uma ação do hospital virar divergência.
    saude_conciliacao_horas: int = 6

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
    # Catálogo STAC das cenas entregues aos pedidos de observação e intervalo da conferência automática (0 desliga).
    stac_url: str = "https://data.inpe.br/bdc/stac/v1"
    observation_check_minutes: int = 180

    # Endereços e credenciais ficam no servidor. A interface recebe apenas os nomes.
    import_apis: dict[str, str] = {}
    import_databases: dict[str, dict[str, str]] = {}
    # Destinos de escrita das ações (nome -> URL HTTPS). A interface escolhe apenas pelo nome.
    action_webhooks: dict[str, str] = {}
    # Fontes de sistemas do cliente: credenciais por nome, nunca enviadas à interface.
    source_secrets: dict[str, dict[str, str]] = {}
    source_folder_root: str = "./data/entrada"
    # Lake de dados em Parquet
    lake_dir: str = "./data/lake"
    # Chaves opcionais de fontes externas
    transparencia_api_key: SecretStr = SecretStr("")
    aisstream_key: SecretStr = SecretStr("")
    firms_map_key: SecretStr = SecretStr("")
    opensky_client_id: str = ""
    opensky_client_secret: SecretStr = SecretStr("")
    # Quadro operacional: coletas ao vivo enfileiradas pelo worker (0 desliga) e retenção das trilhas.
    cop_refresh_seconds: int = 0
    cop_live_connectors: list[str] = ["opensky_estados"]
    cop_keep_days: int = 7
    # IA governada: exige que outra pessoa aprove a proposta feita a pedido de alguém.
    ia_revisao_outra_pessoa: bool = False
    # Borda e pacotes: pasta das chaves de assinatura e das atualizações preparadas.
    chaves_dir: str = "./data/chaves"
    atualizacoes_dir: str = "./data/atualizacoes"
    # Comandos que instalam e revertem uma atualização preparada (recebem a pasta do pacote).
    comando_atualizacao: str = ""
    comando_reversao: str = ""
    # Endereço consultado depois de instalar uma atualização; vazio usa a verificação interna.
    saude_url: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
