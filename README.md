# Mirante

**Plataforma open source de inteligência estratégica do Brasil — 100% local, custo R$ 0.**

[Site do projeto](https://mirante-gilt.vercel.app/) · [Documentação](docs/) · [Como contribuir](CONTRIBUTING.md)

**Do preço à evidência.** [Compare o preço de 200 pacotes de papel em Campinas](https://mirante-gilt.vercel.app/precos/?qtd=200). Leve o recorte para o Núcleo, confira quais itens fazem parte da mesma compra e teste o assistente em português com as fontes abertas. [Guia de pesquisa de preços](docs/precos.md) · [Estudo de produtos e oportunidades no Brasil](docs/nucleo-brasil.md)

[![Atlas municipal do Mirante com indicadores de saúde no Pará](site/assets/img/mirante-atlas.png)](https://mirante-gilt.vercel.app/atlas/)

<sub>[Abrir o Atlas municipal](https://mirante-gilt.vercel.app/atlas/) · [Conferir a rede hospitalar em cinco telas](https://mirante-gilt.vercel.app/defesa/prontidao/) · [Vídeo da versão anterior](https://mirante-gilt.vercel.app/assets/video/demo.mp4)</sub>

O Mirante reúne num só lugar dados públicos reais (IBGE, Banco Central, INPE, ANEEL, PNCP, NASA, USGS, Banco Mundial, OpenStreetMap, Open-Meteo, GDELT…), um grafo de conhecimento com ontologia própria, mapas 2D/3D, análise de risco, simulação de cenários e um assistente de IA que roda **no seu computador** via Ollama + Qwen. Nenhum serviço pago, nenhuma nuvem contratada: tudo sobe com um comando e abre em `http://localhost:3000`.

> Status: **v0.1 (alfa)**. Funcional de ponta a ponta, mas ainda jovem. Veja [o que funciona e o que falta](#status-honesto).

---

## Seis produtos, uma instalação

Abra o Mirante em `/` e escolha uma área. Para trocar de produto, use o nome no menu lateral ou o menu superior no celular. O login e os dados são compartilhados.

Cada instalação liga só a edição contratada: `completa` (padrão, para demonstração), `governo`, `defesa`, `empresas`, `saude_publica` ou `hospitais`. O servidor recusa as rotas dos módulos desligados, e a Defesa só liga no segmento governo. Veja [Governo e empresas: como separar e vender](docs/comercial.md).

| Produto | Entrada | Para que serve |
| --- | --- | --- |
| **Atlas** | `/atlas` | Cadastrar ativos e raios de cobertura, salvar recortes por UF, comparar mapa e linha do tempo, exportar GeoJSON, revisar casos e investigar empresas, contratos e sanções. |
| **Núcleo** | `/nucleo` | Conectar fontes, transformar dados no lake, resolver entidades duplicadas, definir tipos de ação, explorar objetos, minerar processos, pesquisar preços, revisar compras e montar aplicativos, painéis e automações. |
| **IA** | `/ia` | Localizar trechos em PDFs, consultar o Assistente, configurar agentes, testar evidências e comparar versões do assistente de preços. |
| **Infra** | `/infra` | Verificar a saúde e a edição da instalação, conferir filas, gerenciar acessos, marcações e finalidades da LGPD e consultar auditoria. |
| **Defesa** | `/defesa/cop` | Quadro operacional em tempo real no globo 3D, com trilhas, alertas, rotas e pedidos de observação por satélite. Também prontidão, sala de situação e exercícios de defesa civil. |
| **Saúde** | `/saude` | Operação hospitalar a partir do prontuário (HL7 v2 e FHIR): capacidade e previsão de leitos, superlotação do PS, alocação e regulação, altas, centro cirúrgico, escala de enfermagem e rede regional. |

![Seletor de produtos do Mirante](docs/media/produtos.png)

Veja o [guia dos seis produtos e a pesquisa de funcionalidades](docs/produtos.md) e o [exemplo integrado com dados fictícios do Pará](docs/operacoes.md).

**Experimente sem instalar.** Abra o [Atlas municipal de saúde](https://mirante-gilt.vercel.app/atlas/). Compare os municípios brasileiros com suas regiões em um mapa interativo. Baixe um recorte para repetir a análise no Mirante local, conferir entradas, saídas e mudanças nas contagens e atribuir a revisão a um responsável. O [guia de metodologia](docs/municipios.md) cobre as fontes, limitações e o fluxo de trabalho.

**Brasil em 3D.** Em Atlas → Globo 3D, explore as 22 edições da série de estimativas do IBGE de 2001 a 2026. Escolha uma UF, reproduza a linha do tempo e baixe a série. [Ver demonstração](https://mirante-gilt.vercel.app/assets/video/atlas-populacao.mp4) · [Fontes e limites](docs/produtos.md#população-no-globo-3d).

**Operação hospitalar.** Em **Saúde** (`/saude`), crie o hospital de demonstração com 118 leitos e dados sintéticos e veja a central de capacidade, o mapa de leitos, a alocação com regras explícitas, o centro cirúrgico com a revisão 6-4-2 e a escala pelo dimensionamento do Cofen. O prontuário continua sendo a fonte: o Mirante recebe HL7 ou FHIR e confere se cada decisão chegou ao prontuário. Veja o [guia](docs/hospitais.md) e a [pesquisa sobre a Palantir em hospitais](docs/pesquisa-hospitais.md).

**Quadro operacional.** Em **Defesa → Quadro operacional** (`/defesa/cop`), acompanhe aeronaves, embarcações, satélites, focos de calor e alertas DETER no globo 3D, ao vivo ou em qualquer instante passado. Desenhe áreas e rotas com aprovação por outra pessoa e planeje que satélite vai passar sobre uma área. O quadro não designa alvos nem comanda sensores. Veja o [guia do quadro operacional](docs/quadro-operacional.md).

**Posto de comando sem internet.** Em **Defesa → Posto de comando na borda** (`/defesa/posto`), monte uma enchente simulada em Canoas (RS). Corte a conexão do posto: a IA local propõe realocar famílias, a coordenação aprova, a central recebe outras famílias no mesmo abrigo e, ao reconectar, o conflito aparece para decisão humana. Depois, leve a fila num pacote assinado por pendrive. O cadastro de famílias, marcado como dado pessoal, não sai da central. Veja [Borda e sincronização](docs/borda.md) e [IA governada](docs/ia-governada.md).

**Onde as contratações param.** Em **Núcleo → Mineração de processos** (`/nucleo/processos`), carregue 300 contratações simuladas pela Lei 14.133. Veja quanto tempo cada etapa leva, ache os processos parados no parecer jurídico além do prazo e descubra as impugnações que não estavam no processo definido. Leve os casos ao **Explorador de objetos** (`/nucleo/explorador`) e compare as secretarias. Veja os guias de [mineração de processos](docs/processos.md) e do [Explorador de objetos](docs/explorador.md).

**Investigue um fornecedor.** Em **Atlas → Investigação** (`/atlas/investigacao`), abra o dossiê de um CNPJ com cadastro, sócios, contratos no PNCP, sanções do CEIS e CNEP e caminhos no grafo. Dados de pessoas físicas pedem finalidade e base legal e ficam no registro de acessos. Veja [LGPD e segurança da informação](docs/lgpd.md).

**Prontidão institucional.** [Veja cinco telas do Mirante](https://mirante-gilt.vercel.app/defesa/prontidao/) e consulte o [guia de coordenação](docs/prontidao.md). Defesa, Núcleo e IA usam o mesmo registro de medições, comentários, relatórios e pareceres por projeto. Há modos separados de acompanhamento de unidades e de exercícios com instrutor.

**Sala de situação.** [Comece o exercício por turnos](https://mirante-gilt.vercel.app/defesa/sala/?turnos=1) ou [explore as 48 horas](https://mirante-gilt.vercel.app/defesa/sala/). A sala funciona em um HTML portátil. Na instalação, os planos podem ser registrados e revisados por projeto. Consulte o [roteiro com cálculos](docs/sala.md) e o [estudo das interfaces de referência](docs/pesquisa-defesa.md).

**Treinamento em proteção e defesa civil.** Abra a [oficina humanitária do Mirante Defesa](https://mirante-gilt.vercel.app/defesa/) e baixe a versão offline. O [roteiro de sete dias](docs/defesa.md) explica como conferir o saldo e revisar o exercício com outra pessoa. Faça também o [exercício de capacidade de abrigos](https://mirante-gilt.vercel.app/acolhimento/) com dados fictícios. Baixe as premissas e [reproduza a simulação no Núcleo](docs/acolhimento.md).

**Coordene um plantão em Belém.** Em **Núcleo → Centro de operações** (`/nucleo/operacoes`), reúna os casos, alertas, aprovações e déficits de um projeto. O [guia de uso no setor público](docs/governo.md) explica como testar informes restritos, revisão de minutas, demonstração offline e restauração de cópias.

**Planeje a rede de saúde.** Abra **Núcleo → Soluções setoriais** em `/solucoes`, selecione o Pará e compare a distribuição dos hospitais. O [passo a passo](docs/solucoes.md) mostra como simular uma ampliação de leitos com dados fictícios. A referência local do CNES de abril de 2026 funciona sem internet. Consulte também a [biblioteca de modelos](biblioteca/) e o [SDK Python](sdk/python/).

**Experimente com pregões do Pará.** O [guia de monitoramento](docs/monitoramento.md) mostra como criar um alerta, acompanhar retificações no PNCP e conferir a página de um edital. A pesquisa no PDF funciona sem modelo de IA.

## Módulos

| Módulo | O que faz | Tecnologia principal |
| --- | --- | --- |
| **Atlas municipal** | 5.571 municípios e 510 regiões imediatas, taxas de saúde, mapas por UF e recortes portáteis | IBGE, Ipea/geobr, CNES, SVG |
| **Plano de ação** | Evidências de monitores, municípios e gêmeos, prazos, revisão e acompanhamento dos últimos 30 dias | React, FastAPI, SQLAlchemy |
| **Centro de operações** | Informes e comentários por projeto, leitores autorizados, revisão independente de minutas de IA e recibos de integridade | React, FastAPI, HMAC opcional |
| **Soluções setoriais** | Saúde, Ambiental, Governo, Energia, Logística, Agro e Indústria com comparação por território | FastAPI, React, SVG |
| **Gêmeos e cenários** | Capacidade, demanda, redistribuição com prévia e histórico, simulação diária por projeto | SQLAlchemy, Decimal |
| **Biblioteca aberta** | Extensões em JSON, modelos portáteis e cliente para Python | Pydantic, HTTPX |
| **Triagem de queimadas** | Casos por projeto e UF, mapa de evidências, decisões justificadas, histórico, exportação e resumo local | INPE, ANEEL, MapLibre |
| **Visão nacional** | KPIs econômicos (Selic, IPCA, dólar), ranking de risco, focos de calor, sismos, notícias e status das coletas | ECharts, MapLibre |
| **Monitores** | Revisões de recortes e séries por projeto, alertas agrupados e comparação entre dois instantes | SQLAlchemy, fila de coletas |
| **Aplicativos** | Construtor com modelos para casos, ativos e compras públicas | React, FastAPI |
| **Leitor de PDF** | Busca no navegador e análise opcional com citação verificável | PDF.js, Ollama |
| **Painéis** | Painéis pessoais ou compartilhados por projeto com gráficos, casos, exposição, coletas e aprovações | React, ECharts |
| **Mapa de eventos** | Mapa das 27 UFs com ativos, corredores e eventos. Exportação das camadas em GeoJSON | MapLibre GL JS, Natural Earth e OpenStreetMap |
| **Globo 3D** | Histórico da população por UF, cadastros e eventos recentes | CesiumJS + Natural Earth, IBGE e OSM opcional |
| **Grafo de relações** | Rede de relacionamentos, métricas (centralidade, pontes), caminho mínimo e console **Cypher** | Cytoscape.js, NetworkX, Apache AGE |
| **Assistente de pesquisa** | Perguntas sobre registros locais com citações clicáveis, histórico da série e acesso às coletas | Ollama + Qwen |
| **Agentes** | Agentes configuráveis que usam 11 ferramentas (busca, grafo, séries, risco, cenários, SQL) | LangGraph + tool calling do Ollama |
| **Catálogo de dados** | Catálogo, fila e histórico de coletas. Importação de CSV, Excel, APIs JSON, SQLite e PostgreSQL | FastAPI, httpx, openpyxl, SQLAlchemy |
| **Fluxos de trabalho** | Editor visual de pipelines sequenciais com condições e aprovação humana. Agendamento opcional pelo Node-RED | FastAPI, React, Node-RED |
| **Editor de ontologia** | Editor visual de tipos, campos, ações e vínculos direcionados entre entidades | React, SQLAlchemy |
| **Análise de séries** | Séries temporais, comparação de indicadores e console SQL analítico somente-leitura | DuckDB, ECharts |
| **Cenários** | Choques macroeconômicos (Monte Carlo), interrupção logística e estresse de queimadas | NetworkX, Python |
| **Universal Search** | Busca textual sem acento + busca semântica por embeddings | pgvector, nomic-embed-text |
| **Governança** | Papéis (leitor / analista / admin), política de permissões e trilha de auditoria | Keycloak, middleware de auditoria |
| **Privacidade e acesso** | Marcações (LAI e LGPD), habilitações, finalidade com prazo, registro de acessos, relatório do titular e retenção | FastAPI, SQLAlchemy |
| **Investigação** | Dossiê de empresas e pessoas, sócios com CPF mascarado, sanções, contratos e sinais de alerta em compras | PNCP, Receita Federal, CGU, TSE |
| **Resolução de entidades** | Candidatos a duplicata por identificador e nome, decisão humana reversível | SQLAlchemy |
| **Lake e transformações** | Datasets em Parquet, transformações SQL incrementais, linhagem por coluna e consulta somente leitura | DuckDB, Parquet, sqlglot |
| **Quadro operacional** | Trilhas ao vivo e históricas, alertas, áreas, rotas com quatro olhos, satélites e pedidos de observação | CesiumJS, SGP4, OpenSky, AISStream, CelesTrak, INPE STAC |
| **Edições** | Produtos e módulos por instalação, finalidades da LGPD por segmento | FastAPI, React |
| **IA governada** | A IA lê com as permissões de quem pediu, propõe ações que uma pessoa aprova, registra cada execução e é testada por avaliações | FastAPI, LangGraph, Ollama |
| **Borda e sincronização** | Instalações desconectadas com parte da ontologia, sincronização por campo com conflitos para decisão humana, modo só de metadados e pacotes assinados de dados e atualização | SQLAlchemy, relógio lógico híbrido, Ed25519 |
| **Explorador de objetos** | Filtros, gráficos que filtram, vínculos para outros tipos, comparação de dois conjuntos, explorações e listas salvas, respeitando marcações | FastAPI, React, SVG |
| **Mineração de processos** | Processo definido comparado com o minerado, tempos por estado, prazos, caminhos e casos, com eventos vindos das ações da ontologia ou de CSV | SQLAlchemy, React, SVG |

## Arquitetura

```
             Fontes públicas (APIs · CSV · JSON · GeoJSON)
   IBGE · BCB · INPE · ANEEL · USGS · NASA · World Bank · OSM · Open-Meteo · GDELT
                                   │  conectores (httpx, retries, limites de taxa)
┌──────────────────────────────── SEU COMPUTADOR ─────────────────────────────────┐
│                                                                                 │
│  Navegador ── localhost:3000 ──► React + TypeScript (MapLibre, Cesium,          │
│                                  Cytoscape, ECharts)                            │
│                                         │ /api                                  │
│                                         ▼                                       │
│  Node-RED :1880 ──── token ────► FastAPI ── Motor de ontologia, risco,          │
│  (agendamentos, alertas)            │       cenários, busca, agentes (LangGraph)│
│                                     │                                           │
│          ┌──────────────────────────┼─────────────────────┐                     │
│          ▼                          ▼                     ▼                     │
│   PostgreSQL 16              DuckDB (em memória)     Ollama :11434              │
│   + pgvector + Apache AGE    analytics SQL           Qwen 2.5 + embeddings      │
│                                                                                 │
│   Keycloak :8080 (opcional) — login, papéis e tokens JWT                        │
└─────────────────────────────────────────────────────────────────────────────────┘
```

Detalhes em [docs/arquitetura.md](docs/arquitetura.md).

## Início rápido (Podman ou Docker)

Pré-requisitos: [Podman](https://podman.io) com `podman compose` (ou Docker com `docker compose`) e Git.

```bash
git clone https://github.com/untoldstoriesai60-cmd/mirante.git
```

```bash
cd mirante && cp .env.example .env
```

Se o ambiente de build usar uma autoridade certificadora própria, forneça o arquivo PEM de confiança como segredo temporário do BuildKit. No Codex Cloud com proxy, use `docker build --secret id=proxy_ca,src="$CODEX_PROXY_CERT" -t mirante:local .`.

**1. Plataforma básica** (interface, API, banco com pgvector + AGE, Node-RED):

```bash
podman compose up -d --build
```

Abra **http://localhost:3000**. Na primeira execução, vá em **Núcleo → Catálogo de dados → Rodar pipeline padrão** para baixar os dados públicos (leva alguns minutos). O Node-RED fica em http://localhost:1880.

**2. Com IA local** (baixa o Qwen 2.5 7B ≈ 4,7 GB e o nomic-embed-text ≈ 270 MB):

```bash
podman compose --profile ai up -d --build
```

Depois, em **Universal Search → Indexar embeddings** para habilitar a busca semântica. Em máquinas com 8 GB de RAM, use `OLLAMA_MODEL=qwen2.5:3b` no `.env`.

**3. Com login multiusuário** (Keycloak):

```bash
MIRANTE_AUTH_ENABLED=true podman compose --profile auth up -d --build
```

Usuários de demonstração do realm `mirante` (senha inicial `mirante`, troca obrigatória no primeiro acesso): `admin.mirante` (admin), `analista` (analyst), `leitor` (viewer). Console do Keycloak: http://localhost:8080 (admin/admin — troque em `.env`).

> Sem `MIRANTE_AUTH_ENABLED=true` a plataforma roda em **modo local de usuário único** (você é admin). Todas as portas são publicadas apenas em `127.0.0.1`.

## Do indicador à decisão

Experimente o [guia de operações](docs/operacoes.md) com o [CSV fictício de produção no Pará](docs/exemplo-serie.csv). Em **Catálogo de dados → Importar série**, publique os três valores. Confira a fonte no **Assistente**, crie um gráfico em **Painéis** e teste a regra de 20 MW no **Fluxos de trabalho**. O caso só muda quando alguém aprova e justifica a atribuição.

Esse exemplo funciona sem internet, Ollama ou Node-RED. Use uma instância de teste, pois os indicadores importados ficam visíveis em todos os projetos. O guia também explica como cadastrar APIs HTTPS e bancos em modo de leitura.

## Triagem de queimadas

Em **Visão nacional → Abrir demonstração**, o administrador cria uma simulação isolada de três focos fictícios perto de Belo Monte, no Pará, em 10/09/2024. A simulação funciona sem serviços externos. Os pontos e as distâncias continuam visíveis quando o mapa base está indisponível.

1. Abra o caso e expanda um foco para consultar data, coordenadas e potência radiativa. Confira os componentes da pontuação de exposição e a ficha da usina.
2. Use **Assumir caso**, escreva uma nota e clique em **Comentar**. Em **Resumir no Assistente**, gere o resumo dos registros. Com o Ollama disponível, o modelo também pode produzir uma análise para revisão.
3. Registre a justificativa e use **Descartar** ou **Encerrar**. Encontre a decisão em **Finalizados** e baixe o JSON com o histórico e as evidências.

Para reproduzir a análise com dados públicos, crie um projeto em **Governança → Projetos de triagem**, informe a UF da usina e, para um recorte histórico, escolha uma data final passada. Em **Abrir triagem → Coletar ANEEL e INPE**, acompanhe no Catálogo de dados os dois números de execução. O cálculo cruza o cadastro atual de usinas com focos da janela de sete dias, em um raio de 50 km. A cobertura indica quantos dias têm dados. O INPE pode fornecer dias históricos pelo arquivo mensal. A pontuação mede exposição e requer avaliação humana.

Para analisar contratos e empenhos, abra **Núcleo → Contratações públicas**. Colete uma data encerrada, escolha uma UF e confira os municípios por código IBGE. Use **Abrir no Atlas** para salvar o recorte. O valor global publicado é diferente do valor pago. Consulte o [passo a passo](docs/produtos.md#investigar-um-território).

O projeto Brasil acompanha a janela atual. A criação das tabelas e a importação dos casos a partir da base existente são automáticas no primeiro início. Veja [permissões por projeto](docs/seguranca.md) e [coletas e versões](docs/conectores.md).

## Conferir a origem de um dado

Abra **Catálogo de dados → Execuções** e filtre por conector ou situação. Clique no número da coleta para consultar parâmetros, resultados e versões dos registros. A origem exibida em uma ficha ou em um caso também leva à execução correspondente. No histórico de falhas, analistas e administradores podem repetir a coleta com os mesmos parâmetros.

O mapa 2D e o globo 3D incluem as divisas aproximadas das 27 UFs, mesmo quando o OpenStreetMap está indisponível. Ruas e detalhes urbanos dependem de conexão. Em **Mapa de eventos → Camadas**, selecione as camadas, aplique o período de focos e use **GeoJSON** para exportar as feições carregadas, inclusive as que estão fora da tela. A API entrega até 20 mil registros por camada de eventos nessa tela. O arquivo exclui a cartografia de fundo.

## Desenvolvimento sem contêineres

Use Python 3.12 com as versões de `backend/constraints.txt` e Node 22.13+ com `npm ci`. PostgreSQL 16 é opcional para o desenvolvimento com SQLite.

```bash
make install
```

```bash
make dev-backend
```

```bash
make dev-frontend
```

O frontend (Vite) roda em http://localhost:3000 e faz proxy de `/api` para o backend em `:8000`. Para usar SQLite sem instalar o Postgres:

```bash
MIRANTE_DATABASE_URL=sqlite:///./mirante.db make dev-backend
```

Com SQLite, pgvector e AGE ficam desativados automaticamente (a busca semântica cai para similaridade em Python e o console Cypher fica indisponível). Veja todos os alvos com `make help`.

### Testes

```bash
make test
```

Roda `ruff` + `pytest` (backend, com mocks HTTP das fontes e de um Ollama simulado) e o `tsc` + build do frontend.

Para testar a interface, instale o Playwright no ambiente virtual de desenvolvimento. Quem já tem o executável `chromium` no PATH pode pular a instalação do navegador.

```bash
backend/.venv/bin/python -m pip install "playwright>=1.50,<2"
backend/.venv/bin/python -m playwright install chromium
make test-ui
```

O teste usa SQLite temporário, dados simulados do INPE e do PNCP e o frontend compilado. Exercita a triagem, o histórico de coletas, o mapa sem acesso ao OpenStreetMap, a exportação GeoJSON, o grafo, os cenários e o SQL. Também importa um CSV, abre uma citação, salva e recarrega um painel, propõe e aprova a atribuição de um caso. Na mineração de processos, carrega as contratações da Lei 14.133, incorpora e exclui estados minerados, abre a linha do tempo de um caso e leva os casos ao Explorador de objetos, onde filtra, compara e salva uma exploração. Confere a largura das telas em um celular e testa a memória de preços, as referências e a comparação das execuções de IA.

## Qual computador você precisa?

| Hardware | Possibilidades |
| --- | --- |
| 8 GB de RAM | Plataforma completa sem IA, ou com modelos pequenos (`qwen2.5:1.5b` / `3b`) |
| 16 GB de RAM | Protótipo completo com `qwen2.5:7b` na CPU |
| 32 GB de RAM | Confortável para todos os módulos e bases maiores |
| 64 GB de RAM | Bases grandes e modelos mais pesados (`qwen2.5:14b`/`32b`) |
| GPU dedicada | Acelera muito a IA (descomente o bloco `devices` do serviço `ollama` no `compose.yaml`) |

GPU não é obrigatória: na CPU o Assistente responde, só que mais devagar. Mais em [docs/hardware.md](docs/hardware.md).

## Fontes de dados

| Fonte | O que o Mirante coleta | Licença / termos |
| --- | --- | --- |
| IBGE (Localidades, SIDRA, AMS) | 5.571 municípios, população, IPCA, soja, índice industrial e séries históricas de saúde | Dados abertos |
| Ministério da Saúde e Ipea/geobr | [CNES de abril de 2026 e 2015](docs/solucoes.md#fontes-e-reprodução), totais por município e pontos aproximados de hospitais no recorte mais recente | [Fontes e metodologia](https://github.com/ipea/geobr) |
| Tesouro Nacional (Siconfi) | Contagem de municípios cadastrados por UF e Brasil | Dados abertos |
| BrasilAPI | Feriados nacionais por ano | [Termos da BrasilAPI](https://brasilapi.com.br/docs) |
| Banco Central (SGS) | Selic, IPCA, IPCA 12m, dólar PTAX, IBC-Br | Dados abertos |
| [Compras.gov.br](docs/conectores.md#comprasgovbr) | UASGs ativas por UF e [pesquisa de preços por CATMAT](docs/precos.md) | Dados abertos |
| PNCP | Pregões eletrônicos por UF, publicações de despesa por UF e município, contratos e empenhos | Dados abertos |
| Receita Federal (BrasilAPI e arquivos abertos do CNPJ) | Cadastro de empresas e quadro societário, com CPF mascarado como publicado | Dados abertos |
| CGU (CEIS e CNEP) | Empresas e pessoas sancionadas | Dados abertos, exige chave gratuita |
| TSE | Candidaturas e receitas de campanha | Dados abertos |
| INPE (DETER e catálogo STAC) | Alertas de desmatamento e cenas de Sentinel, CBERS, Amazonia-1 e Landsat | Dados abertos |
| OpenSky Network | Aeronaves com transponder, ao vivo | Uso não comercial e pesquisa |
| AISStream | Embarcações com AIS, ao vivo | Chave gratuita |
| CelesTrak | Elementos orbitais de satélites | Dados públicos |
| INPE (Programa Queimadas) | Focos de calor diários com FRP | Dados abertos |
| ANEEL (SIGA) | Usinas em operação ≥ 300 MW | Dados abertos |
| USGS | Terremotos recentes (GeoJSON) | Domínio público |
| NASA EONET | Eventos naturais em curso | Domínio público |
| Banco Mundial (WDI) | PIB, crescimento, inflação, desemprego, exportações, renováveis | CC BY 4.0 |
| OpenStreetMap (Overpass) | Aeroportos com código IATA + mapa base | ODbL |
| Open-Meteo | Clima atual e previsão nas 27 capitais | CC BY 4.0 (uso não comercial) |
| GDELT | Notícias sobre o Brasil | Uso livre com atribuição |

Catalogadas para as próximas versões: Portal da Transparência (além de CEIS e CNEP), dados.gov.br e Copernicus (exigem cadastro/chave gratuita), DataSUS e ANP. Cada conector tem um link para a documentação oficial e a licença no **Catálogo de dados**. Detalhes, limites de taxa e como escrever um conector novo: [docs/conectores.md](docs/conectores.md).

Princípios: respeitar os termos e limites de requisição de cada fonte e identificar o cliente com um User-Agent honesto. Dados pessoais só entram de fontes oficiais que os publicam por lei: sócios com CPF mascarado, sancionados, candidatos e doadores. Eles recebem marcação, exigem finalidade e base legal registradas e ficam no registro de acessos. Endereço, telefone e e-mail de pessoas não são guardados. Veja [LGPD e segurança da informação](docs/lgpd.md).

## Status honesto

O que está verificado:

- A suíte de 245 testes passou em SQLite em 14/12/2026. A última execução em PostgreSQL 16 com pgvector foi feita com 104 testes, antes das novidades de investigação, lake, quadro operacional e edições. Os conectores usam respostas HTTP simuladas nos testes.
- Em 13/12/2026, o catálogo STAC do INPE devolveu 17 cenas para uma área no Pará em 10 dias: Sentinel-1 e 2, CBERS-4A e Amazonia-1. As cenas ópticas com 80% a 96% de nuvens ficaram marcadas como não úteis.
- O Chromium validou o quadro operacional (camadas, alertas, áreas, rotas, histórico, celular), o planejador de observação, o dossiê de investigação com o registro de finalidade, a resolução de entidades, o lake, as fontes, os tipos de ação, a página de privacidade e a edição `empresas`.
- O Chromium validou o cenário do posto de comando de ponta a ponta: o corte da conexão, a proposta da IA (pela regra sem modelo), a aprovação, o conflito somado nos dois lados (198 famílias), o pacote por pendrive e as telas de IA governada e de borda no celular.
- O Chromium validou as oito telas da Saúde na edição `hospitais`: o checkpoint de dados de saúde, o painel do paciente, as sugestões de leito, o centro cirúrgico, a escala, o envio de uma mensagem HL7 com ACK `AA`, a rede e o celular sem rolagem horizontal. Os dados são sintéticos; nenhum prontuário real foi conectado.
- Os mapas das 27 UFs foram verificados no Chromium. O recorte de 26 municípios do Pará sem hospitais gerais ou especializados na base foi exportado do site e reproduzido na aplicação local. Os dados do site e os dados distribuídos na instalação são comparados nos testes.
- Na consulta de 12/12/2026, o Compras.gov.br retornou 853 UASGs ativas no Pará em duas páginas. O Mirante gravou uma observação estadual.
- O CNES de abril de 2026 cobre 5.571 municípios com 6.574 hospitais gerais e especializados no filtro descrito no guia. O cadastro não indica vagas. O planejamento usa medições informadas pelo usuário ou pela API.
- O Chromium validou a criação de tipos, relações e extensões, o mapa do Pará, o histórico de uma ação e a simulação guardada em um aplicativo de teste.
- Em uma coleta real de 10/09/2026, o PNCP devolveu 8.375 publicações em 17 páginas. A classificação resultou em 8.296 despesas e 79 receitas. Para 15/06/2026, o arquivo mensal do INPE forneceu 3.473 focos. Dados públicos podem receber retificações.
- Em dezembro de 2026, a fila consultou as APIs reais do IBGE/SIDRA, Siconfi e BrasilAPI. Foram registradas 12 observações de IPCA, 5.570 códigos municipais distintos no Siconfi e 14 feriados nacionais para 2026.
- O teste no Chromium (`make test-ui`) passou em 14/12/2026. Ele passa pelo seletor, pelas seis áreas, pelo hospital de demonstração da Saúde, pelo posto de comando na borda, pela mineração de processos e pelo Explorador de objetos, pela linhagem, pelo teste de busca do Assistente, pelos cadastros, monitores, aplicativos e leitor de PDF e pela navegação móvel.
- A importação consultou uma tabela de teste real do PostgreSQL em modo de leitura. A suíte cobre CSV, Excel, SQLite, API JSON simulada, controle de acesso, versões e retomada de pipelines.
- Em validações anteriores do projeto, foram consultadas as APIs reais de IBGE (municípios e população), Banco Central, INPE, ANEEL, USGS, NASA EONET e Banco Mundial.
- A imagem da aplicação foi compilada com Docker e executada com SQLite. A triagem foi exercitada no Chromium, da abertura ao encerramento e à exportação. Os fluxos de simulações, SQL, grafo/Cypher, ações da ontologia e Assistente também têm verificações anteriores no navegador.
- Fluxos do Node-RED 4 carregados e disparando coletas pela API com o token de automação.

O que ainda **não** foi verificado ou não existe:

- O Explorador de objetos e a Mineração de processos não foram testados em PostgreSQL. A mineração não tem editor visual da definição, e o cenário da Lei 14.133 usa dados simulados.
- A validação da imagem da aplicação deixou pendentes a composição completa com Keycloak e o build com Podman.
- Em revisões anteriores, o ambiente bloqueou requisições externas ao INPE, à ANEEL e ao OpenStreetMap. A cobertura dos testes locais inclui arquivos parciais, erros de ingestão e mapa sem acesso a imagens externas.
- **GDELT, Open-Meteo e Overpass** limitam requisições por IP; os conectores têm retentativas, mas podem falhar temporariamente.
- **IA**: o fluxo (streaming, tool calling, embeddings) foi testado contra um servidor que imita a API do Ollama; a qualidade das respostas depende do modelo que você baixar.
- **dados.gov.br, Copernicus, DataSUS e ANP** estão apenas catalogados. Os conectores de CEIS e CNEP, TSE, Receita Federal, OpenSky, AISStream e CelesTrak foram testados com respostas simuladas. A busca de satélites por nome no CelesTrak não respondeu deste ambiente.
- O quadro operacional não designa alvos nem comanda sensores, e não há IA embarcada em drones ou sensores.
- **Borda e sincronização**: testadas entre dois bancos SQLite no mesmo processo e pelas rotas HTTP com o token da borda, não entre duas máquinas ligadas por rede real nem em PostgreSQL. A instalação de uma atualização com comando real e reversão em contêiner não foi testada. No cenário do posto, o caminho com modelo de linguagem não foi testado; os testes usam a regra sem modelo.
- **Saúde**: a integração HL7 v2 e FHIR foi testada só com mensagens sintéticas, por HTTP. Nenhum prontuário real (Tasy, MV, Soul MV, Epic e outros) foi conectado, e não há receptor MLLP por TCP: use o motor de integração do hospital para repassar as mensagens por HTTP. Os testes do produto rodaram em SQLite, não em PostgreSQL. O produto não tem alertas clínicos nem faturamento.
- Os modelos de simulação em **Cenários** são **didáticos** (elasticidades explícitas), não previsões oficiais — veja [docs/cenarios.md](docs/cenarios.md).

## Estrutura do repositório

```
backend/            FastAPI (app/), conectores, serviços, seeds da ontologia e testes
frontend/           React + TypeScript (Vite)
infra/postgres/     Imagem do PostgreSQL 16 com pgvector + Apache AGE
infra/node-red/     Fluxos de automação prontos
infra/keycloak/     Realm com papéis e usuários de demonstração
site/               Landing page (publicada na Vercel a cada push)
sdk/python/         Cliente de projetos, ações e simulações
biblioteca/         Modelos de extensões, tipos, relações e pipelines
tools/              Preparação do Atlas municipal, da distribuição pública e do CNES
docs/               Arquitetura, conectores, cenários, hardware e segurança
compose.yaml        Stack completa (perfis: ai, auth)
compose.offline.yaml Demonstração local com SQLite e imagem pré-carregada
```

## Contribuindo

Contribuições são muito bem-vindas — especialmente novos conectores de dados públicos. Leia o [CONTRIBUTING.md](CONTRIBUTING.md).

## Licença

Código sob [Apache License 2.0](LICENSE). Os **dados** coletados continuam sob as licenças de suas fontes originais. Mapas © colaboradores do OpenStreetMap.

A malha `frontend/public/br-ufs.geojson` usa os [limites estaduais do Natural Earth, escala 1:50 milhões](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_50m_admin_1_states_provinces.geojson), de [domínio público](https://www.naturalearthdata.com/about/terms-of-use/). Foram mantidas as feições com `adm0_a3 = BRA`, o nome e a sigla de cada UF. As coordenadas foram arredondadas para cinco casas decimais. É uma referência visual para a escala nacional. Para delimitações oficiais, consulte o IBGE.
