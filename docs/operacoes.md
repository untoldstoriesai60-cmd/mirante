# Do indicador à decisão

Use uma instância de teste com o projeto de demonstração. O exemplo combina três medições fictícias de potência no Pará com um caso simulado de queimadas. O limite de 20 MW serve para exercitar o fluxo. Ele não indica exposição a queimadas nem comprova danos.

## Experimento local

1. No **Visão nacional**, clique em **Abrir demonstração**. Deixe o caso de Belo Monte sem responsável. Se já usou esse caso, em **Governança → Projetos de triagem**, dê um novo nome ao projeto, marque **Simulação de Belo Monte** e clique em **Criar projeto**.
2. Baixe [exemplo-serie.csv](exemplo-serie.csv) ou use o arquivo da pasta `docs` do repositório. Abra **Catálogo de dados → Importar série**, selecione o arquivo e clique em **Gerar prévia**. Confira as colunas `data`, `valor` e `uf`.
3. Em **Identificador após local.**, digite `producao_demo`. Use o nome **Produção de exemplo** e a unidade **MW**. Clique em **Publicar série**. A coleta fica registrada com o identificador `local.producao_demo`.
4. Abra **Consultar no Assistente → Resumir série**. A medição mais recente deve ser **22,4 MW em 01/03/2025**. Clique em `[1]` para conferir o registro, abrir a série ou consultar a coleta. Sem Ollama, o assistente mostra diretamente os registros disponíveis.
5. Em **Painéis**, selecione o projeto de demonstração. Crie ou edite um painel. Escolha **Série temporal → Adicionar bloco**, o indicador **Produção de exemplo** e a entidade **Pará**. Marque **Largura total** se desejar. Dê um nome ao painel e salve.
6. Em **Fluxos de trabalho → Pipelines**, escolha o mesmo projeto e abra um novo pipeline. O modelo de simulação já traz **Propor atribuição de caso**. Acrescente **Testar indicador** e arraste esse bloco para cima ou use a seta. Selecione **Produção de exemplo**, **Pará**, operador **≥** e limite **20**. Mantenha a pontuação mínima da atribuição em **0**.
7. Clique em **Salvar pipeline → Executar pipeline**. Confira no **Histórico** a data, o valor e o link da coleta. A regra passa porque 22,4 é maior que 20. O caso continua livre enquanto aguarda revisão.
8. Em **Aprovações** ou no **Histórico**, examine o caso, escreva uma justificativa e use **Aprovar e assumir**. O caso passa para **Em análise**. Para testar uma recusa, escolha **Recusar** enquanto a proposta ainda estiver pendente. Para testar o bloqueio da regra, execute uma versão com o limite de **30**.

Em uma instalação com login, outro analista do projeto ou administrador precisa decidir. No modo individual, o usuário local confirma manualmente. A automação não pode aprovar propostas. O histórico preserva a justificativa e a versão executada do fluxo.

## Como montar um pipeline

O editor liga de 1 a 12 blocos em sequência. Cada execução usa a configuração salva no momento da partida. Uma mudança posterior no editor só vale para novas execuções.

| Bloco | Resultado |
| --- | --- |
| Coletar dados | Coloca um conector público na fila. O pipeline aguarda a conclusão. Uma falha interrompe a execução. |
| Verificar lote | Conta os registros com origem documentada da coleta imediatamente anterior. Um total abaixo do mínimo interrompe o fluxo. |
| Testar indicador | Compara a observação mais recente da entidade com um limite. Uma série vazia ou uma condição falsa interrompe o fluxo. |
| Solicitar aprovação | Pausa o fluxo. Uma aprovação permite seguir e uma recusa encerra a execução. |
| Propor atribuição de caso | Seleciona o caso aberto sem responsável de maior pontuação no projeto, respeitando o mínimo. É sempre a última etapa. Só a aprovação atribui o caso ao revisor. |

Se um caso mudar ou a data ou o valor de um indicador testado mudar antes da aprovação, o servidor rejeita a tentativa com HTTP 409. Recuse a proposta antiga e execute o fluxo novamente. Uma recusa ou falha mantém as coletas já publicadas.

