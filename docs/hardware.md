# Hardware e modelos de IA

A plataforma em si (Postgres, API, interface, Node-RED) usa cerca de **1,5–2 GB de RAM**. O que pesa é o modelo de linguagem.

| RAM | Modelo sugerido (`OLLAMA_MODEL`) | Download aprox. | Comentário |
| --- | --- | --- | --- |
| 8 GB | `qwen2.5:1.5b` ou `qwen2.5:3b` | 1–2 GB | respostas curtas; tool calling menos confiável |
| 16 GB | `qwen2.5:7b` (padrão) | 4,7 GB | bom equilíbrio na CPU |
| 32 GB | `qwen2.5:14b` | 9 GB | melhor raciocínio nos agentes |
| 64 GB | `qwen2.5:32b` | 20 GB | lento na CPU; ideal com GPU |

Embeddings: `nomic-embed-text` (~270 MB, 768 dimensões). Se trocar por outro modelo de embeddings, ajuste `MIRANTE_EMBED_DIM` **antes** da primeira inicialização do banco e reindexe.

## GPU

- **NVIDIA:** instale o `nvidia-container-toolkit`, gere a especificação CDI (`sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`) e descomente o bloco `devices` do serviço `ollama` em `compose.yaml`.
- **Apple Silicon / AMD:** o mais simples é instalar o Ollama diretamente no sistema (usa Metal/ROCm) e apontar o Mirante para ele com `OLLAMA_URL=http://host.containers.internal:11434` (Podman) ou `http://host.docker.internal:11434` (Docker), subindo sem o perfil `ai`.

## Disco

- Imagens dos contêineres: ~3 GB.
- Banco após o pipeline padrão: algumas centenas de MB (cresce com os focos de calor; apague eventos antigos se necessário).
- Modelos de IA: conforme a tabela acima.
