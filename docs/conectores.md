# Conectores de dados

Cada conector busca uma fonte pública e grava no modelo canônico do Mirante (entidades, relações, observações e eventos). Todos aparecem no **Catálogo de dados**, com link para a documentação oficial, licença e parâmetros.

## Conectores prontos

| Chave | Fonte | Grava | Frequência sugerida | Observações |
| --- | --- | --- | --- | --- |
| `ibge_soja` | [IBGE/PAM 1612](https://sidra.ibge.gov.br/tabela/1612) | `ibge.soja` em toneladas por UF | anual | `periodo` AAAA, padrão 2024, variável 214, categoria 2713 |
| `ibge_pim` | [IBGE/PIM-PF 8888](https://sidra.ibge.gov.br/tabela/8888) | `ibge.pim` por UF pesquisada | mensal | `periodo` AAAAMM, padrão 202601, variável 12606, indústria geral, base 2022 = 100 |
| `ibge_ams` | [IBGE/AMS 32](https://cidades.ibge.gov.br/brasil/pesquisa/32/28163) | `ams.unidades`, `ams.leitos`, `ams.leitos_sus`, `ams.tomografos` | histórica | 2005 e 2009, por UF se `municipio` estiver vazio ou por código municipal de seis ou sete dígitos |
| `compras_uasg` | [Compras.gov.br](https://dadosabertos.compras.gov.br/swagger-ui/index.html) | `compras.uasg_ativas` por UF | diária | `uf` obrigatória, por exemplo `PA` |
| `pncp_contratos` | [Portal Nacional de Contratações Públicas](https://www.gov.br/pncp/pt-br/pncp/manuais) | `pncp.contratos`, `pncp.valor_global` e boletins estaduais | diário | parâmetro `data` de publicação em AAAA-MM-DD, padrão ontem em Brasília |
| `ibge_ipca` | [IBGE SIDRA, tabela 1737](https://sidra.ibge.gov.br/tabela/1737) | série nacional `ibge.ipca_mensal` em % | mensal | últimos 12 períodos, variável 63, data no primeiro dia do mês |
| `tesouro_entes` | [Tesouro Nacional, Siconfi](https://apidatalake.tesouro.gov.br/docs/siconfi/) | `tesouro.municipios_siconfi` por UF e Brasil | mensal | cadastro paginado, contagem de códigos de município únicos na data da coleta |
| `brasilapi_feriados` | [BrasilAPI](https://brasilapi.com.br/docs#tag/Feriados-Nacionais) | eventos nacionais `holiday` em `pais:BR` | anual | parâmetro `ano` opcional, padrão do ano atual |
| `ibge_municipios` | IBGE Localidades | 5.571 entidades `municipio` ligadas às UFs | mensal | parâmetro `uf` restringe a um estado |
| `ibge_populacao` | IBGE SIDRA (agregado 6579) | série `ibge.populacao` por UF e Brasil | anual | |
| `bcb_sgs` | Banco Central — SGS | `bcb.selic`, `bcb.ipca`, `bcb.ipca_12m`, `bcb.dolar`, `bcb.ibc_br` | diário | o SGS limita consultas diárias a 10 anos |
| `inpe_queimadas` | INPE — CSV diário e histórico mensal de focos | eventos `fire` com FRP, bioma e UF | a cada 3 h | `dias` de 1 a 10 e `data_fim` opcional em AAAA-MM-DD |
| `aneel_usinas` | ANEEL — SIGA (CKAN) | entidades `usina` ≥ `min_mw` em operação | semanal | une com as usinas do seed num raio de 15 km |
| `usgs_terremotos` | USGS GeoJSON | eventos `earthquake` | horário | |
| `nasa_eonet` | NASA EONET v3 | eventos `natural_event` | a cada 6 h | |
| `gdelt_noticias` | GDELT DOC 2.0 | eventos `news` | a cada 30 min | limite agressivo por IP; use intervalos longos |
| `worldbank` | Banco Mundial — WDI | `wb.*` (PIB, crescimento, inflação, desemprego, exportações, renováveis) | mensal | CC BY 4.0 |
| `open_meteo` | Open-Meteo | clima atual e previsão por UF (propriedades) | horário | uso gratuito não comercial, ~10 mil chamadas/dia |
| `osm_aeroportos` | OpenStreetMap — Overpass | entidades `aeroporto` com IATA | mensal | servidores públicos Overpass têm cota por IP |

Execute pela interface (Catálogo de dados), pela API ou pelo Node-RED:

```bash
curl -X POST localhost:3000/api/connectors/bcb_sgs/run -H 'Content-Type: application/json' -d '{"params": {"anos": 5}}'
```

O Catálogo de dados informa a última atualização bem-sucedida. A triagem sinaliza o INPE após seis horas e a ANEEL após oito dias. A importação histórica do INPE fica fora do cálculo de atualização regular. Arquivos ausentes reduzem a cobertura da janela. Se nenhum arquivo estiver disponível, a coleta termina com erro.

A fila reaproveita a execução ativa quando o conector e os parâmetros são iguais. A retomada reprocessa o lote interrompido. Para investigar uma revisão, consulte `GET /api/provenance` com `kind` e `key`. Para `entity` e `event`, use o ID do cadastro. Para `observation`, use a chave composta, por exemplo `inpe.focos|uf:PA|2024-09-10`. A paginação usa `before` com o ID da última versão recebida.

O pipeline padrão (`POST /api/pipelines/run`) roda, nesta ordem: `ibge_populacao`, `bcb_sgs`, `worldbank`, `usgs_terremotos`, `nasa_eonet`, `inpe_queimadas`, `aneel_usinas`, `open_meteo`, `gdelt_noticias`.

Os conectores de IPCA do IBGE, cadastro do Siconfi, feriados e PNCP são opcionais. Selecione-os no catálogo ou adicione um bloco **Coletar dados** em Fluxos de trabalho. A suíte usa respostas simuladas. Uma validação adicional na fila real consultou as quatro APIs com sucesso em dezembro de 2026. O cliente considera as variáveis de proxy HTTP do ambiente. Confira a primeira execução em **Catálogo de dados → Execuções** antes de usar os resultados. A contagem do Siconfi representa o cadastro de entes municipais, sem valores de receitas ou despesas.

O [guia de operações](operacoes.md) explica como importar suas séries, conferir as fontes e usar um indicador em uma decisão.

## Dados setoriais

A coleta externa do IBGE é opcional. A verificação em dezembro de 2026 obteve dados de soja de 2024 para 27 UFs, índices industriais de janeiro de 2026 para 17 UFs e dados da AMS para as UFs e Belém. Os indicadores AMS usam os códigos 28163, 28311, 28318 e 28309. Os símbolos de indisponibilidade ou sigilo ficam sem observação e o hífen representa zero.

O [guia das soluções](solucoes.md) distingue as coletas públicas de séries, a referência local do CNES e os lotes municipais de acesso restrito ao projeto.

## Compras.gov.br

A [pesquisa de preços por CATMAT](precos.md) fica em **Núcleo → Pesquisa de preços**. Cada coleta de materiais pertence a um projeto e preserva os itens utilizados na análise. O conector de UASGs descrito abaixo mede quantas unidades estão ativas.

Selecione **Compras.gov.br — Unidades ativas** no Catálogo de dados e informe a UF. No modo local com o serviço de coletas ativo, o mesmo pedido pode ser enfileirado pela API.

```sh
curl -X POST localhost:3000/api/connectors/compras_uasg/run -H 'Content-Type: application/json' -d '{"params":{"uf":"PA"}}'
```

A consulta percorre as páginas do [cadastro de Unidades Administrativas de Serviços Gerais](https://dadosabertos.compras.gov.br/modulo-uasg/1_consultarUasg?pagina=1&siglaUf=PA&statusUasg=true). Confere UF, situação ativa, códigos únicos e consistência dos totais antes de publicar. Grava uma observação agregada para a UF por dia UTC. Uma nova coleta no mesmo dia atualiza o valor. O relatório do lote informa municípios identificados e unidades sem código municipal. Nenhum nome ou código individual de unidade é publicado pelo conector. O total não indica quantidade nem valor de compras.

## Pregões eletrônicos

O conector opcional `pncp_editais` usa o serviço de [consultas do PNCP](https://www.gov.br/pncp/pt-br/pncp/manuais) na rota `/v1/contratacoes/proposta`, modalidade 6. Envie `POST /api/connectors/pncp_editais/run` com `{"params":{"uf":"PA","dias":15}}`. A UF da unidade é obrigatória. O horizonte vai de 1 a 30 dias, com padrão de 15. A coleta verifica identificadores, modalidade e paginação antes de confirmar o lote, com até 100 páginas de 50 itens.

O evento usa o número de controle do PNCP como identificador estável e a publicação como data. O título guarda até 420 caracteres do objeto, com remoção de padrões de e-mail e CPF. Essa filtragem não garante anonimização. Consulte `/atlas/linha-do-tempo?kind=bid&uf=PA` para ver a situação na última coleta e o prazo em Brasília. O número em prazo considera apenas avisos divulgados cujo recebimento de propostas já começou e ainda não terminou. Uma publicação ausente em consultas futuras continua no histórico local com a última situação conhecida.

Para coleta diária às 08h15 de Brasília, defina `MIRANTE_PNCP_UF=PA` no arquivo `.env` e recrie o serviço Node-RED com `docker compose up -d nodered`. Sem a variável, o fluxo retorna antes de chamar a API. Instalações com fluxos personalizados precisam incorporar os nós `inj_pncp_editais` e `fn_pncp_editais` de `infra/node-red/flows.json`. O [guia de monitoramento](monitoramento.md) explica os alertas.

## Contratos e empenhos do PNCP

O serviço [Contratos por data de publicação](https://www.gov.br/pncp/pt-br/pncp/manuais/ManualPNCPAPIConsultasVerso1.0.pdf/@@display-file/file) aceita consultas públicas sem chave. O Mirante percorre o Brasil por dia encerrado, com páginas de 500 registros e limite de 60 páginas. Datas em andamento, páginas inconsistentes, identificadores repetidos, dia vazio ou despesa sem UF ou valor válido interrompem a publicação. Um novo lote completo para o mesmo dia substitui os totais e mantém o histórico das revisões.

A contagem usa `receita=false` e a data de publicação local do portal. A UF e o município vêm de `unidadeOrgao`. O local da unidade pode ser diferente do local de entrega. Municípios ausentes ou com código incompatível com a UF entram no grupo **Município não identificado**. O lote registra quantas receitas ficaram de fora e quantas despesas não tiveram município identificado. Os valores são somados em decimal antes da conversão para as séries numéricas do Mirante. A tela arredonda a centavos.

O conector lê apenas os campos necessários da resposta pública. Não persiste a resposta bruta, o objeto do contrato ou os dados de fornecedores. Cada dia gera duas séries para o Brasil e as 27 UFs e um boletim por UF com os totais municipais. Um boletim com zero publicações é diferente de um dia sem coleta. O horário de meio-dia UTC é uma convenção para ordenar o boletim diário. A URL de origem abre a primeira página da consulta nacional.

- `GET /api/analytics/contracts?day=2026-09-10` consulta o lote mais recente do dia. Sem `day`, retorna a última data publicada na base local.
- `GET /api/analytics/lineage?indicator=pncp.valor_global&entity=uf:PA&day=2026-09-10` consulta revisões do indicador na data.
- `GET /api/atlas/timeline?kind=procurement&uf=PA&days=30` retorna boletins estaduais. A rota `/api/atlas/events.geojson` usa os mesmos filtros de tipo, UF e período. Os parâmetros `project` e `page` valem apenas para a linha do tempo.

## Arquivos históricos do INPE

Com `data_fim` explícita, a coleta respeita exatamente os dias pedidos. Se um arquivo [diário](https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/) retornar 404, o Mirante consulta o [mensal](https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/mensal/Brasil/) uma vez por mês afetado, lê o CSV em fluxo e seleciona as datas UTC. O mensal pode ser grande. Dias sem linhas nesse arquivo ficam marcados como sem cobertura. Os campos `mensal` e `sem_cobertura` do lote discriminam as datas recuperadas e ausentes. A coleta automática continua priorizando arquivos diários recentes.

## Histórico e qualidade de um lote

Em **Catálogo de dados → Execuções**, selecione uma coleta para conferir o conteúdo publicado. Um lote pode ser concluído mesmo quando faltam arquivos do INPE. As verificações mostram a quantidade de versões rastreáveis, a proporção de arquivos recebidos em relação ao solicitado no INPE e, para a ANEEL, se vieram usinas. Uma contagem zero merece conferência e pode ser legítima. O histórico preserva o valor anterior das observações. As fichas e séries abertas pelos links mostram o estado atual.

- `GET /api/ingest/runs?connector=inpe_queimadas&status=error&limit=20` filtra por conector e situação. Use `before` com o último ID para buscar execuções mais antigas. Os estados são `queued`, `running`, `success` e `error`.
- `GET /api/ingest/runs/42/records?kind=observation&limit=25` lista versões em ordem crescente de ID. Use o valor de `next` no parâmetro `after` até receber `null`. Os filtros aceitos são `entity`, `event` e `observation`. As contagens e verificações se referem ao lote inteiro.
- **Repetir com os mesmos parâmetros** chama a rota de coleta do conector com os parâmetros originais. Requer o papel de analista ou administrador, mantém a falha no histórico e respeita a deduplicação da fila. Para ajustar parâmetros inválidos, volte ao cartão do conector.

## Catalogados (contribuições bem-vindas)

| Chave | Fonte | Situação |
| --- | --- | --- |
| `transparencia` | Portal da Transparência (CGU) | exige chave gratuita (cadastro por e-mail) |
| `dados_gov_br` | dados.gov.br (CKAN) | exige token gratuito do gov.br |
| `copernicus` | Copernicus Data Space | exige conta gratuita |
| `datasus` | OpenDataSUS / TabNet | planejado |
| `anp_precos` | ANP — levantamento de preços | planejado |

Para fontes com chave, a ideia é ler a chave de uma variável de ambiente (`MIRANTE_<FONTE>_KEY`) e marcar o conector como `ready` apenas quando ela existir. Nunca versione chaves.

## Como escrever um conector

1. Crie uma função em `backend/app/connectors/brasil.py` (fontes brasileiras) ou `globais.py`:

```python
def minha_fonte(ctx: IngestContext, params: dict[str, Any]) -> dict[str, Any]:
    ensure_indicator(ctx.db, "minha.serie", "Minha série", unit="%", source="Fonte", frequency="mensal")
    data = ctx.get_json("https://api.exemplo.gov.br/serie", params={"formato": "json"})
    rows = [("pais:BR", date.fromisoformat(d["data"]), br_float(d["valor"])) for d in data]
    n = upsert_observations(ctx.db, "minha.serie", [r for r in rows if r[2] is not None])
    ctx.note(f"{n} observações")
    return {"observacoes": n}
```

2. Registre em `backend/app/connectors/__init__.py` com um `ConnectorInfo` (nome, fornecedor, descrição, link da documentação, **licença**, categoria, parâmetros, frequência sugerida).
3. Escreva um teste em `backend/tests/test_connectors.py` com `respx`, simulando a resposta da API real (nunca dependa da rede nos testes).
4. Se fizer sentido agendar, adicione um nó em `infra/node-red/flows.json`.

### Regras

- Use sempre `ctx.get_json` (ou `ctx.http` para CSV): já tem timeout, retentativas e User-Agent identificável.
- Grave com as funções de `services/store.py` (`upsert_entity`, `upsert_relation`, `upsert_observations`, `upsert_event`); elas são idempotentes, então rodar o conector duas vezes não duplica dados.
- Ids de entidade são estáveis e legíveis: `tipo:fonte:codigo_oficial`.
- **Não colete dados pessoais.** Se uma base tiver CPF, nomes de pessoas físicas ou similares, agregue ou descarte esses campos antes de gravar.
- Respeite os limites de requisição e os termos de uso da fonte e documente-os no `ConnectorInfo`.