As coletas precisam do worker da aplicação, ativo por padrão. Ele retoma a fila após um reinício. O modelo **IPCA e revisão** consulta o IBGE e exige internet. O botão **Executar pipeline** inicia uma execução. Agendamentos continuam disponíveis na aba **Node-RED**. O editor nativo cobre sequências com pausas, sem ramificações paralelas.

## Painéis e escopo dos dados

Um painel contém até 12 blocos. É possível reordená-los, removê-los e escolher meia largura ou largura total. Resumo, casos e aprovações refletem o projeto selecionado. Exposição de ativos, séries e coletas consultam os dados da instância.

Painéis pessoais ficam disponíveis só para o autor. **Compartilhar com o projeto** libera a visualização para seus membros. Um painel privado não altera a visibilidade dos dados de origem. Consulte as [permissões](seguranca.md).

## Importar outras séries

Publique apenas dados públicos ou agregados, sem informações pessoais. Todos os projetos da instância têm acesso aos indicadores. A importação exige papel de analista ou administrador.

| Entrada | Formato |
| --- | --- |
| CSV | UTF-8, cabeçalho na primeira linha, colunas separadas por vírgula ou ponto e vírgula. |
| Excel | Arquivo `.xlsx`, primeira aba, valores sem fórmulas. Limite descompactado de 12 MiB. |
| API HTTPS | Uma resposta GET com uma lista de objetos de mesmas colunas ou um objeto com a lista em `items` ou `data`. Sem redirecionamentos. |
| Banco | Uma tabela ou visão cadastrada no servidor. SQLite ou PostgreSQL, em modo de leitura. |

Limites por envio de 2 MiB de conteúdo, 5.000 linhas de dados, 40 colunas e 500 caracteres por célula. Mapeie uma data (`DD/MM/AAAA` ou `AAAA-MM-DD`), um valor numérico e uma coluna opcional com `BR`, sigla da UF ou ID existente da ontologia. Sem essa coluna, a série representa o Brasil. Data e entidade devem formar uma combinação única em cada envio.

A prévia exibe até cinco linhas. A publicação lê a fonte novamente, compara o resumo SHA-256 dos dados normalizados e valida todas as linhas antes de gravar. Se a fonte ou a ordem mudar, gere nova prévia. Uma linha inválida impede a publicação do lote inteiro. Para corrigir um valor, use o mesmo identificador, nome, unidade, entidade e data. O histórico da coleta preserva o valor anterior.

### Cadastrar APIs e bancos

O servidor já oferece uma consulta de dez registros da meta Selic do Banco Central. Para adicionar fontes, defina as variáveis a seguir no ambiente do backend ou no `.env` usado pelo Compose. Os nomes e endereços abaixo são exemplos.

```dotenv
MIRANTE_IMPORT_APIS='{"Indicadores":"https://example.org/indicadores.json"}'
MIRANTE_IMPORT_DATABASES='{"Arquivo":{"url":"sqlite:////dados/base.db","table":"indicadores"},"Postgres":{"url":"postgresql+psycopg://leitor@banco:5432/estatisticas","table":"serie_publica"}}'
```

Reinicie o backend ou recrie o serviço `app` após configurar. Para SQLite, use um caminho absoluto acessível ao processo. Em contêineres, monte o arquivo com permissão de leitura. Para PostgreSQL, prefira um usuário restrito a uma visão com apenas as colunas públicas necessárias. Nomes de tabela admitem letras, números e sublinhado e não podem começar com um número.

A tela permite escolher apenas o nome cadastrado. A prévia exibe todas as colunas da fonte aos analistas. Mantenha credenciais fora dos nomes, das respostas e do repositório.

## Conferir as evidências do Assistente

Os links em Análise de séries e nos painéis levam ao Assistente com o indicador e a entidade selecionados. Esse recorte usa até cinco observações recentes. Para perguntas gerais, o assistente busca registros locais relevantes de indicadores, entidades, eventos e exposição. O modelo configurado no Ollama recebe o contexto numerado. Cada citação válida abre o detalhe correspondente. Confira datas, unidades, coleta e fonte antes de agir. Uma citação identifica um registro e não garante que a interpretação do modelo esteja correta.

Se a consulta não encontrar registros, o Assistente avisa que faltam dados. Se o modelo estiver indisponível, a consulta ainda exibe as evidências localizadas. Para gerar texto com IA, siga as [instruções de instalação](../README.md) para o perfil `ai`.
