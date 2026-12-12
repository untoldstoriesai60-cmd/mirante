# Arquitetura

O Mirante é um monólito modular: uma API FastAPI que concentra o motor de ontologia e os serviços analíticos, uma SPA React servida pela mesma API em produção, e serviços auxiliares opcionais (Ollama, Node-RED, Keycloak) ligados por HTTP. Tudo roda localmente.

## Áreas de trabalho

O seletor em `/` leva a Atlas, Núcleo, IA, Infra e Defesa. As rotas e telas carregadas sob demanda ficam em `frontend/src/App.tsx`. O catálogo visual e os atalhos estão em `frontend/src/lib/products.ts`. O mesmo componente de navegação resolve o produto a partir da rota, inclusive ao abrir um link direto. Os endereços antigos de coletas e Assistente funcionam e `/?project=ID` encaminha para o Atlas.

As consultas complementares ficam em `backend/app/api/workspaces.py`. O monitoramento usa a thread do worker desta API. A linhagem aplica as permissões do projeto e a visibilidade dos painéis pessoais. A avaliação chama a mesma busca do Assistente sem enviar as respostas esperadas ao mecanismo de busca. Consulte [produtos e limites](produtos.md).

## Componentes

| Camada | Onde | Papel |
| --- | --- | --- |
| Interface | `frontend/` (React 19, Vite) | Quatro áreas com mapas MapLibre, globo Cesium, grafo Cytoscape, gráficos ECharts |
| API | `backend/app/api/` | REST em `/api/*` e SSE para o Assistente |
| Ontologia | `backend/app/services/ontology.py`, `seed/ontology.json` | Tipos, esquemas de propriedades, relações e ações |
| Conectores | `backend/app/connectors/` | Coleta das fontes públicas para o modelo canônico |
| Grafo | `services/graph.py` | NetworkX para métricas e caminhos; Apache AGE para Cypher |
| Busca | `services/search.py` | Texto normalizado (sem acento) + embeddings (pgvector) |
| Risco | `services/risk.py` | Score por ativo a partir de eventos próximos |
| Cenários | `services/scenarios.py` | Macro, logística e queimadas — ver `cenarios.md` |
| Análise de séries | `services/analytics.py` | Snapshot em DuckDB para SQL analítico somente-leitura |
| IA | `services/llm.py`, `copilot.py`, `agents.py` | Cliente Ollama, RAG com streaming, agentes LangGraph |
| Governança | `backend/app/auth.py` | JWT do Keycloak, RBAC, token de automação, auditoria |

## Modelo de dados

Tudo converge para poucas tabelas no PostgreSQL:

- **entity_types** — a ontologia: `key`, rótulo, ícone, cor, `properties_schema` (JSON) e `actions`.
- **entities** — instâncias com id legível (`uf:SP`, `porto:santos`, `usina:aneel:<CEG>`), coordenadas, `properties` (JSONB), `search_text` normalizado e, com pgvector, `embedding_vec vector(768)`.
- **relations** — arestas tipadas (`pertence_a`, `faz_fronteira`, `conecta`, `regula`, `abrange`, `fornece_dados`, `localizado_em`), únicas por (origem, destino, tipo).
- **indicators** / **observations** — séries temporais; uma observação é única por (indicador, entidade, data), o que torna as coletas idempotentes.
- **events** — fatos datados e georreferenciados: `fire`, `earthquake`, `natural_event`, `news`.
- **projects**, **project_members**, **incidents** e **incident_actions** guardam o escopo das equipes, a fotografia das evidências e a sequência de decisões.
- **source_records** mantém as versões normalizadas, a data de referência quando disponível, a URL e a coleta de origem.
- **queue_state** guarda a concessão do worker.
- **ingestion_runs**, **agents**, **scenarios**, **audit_log** — operação, configuração e rastreabilidade.

### Por que o grafo existe duas vezes?

As relações vivem em tabelas relacionais (fonte da verdade). Para análise, o serviço de grafo monta um `networkx.Graph` em memória (centralidade, pontes, caminho mínimo, simulação de interrupção). Quando a extensão **Apache AGE** está instalada, `POST /api/graph/age/sync` projeta as mesmas entidades e relações no grafo `mirante`, e o console Cypher (`POST /api/graph/cypher`) consulta-o em modo somente-leitura. Sem AGE, tudo continua funcionando exceto o Cypher.

### Detecção de capacidades

No início, `init_db()` tenta `CREATE EXTENSION vector` e `CREATE EXTENSION age`. O resultado aparece em `GET /api/status` e a interface se adapta. Com SQLite (testes e desenvolvimento rápido), ambas ficam desligadas e a busca semântica usa similaridade de cosseno em Python.

## Fluxos principais

O endpoint `POST /api/connectors/{key}/run` coloca um `IngestionRun` na fila persistente. Um worker iniciado com o FastAPI busca os lotes em ordem de criação e renova sua concessão de 90 segundos a cada 25 segundos. Uma interrupção permite que outro worker retome o lote após o vencimento. Os dados, as versões, os casos e o resultado da coleta são confirmados na mesma transação. `MIRANTE_INGEST_WORKER=false` desativa o consumo na instância. O conector usa `IngestContext.get_json`, que faz retentativas com backoff para erros de rede, 5xx e 429, e grava via `services/store.py` (upserts idempotentes). Ao terminar, o snapshot do DuckDB é invalidado.

**Análise de séries.** A cada consulta (com cache de 60 s), as tabelas `observations`, `events` e `entities` são exportadas para CSV temporário e carregadas num DuckDB em memória com `enable_external_access=false`. Só `SELECT`/`WITH` são aceitos; palavras-chave de escrita ou acesso a arquivos são rejeitadas.

**Assistente.** A pergunta é normalizada, as entidades citadas são localizadas (texto e, se houver, embeddings), e o contexto (detalhes, indicadores recentes, eventos, riscos) vai para o Qwen como mensagem de sistema. A resposta volta por SSE (`refs`, `token`, `error`, `done`).

**Agentes.** Cada agente tem prompt, modelo e uma lista de ferramentas habilitadas. O `run_agent` monta um `StateGraph` do LangGraph (llm → ferramentas → llm) usando o tool calling nativo do Ollama; ferramentas não habilitadas são bloqueadas. Se o LangGraph não estiver instalado, um laço equivalente em Python puro é usado.

**Automação.** O Node-RED chama a API com o cabeçalho `X-Mirante-Token` (variável `MIRANTE_AUTOMATION_TOKEN`), que autentica como o usuário técnico `automacao` com papel `analyst`. Os fluxos prontos ficam em `infra/node-red/flows.json`.

## Segurança

Ver [seguranca.md](seguranca.md).
