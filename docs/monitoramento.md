# Acompanhar o que mudou

O exemplo usa pregões eletrônicos do Pará. Também funciona com focos de calor, outros eventos do Atlas e séries numéricas do Núcleo. Para experimentar com uma equipe, configure o [acesso por projeto](seguranca.md) antes de cadastrar informações internas.

## Do pregão ao alerta

1. Em **Núcleo → Monitores → Novo monitor**, escolha um projeto. Use o nome *Manutenção no Pará*, tipo *Pregões eletrônicos*, UF *PA*, palavra *manutenção* e mínimo de *2* mudanças. Deixe o período livre e o raio vazio. Inicie o monitor.
2. Abra **Núcleo → Catálogo de dados → PNCP — Pregões eletrônicos**. Informe a UF `PA` e o horizonte de `20` dias. Clique em **Coletar**, aguarde o fim da execução e confira o resultado em **Ver pregões**. O volume depende da data.
3. Em **Monitores**, clique em **Histórico**. A primeira leitura é a referência, inclusive quando vazia. O monitor confere novamente os dados locais após cada lote processado pela fila. Use **Verificar** para antecipar uma conferência. Uma coleta idêntica mantém a versão anterior.
4. Abra **Comparar versões**. Confira o prazo, a situação e a descrição na fonte oficial. Ao **Iniciar análise** ou **Encerrar alerta**, informe uma justificativa. O histórico guarda autor e horário. **Apenas pendentes** inclui alertas abertos e em análise.
5. Para escolher dois momentos, selecione o monitor e abra **Comparar por data e hora**. Os campos usam o fuso do navegador. Cada lado corresponde à última versão registrada até aquele instante. A consulta exibe as diferenças em grupos de 30. Para recuperar um valor que mudou e depois voltou ao original, consulte também as revisões intermediárias.

Em uma base nova, duas consultas ao PNCP em 11/12/2026, horário de Brasília, retornaram 287 avisos do Pará em seis páginas por consulta. Foram encontradas 47 entradas com *manutenção*, reunidas em um único alerta de prioridade alta. A segunda coleta preservou as duas versões, a referência vazia e a primeira mudança.

### Como interpretar as mudanças

- Cada conferência conta entradas, saídas e registros alterados desde a versão anterior. Abaixo do mínimo, a revisão é informativa. A prioridade é normal ao atingir o mínimo, média a partir do dobro e alta a partir de cinco vezes o mínimo. Com mínimo 2, são respectivamente 2–3, 4–9 e 10 ou mais mudanças. A prioridade mede volume de mudanças.
- Os alertas ficam dentro do projeto. Nenhuma mensagem sai por e-mail ou por outro canal. O histórico começa na criação do monitor. Um monitor pausado conserva as versões e ao retomar compara o estado atual com a última referência disponível.
- O processo de coletas ativo confere monitores vencidos aproximadamente a cada cinco minutos, entre os lotes. A chegada de dados novos depende de uma coleta ou importação. Uma fonte atrasada, uma pausa ou uma execução longa pode deixar lacunas. Veja como [agendar a coleta diária do PNCP](conectores.md#pregões-eletrônicos).
- A busca compara uma sequência contínua no título, ignorando caixa e acentos. Datas de eventos usam UTC. Uma janela móvel pode retirar registros antigos mesmo sem nova publicação. A ausência de um pregão na consulta de propostas não confirma cancelamento. Verifique sempre o edital vigente.
- A referência é preservada quando a consulta excede 100 mil eventos candidatos ou 10 mil resultados. Restrinja o período, o tipo ou a UF. Cada versão guarda os resultados do recorte e um resumo das mudanças. Planeje espaço no banco para monitores muito amplos.

## Cobertura de uma equipe

Em **Atlas → Empresas e ativos**, crie um cadastro de teste com UF `PA`, latitude `-1.45`, longitude `-48.5`, raio de 20 km e capacidade *duas equipes*. É possível cadastrar uma empresa e vincular ativos a ela. A localização é informada pelo usuário e a capacidade é descritiva.

Clique em **Monitorar área** para abrir um recorte de focos de calor dos últimos sete dias. O cálculo usa distância em linha reta na superfície terrestre. Eventos sem coordenadas, como os pregões, ficam de fora. A proximidade serve para triagem e exige conferência de acesso por estradas, rios e outros obstáculos. Alterar o ponto ou o raio pode mudar os resultados na próxima verificação. Cadastros vinculados a ativos ou monitores ficam protegidos contra exclusão.

Para reutilizar outro filtro, abra um recorte em **Atlas → Linha do tempo** e escolha **Monitorar recorte**. O monitor copia os filtros e continua independente do recorte original. Em **Núcleo → Linhagem de dados**, selecione indicador e entidade e use **Monitorar série**. Cada data de observação é uma chave. Uma retificação do valor para a mesma data conta como alteração.

## Conferir um documento

1. Baixe um edital do portal oficial. Em **IA → Leitor de PDF**, escolha o arquivo local com texto pesquisável. Limites de 12 MB, 300 páginas e 3 milhões de caracteres. Um documento digitalizado requer reconhecimento de texto (OCR) prévio.
2. Busque palavras da cláusula. O navegador ordena os resultados por correspondência de termos e apresenta até seis páginas com um trecho de até mil caracteres por página. Clique no número para ler o texto extraído. A numeração é a posição física no PDF. Confira tabelas, anexos e a diagramação no original.
3. Para a análise opcional, revise os trechos marcados e desmarque os sensíveis. Ao clicar em **Consultar IA**, a pergunta e a seleção passam pela API do Mirante e pelo Ollama configurado. O servidor do modelo pode ser remoto. O PDF permanece no navegador.
4. A API exige uma citação presente no trecho escolhido, normalizando espaços, e associa a página desse trecho à resposta. Uma correspondência textual ainda exige revisão humana da conclusão. Se o modelo estiver indisponível, a busca local continua funcionando.

## Montar um aplicativo

Em **Núcleo → Aplicativos**, use o modelo **Pregões e contratos**, escolha a UF no bloco de eventos e acrescente instruções. É possível reordenar e remover blocos, mudar títulos e ajustar a largura. Há oito tipos de bloco e até 12 blocos por aplicativo. **Gêmeos digitais** mostra as unidades da [solução setorial](solucoes.md) escolhida. Para reutilizar o aplicativo, abra **Modelos da biblioteca** e exporte a configuração salva. O modelo **Carteira de ativos** permite cadastrar ativos e tratar alertas na mesma tela.

Use **Pré-visualizar** para conferir a disposição com ações desativadas. Depois de salvar, cada ação segue as permissões do projeto. Um aplicativo pessoal mantém a configuração visível apenas ao autor. Os cadastros e decisões realizados nele pertencem ao projeto. Para publicar a configuração para os membros, marque **Compartilhar com o projeto**.
