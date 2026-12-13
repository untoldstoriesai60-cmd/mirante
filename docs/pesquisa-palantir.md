# Pesquisa: como a Palantir organiza dados, mapa, tempo real e governança

Pesquisa de 13/12/2026 feita só em páginas oficiais em `palantir.com`. Cada seção separa o que a documentação afirma e o que é inferência nossa. A comparação orienta o desenho do Mirante. Nomes de telas, código e decisões de implementação do Mirante são próprios.

## Fontes e o que não está disponível

As páginas de produto em `palantir.com` são montadas por JavaScript. Elas foram abertas num navegador sem interface (Chromium) e lidas como texto em 13/12/2026.

- A [documentação do Gotham](https://www.palantir.com/docs/gotham/) publica apenas a seção de segurança e a [referência da API](https://www.palantir.com/docs/gotham/api/v1/general/overview/introduction/). Não há tour das telas do Gaia, Graph, Dossier ou Inbox.
- As páginas de produto descrevem capacidades e resultados. Não mostram fluxos de tela. As telas abaixo vêm da API pública e da documentação do Foundry, que tem o mapa documentado em detalhe.
- As páginas de Defesa não levam a páginas próprias de TITAN e Maven. Esses nomes aparecem em notícias e num resumo na página da Força Aérea e Espacial.
- O blog oficial recusou o acesso automatizado (HTTP 403).

## Objetos, vínculos e resolução de entidades

**Documentação.**
- Um tipo de objeto é "a definição de esquema de uma entidade ou evento do mundo real". Um objeto é uma instância e um conjunto de objetos é uma coleção filtrada. Tipos podem ter datasets de origem ou nascer apenas de ações ([Object types](https://www.palantir.com/docs/foundry/object-link-types/object-types-overview/)).
- Tipos-base incluem geoponto, geoforma, série temporal, série geotemporal, anexo, mídia e texto cifrado ([Base types](https://www.palantir.com/docs/foundry/object-link-types/base-types/)).
- Vínculos têm dois lados com nomes próprios. Um-para-muitos usa chave estrangeira. Muitos-para-muitos usa um dataset de ligação ([Link types](https://www.palantir.com/docs/foundry/object-link-types/link-types-overview/)).
- No Gotham, "resolução de objetos é o ato de combinar dois ou mais objetos". O histórico de cada objeto é preservado e a resolução pode ser desfeita. Os metadados registram a chave canônica, o objeto vencedor e os demais membros ([Resolution basics](https://www.palantir.com/docs/gotham/api/v1/revdb-resources/resolution/resolution-basics/)).
- A busca de objetos do Gotham aceita `eq`, `and`, `or`, `keyword`, comparações numéricas e `geoPointWithin` com polígono ([Object basics](https://www.palantir.com/docs/gotham/api/v1/revdb-resources/objects/object-basics/)).

**No Mirante.** Identificadores canônicos (CNPJ, CPF mascarado, código IBGE, CATMAT, UASG, ICAO24, MMSI, NORAD) ficam numa tabela própria. Uma fila de candidatos propõe vínculos com pontuação e motivos. Aceitar cria um vínculo `mesmo_que` sem apagar registros. Desfazer restaura os dois objetos.

## Ações

**Documentação** ([Action types](https://www.palantir.com/docs/foundry/action-types/overview/), [Rules](https://www.palantir.com/docs/foundry/action-types/rules/), [Submission criteria](https://www.palantir.com/docs/foundry/action-types/submission-criteria/), [Webhooks](https://www.palantir.com/docs/foundry/action-types/webhooks/), [Action log](https://www.palantir.com/docs/foundry/action-types/action-log/)).
- Uma ação é uma única transação que altera objetos, propriedades ou vínculos.
- Regras: criar, modificar, criar ou modificar, excluir objeto, criar e excluir vínculo, ou uma função que substitui todas as outras.
- Critérios de envio usam o usuário atual, os parâmetros ou o contexto de execução. Todos precisam passar.
- O webhook de escrita roda antes das regras. Se falhar, nada é gravado. Webhooks de efeito colateral rodam depois e não bloqueiam.
- O registro de ações guarda usuário, horário, versão do tipo de ação e chaves dos objetos alterados.

**No Mirante.** Tipos de ação declaram parâmetros, critérios, regras e um webhook de escrita opcional escolhido de uma lista configurada no servidor. Cada envio vira um registro com os objetos alterados.

## Exploração e Search Around

**Documentação** ([Object Explorer](https://www.palantir.com/docs/foundry/object-explorer/overview/), [Object Views](https://www.palantir.com/docs/foundry/object-views/overview/), [Vertex](https://www.palantir.com/docs/foundry/vertex/explore-object-relationships/)).
- O Object Explorer vai da busca por palavra-chave a filtros por propriedade, com resultados em gráficos, mapa ou tabela.
- Object Views têm versão completa e versão em painel, para uso dentro de outras aplicações.
- Search Around a partir de nós selecionados: todos os objetos ligados, caminho mais curto entre dois objetos e vínculos entre objetos já presentes no grafo. Cada tipo relacionado aparece com sua contagem. Mudar a seleção não busca dados novos. Só o Search Around busca.

**No Mirante.** A API de Search Around devolve contagens por tipo de vínculo e de objeto, filtra por data de validade do vínculo e calcula caminho mais curto. O dossiê da entidade reúne identificadores, vínculos, eventos, contratos, sanções e origem dos dados.

## Mapa, tempo e trilhas

**Documentação** ([Map overview](https://www.palantir.com/docs/foundry/map/map-overview/), [Time](https://www.palantir.com/docs/foundry/map/time-overview/), [Timeline](https://www.palantir.com/docs/foundry/map/timeline/), [Selection](https://www.palantir.com/docs/foundry/map/selection/), [Shapes](https://www.palantir.com/docs/foundry/map/shapes/), [Annotations](https://www.palantir.com/docs/foundry/map/annotations/), [Tracks](https://www.palantir.com/docs/foundry/map/visualize-tracks/), [Clusters](https://www.palantir.com/docs/foundry/map/visualize-clusters/)).

| Área | O que a documentação descreve |
| --- | --- |
| Painéis à esquerda | Camadas, Busca (objetos, locais, coordenadas), Histograma, Informações |
| Painéis à direita | Seleção (abas Propriedades, Séries, Eventos e Visão do objeto) e Seleção de tempo |
| Barra superior | Selecionar, Search Around, Desenhar (polígono, círculo, retângulo, linha, ponto), Capturar, Medir, Anotar, Excluir |
| Tempo | Instante selecionado, intervalo e janela filtrada. "Ver mais recente" acompanha o relógio. Reprodução em 1x, 2x, 5x, 10x e 100x, em loop na janela |
| Seleção | Clique, Ctrl/Cmd para somar, Shift-arrastar para retângulo, inverter, selecionar por interseção com forma |
| Formas | Atalho `D`, criar forma a partir da seleção, editar pontos, buffer, transladar, buscar dentro |
| Trilhas | Interpolação linear ou último valor conhecido. Lacuna máxima quebra a linha. Opacidade por idade |
| Agrupamento | Clusters recalculados ao mover o mapa, com cor e raio por contagem ou soma |

**Gotham.** O Gaia permite desenhar formas, inserir pontos e símbolos táticos MIL-STD-2525C e salvá-los como objetos por uma ação. Os objetos herdam as marcações do mapa ([Gaia](https://www.palantir.com/docs/foundry/object-link-types/create-ontology-objects-from-gaia/)). A API cria camadas de anotação (linha, polígono, retângulo, ponto) e camadas de objetos ([Add annotations](https://www.palantir.com/docs/gotham/api/v1/map-resources/maps/add-annotations-to-map/), [Add objects](https://www.palantir.com/docs/gotham/api/v1/map-resources/maps/add-objects-to-map/)).

**Geotime.** Uma observação é "um dado sobre algo num tempo e lugar". Toda observação pertence a uma trilha. Propriedades estáticas (matrícula) e vivas (altitude, rumo) são separadas. A API devolve a última observação por trilha e, separadamente, o histórico numa janela que por padrão cobre sete dias. A observação tem `trackId`, `position`, `timestamp`, `name`, `staticProperties` e `liveProperties` ([Observations](https://www.palantir.com/docs/gotham/api/v1/geotime-resources/observations/observation-basics/), [Latest](https://www.palantir.com/docs/gotham/api/v1/geotime-resources/observations/search-latest-observations/), [History](https://www.palantir.com/docs/gotham/api/v1/geotime-resources/observations/search-observation-histories/)).

**Inbox.** Mensagens têm título, remetente, corpo em Markdown, grupos destinatários e marcação de porção como `SENSITIVE` ([Inbox](https://www.palantir.com/docs/gotham/api/v1/inbox-resources/messages/inbox-send-messages/)).

**No Mirante.** O Quadro operacional usa o globo CesiumJS com a mesma divisão: camadas, busca e histograma à esquerda, seleção e alertas à direita, ferramentas no topo e linha do tempo com "Ao vivo" e velocidades de 1x a 100x. Trilhas guardam propriedades estáticas e vivas, quebram em lacunas e mostram a idade do ponto. Alertas chegam numa caixa de entrada com marcação.

## Tempo real e ingestão

**Documentação** ([Streams](https://www.palantir.com/docs/foundry/data-integration/streams/), [Push-based ingestion](https://www.palantir.com/docs/foundry/data-connection/push-based-ingestion/), [Foundry Rules](https://www.palantir.com/docs/foundry/foundry-rules/overview/)).
- Registros entram num buffer de baixa latência e são arquivados como dataset a cada poucos minutos.
- A API de envio recebe uma lista JSON no formato `[{"value": {...}}]`, autenticada por credencial de cliente.
- Regras de baixo código selecionam linhas de datasets, objetos e séries para gerar alertas.

**No Mirante.** Trilhas chegam por conectores agendados (OpenSky, AISStream, CelesTrak), por envio de uma lista JSON de observações em `POST /api/cop/observacoes` e por um simulador de exercícios. As fontes do lake recebem envios no formato `[{"value": {...}}]`. A interface recebe atualizações por Server-Sent Events. Regras de geocerca, lacuna de sinal, permanência, encontro e código de emergência geram alertas.

## Integração de dados

**Documentação** ([Data Connection](https://www.palantir.com/docs/foundry/data-connection/overview/), [Core concepts](https://www.palantir.com/docs/foundry/data-connection/core-concepts/), [Datasets](https://www.palantir.com/docs/foundry/data-integration/datasets/), [Incremental](https://www.palantir.com/docs/foundry/transforms-python/incremental-usage/), [Lineage](https://www.palantir.com/docs/foundry/data-lineage/overview/), [Health checks](https://www.palantir.com/docs/foundry/data-health/overview/), [Schedules](https://www.palantir.com/docs/foundry/data-integration/schedules/)).
- Uma fonte tem endereço, credenciais, tipo de conector e local de execução. Credenciais ficam cifradas.
- Um dataset é um conjunto de arquivos versionado por transações SNAPSHOT, APPEND, UPDATE e DELETE. A visão num instante parte do último SNAPSHOT e aplica as transações seguintes.
- Transforms incrementais leem só as linhas acrescentadas desde a última execução. Sem garantia de acréscimo, recalculam tudo ou falham se exigido.
- A linhagem mostra ancestrais, descendentes, esquema e código. O grafo pode ser colorido por atualização.
- Verificações de saúde cobrem situação, tempo, tamanho, conteúdo e esquema.

**No Mirante.** Datasets em Parquet com transações e leitura por DuckDB, transforms SQL incrementais, linhagem por coluna, verificações bloqueantes e fontes do cliente (SQL, REST, pasta e envio por webhook).

## Defesa: o que as páginas de produto dizem

Páginas lidas: [Gotham](https://www.palantir.com/platforms/gotham/), [Defense](https://www.palantir.com/offerings/defense/), [Defense Solutions](https://www.palantir.com/offerings/defense/solutions/), [MetaConstellation](https://www.palantir.com/offerings/metaconstellation/), [Edge AI](https://www.palantir.com/offerings/edge-ai/), [Intelligence](https://www.palantir.com/offerings/intelligence/), [Readiness](https://www.palantir.com/offerings/readiness/), [Secure Collaboration](https://www.palantir.com/offerings/defense/secure-collaboration/), [US Army](https://www.palantir.com/offerings/defense/army/), [US Navy](https://www.palantir.com/offerings/defense/navy/), [US Air & Space](https://www.palantir.com/offerings/defense/air-space/) e [AIP for Defense](https://www.palantir.com/platforms/aip/defense/).

| Tema | O que a página afirma | No Mirante |
| --- | --- | --- |
| Gotham: designação de alvos | "Kill chain" com identificação de alvo e pareamento alvo–efetor. | Fora de escopo. Não há fluxo de alvos, de efetores nem de emprego de armamento. |
| Gotham: sensores e efetores | Comando autônomo ou manual de sensores, de drones a satélites, por regras de IA ou com humano no circuito. | Só a parte de observação: o pedido de observação calcula quais satélites públicos passam sobre uma área e quando. Nada é comandado. |
| Gotham: "Ops Center anywhere" | Centro de operações em qualquer posto, inclusive com realidade mista. | O quadro operacional roda no navegador e numa instalação local. Não há realidade mista. |
| MetaConstellation | A pessoa faz uma pergunta sobre um lugar. O sistema escolhe sensores orbitais, terrestres e aéreos, agenda a cobertura e devolve detecções em vez de imagem bruta. | Pedido de observação: pergunta (desmatamento, fogo, alagamento, embarcações sem AIS, mudança), passagens úteis por tipo de sensor, evidências já no banco e conferência das cenas publicadas no STAC do INPE. Não há detecção automática na imagem. |
| Edge AI | Modelos pequenos ("Micro Models") rodando em drones, navios e satélites, com fluxos só de metadados quando a banda é pouca. | Borda e sincronização: uma instalação opera sem rede com a parte da ontologia que sua habilitação e sua área permitem. Ela sincroniza com a central (com modo só de metadados), registra conflitos para decisão humana e troca pacotes assinados por pendrive. A IA local roda pelo Ollama. Não há modelos embarcados em drones ou sensores. Veja [Borda e sincronização](borda.md). |
| Navy: quadro único | Quadro operacional comum com alertas, automação, simulação de cursos de ação e visão de sustentação (peças, estoques, disponibilidade). | Quadro operacional com camadas, alertas e rotas com revisão por outra pessoa. A sustentação aparece nos gêmeos e cenários do Núcleo. |
| Air & Space: Maven e Mission Manager | Maven Smart System para comando e controle conjunto (CJADC2). Mission Manager hospeda aplicações de terceiros em ambientes IL5 e IL6. | Fora de escopo. O equivalente civil é o catálogo de aplicativos e conectores do Núcleo. |
| Intelligence | Controles por papel, classificação e finalidade, limites temporais e registro de toda atividade para órgãos de supervisão. | Marcações LAI e LGPD, habilitações, finalidade e base legal com prazo de até 12 horas e registro de acessos. Veja [LGPD e segurança](lgpd.md). |
| Readiness | Módulos de ativos, pessoal e finanças com controles finos de acesso. | Prontidão institucional, Sala de situação e Plano de ação. Não há módulo de pessoal. |
| Secure Collaboration | Compartilhamento entre aliados e entre níveis de classificação, com planos em tempo real. | Projetos, marcações e revisão independente. Não há federação entre instalações. |
| Credenciamento | Implantações em NIPR, SIPR e JWICS, com credenciamento IL2, IL5, IL6 e TS/SCI. | Sem credenciamento. Para uso no governo brasileiro, a instalação segue as normas do órgão e do GSI/PR. O Mirante não afirma conformidade. |

## IA governada e operação desconectada

**O que a Palantir publica.** No AIP, agentes usam ferramentas sobre a ontologia com as permissões de quem os chama. Ações passam por tipos de ação com revisão humana, e há avaliações para testar agentes ([AIP Logic](https://www.palantir.com/docs/foundry/logic/overview), [ferramentas do Agent Studio](https://www.palantir.com/docs/foundry/agent-studio/tools), [ética e governança](https://www.palantir.com/docs/foundry/aip/ethics-governance), [modelos hospedados localmente](https://www.palantir.com/docs/foundry/aip/self-host-models)). O Apollo entrega e atualiza software em ambientes desconectados ([Apollo](https://www.palantir.com/docs/apollo/core/introduction)). O PFCS Forward mantém um subconjunto da ontologia num posto avançado ([blog](https://blog.palantir.com/introducing-pfcs-forward-d8755d34c429)).

**No Mirante.**
- A IA lê com a habilitação e as finalidades de quem pediu, propõe ações que uma pessoa aprova e registra cada execução.
- Avaliações rodam o agente como um analista sem habilitação, para provar que ele não vaza dado protegido.
- Uma instalação de borda opera sem rede e sincroniza por campo, com relógio híbrido e conflitos para decisão humana.
- Pacotes Ed25519 levam dados e atualizações, com reversão.

Veja [IA governada](ia-governada.md) e [Borda e sincronização](borda.md). Não há frota de nós, canais de lançamento nem distribuição de modelos.

## Segurança e governança

**Documentação** ([Gotham security](https://www.palantir.com/docs/gotham/security/overview/), [Markings](https://www.palantir.com/docs/foundry/security/markings/), [CBAC](https://www.palantir.com/docs/foundry/security/classification-based-access-controls/), [Restricted views](https://www.palantir.com/docs/foundry/security/restricted-views/), [Property markings](https://www.palantir.com/docs/foundry/security/property-security-markings/), [Checkpoints](https://www.palantir.com/docs/foundry/checkpoints/overview/), [Data lifetime](https://www.palantir.com/docs/foundry/data-lifetime/overview/), [Audit logs](https://www.palantir.com/docs/foundry/security/audit-logs-overview/)).
- Marcações são controles obrigatórios. O usuário precisa de todas as marcações aplicadas. Papéis não substituem marcações.
- Marcações se propagam pela hierarquia e pelas dependências de dados. Removê-las exige permissão específica.
- A classificação é hierárquica, com categorias de divulgação combinadas por "ou".
- Visões restritas filtram linhas por atributos do usuário. Propriedades podem ter marcação própria.
- Checkpoints pedem justificativa antes de interações sensíveis. Cada registro guarda horário, usuário, justificativa, tipo e recursos envolvidos.
- Retenção é ciente da linhagem e remove também os descendentes.

**No Mirante, adaptado à lei brasileira.** Classificação conforme a Lei de Acesso à Informação (ostensivo, reservado, secreto, ultrassecreto) e marcações de controle (dados pessoais, dados sensíveis, sigilo fiscal, investigação, defesa). O acesso a dados pessoais exige um checkpoint com finalidade, base legal da LGPD e justificativa. Cada leitura fica registrada. Políticas de retenção anonimizam ou apagam registros. Veja [LGPD e segurança](lgpd.md).

## Comercial e governo

A Palantir separa os dois lados pelo tipo de cliente e pela instalação, não pelo código. Foundry, Gotham, AIP e Apollo aparecem nos dois segmentos. O que muda é a oferta, a forma de contratação e o credenciamento exigido pelo governo. No Mirante, cada instalação tem uma edição (`completa`, `governo`, `defesa` ou `empresas`), e as finalidades da LGPD seguem o segmento. Veja [Governo e empresas: como separar e vender](comercial.md).

## Limite de escopo

O Mirante não implementa designação de alvos, pareamento com efetores nem comando de sensores ou armamento. O quadro operacional e os pedidos de observação atendem consciência situacional, defesa civil, logística, fiscalização ambiental e de fronteiras, busca e salvamento. Veja o [guia do quadro operacional](quadro-operacional.md).
