# Produtos do Mirante

O Mirante atende equipes que precisam conferir dados públicos brasileiros e registrar uma decisão. A página inicial apresenta seis áreas com navegação própria. Clique no nome do produto para trocar de área. No celular, abra o menu no topo. O logotipo leva de volta ao início.

| Produto | Entrada | Ferramentas |
| --- | --- | --- |
| Atlas | `/atlas` | Visão nacional, Atlas municipal, triagem, mapas 2D e 3D, empresas e ativos, investigação, recortes salvos, linha do tempo, grafo, cenários e busca |
| Núcleo | `/nucleo` | Catálogo de dados, lake e transformações, fontes conectadas, resolução de entidades, tipos de ação, Centro de operações, plano de ação, soluções setoriais, contratações públicas, [pesquisa de preços](precos.md), linhagem, ontologia, pipelines, aprovações, Análise de séries, painéis, monitores e aplicativos |
| IA | `/ia` | Assistente, leitor de PDF, agentes, laboratório de preços e avaliação da busca de evidências |
| Infra | `/infra` | Monitoramento e edição da instalação, projetos, permissões, [privacidade e acesso](lgpd.md) e auditoria |
| Defesa | `/defesa/cop` | [Quadro operacional](quadro-operacional.md), [prontidão institucional](prontidao.md), acompanhamento de unidades e exercícios, [Sala de situação](sala.md) em `/defesa/sala` e [Oficina de kits](defesa.md) em `/defesa` |
| Saúde | `/saude` | [Operação hospitalar](hospitais.md): central de capacidade, mapa de leitos, alocação e regulação, altas, centro cirúrgico, escala de enfermagem, integração com o prontuário e rede de saúde |

A página **Áreas de trabalho** lista os projetos disponíveis para a conta atual. Escolha um projeto para abrir sua triagem no Atlas. A busca no topo aceita **Ctrl + K** ou **⌘ + K**. No celular, toque no nome do produto para abrir o menu.

Um único backend e um único banco atendem as seis áreas. A sessão é compartilhada. Cada instalação pode ligar só parte dos produtos conforme a [edição](comercial.md). A separação de acesso continua nos [papéis e permissões de projeto](seguranca.md). Uma pessoa com acesso a um indicador global pode consultar sua origem, mas só vê os painéis e pipelines que já tem permissão para abrir.

O [guia de monitoramento](monitoramento.md) acompanha uma consulta ao PNCP da primeira leitura à revisão de um alerta. Inclui comparação por data e hora, pesquisa em editais e um aplicativo de equipe.

## Da compra ao laboratório de IA

No [exemplo de Campinas](precos.md), compare itens do mesmo CATMAT e apresentação em `/nucleo/precos`. Ao salvar a análise você pode atribuir uma revisão e abrir `/ia/laboratorio`. Experimente perguntas em português e siga as referências até o item original. A [pesquisa sobre o mercado brasileiro](nucleo-brasil.md) compara esse fluxo com as interfaces oficiais do Foundry e do AIP e com as opções disponíveis no Brasil.

## População no globo 3D

No **Atlas → Globo 3D**, abra `/geo/3d?uf=SP&ano=2026`. Clique em uma UF ou selecione seu nome no painel. No celular, toque no ano no canto superior esquerdo para abrir os detalhes. A cor dourada destaca a seleção. As demais cores indicam faixas de população absoluta. Os controles abaixo do globo reproduzem as estimativas na ordem de publicação. A URL guarda a UF e o ano. [Assista à demonstração](https://mirante-gilt.vercel.app/assets/video/atlas-populacao.mp4).

A fonte é a [tabela 6579 do IBGE](https://sidra.ibge.gov.br/tabela/6579), variável 9324, em pessoas. A cópia inclui 22 edições para as 27 UFs de 2001 a 2026. Em 2007, 2010, 2022 e 2023 não há estimativa nessa tabela. Cada barra ocupa uma posição por edição, sem preencher os anos ausentes. O painel mostra a diferença para a **edição anterior disponível** e a variação percentual desde 2001. Uma revisão metodológica pode afetar essas diferenças. A soma das UFs compõe o total exibido para o país.

**Baixar série CSV** inclui a UF, o ano, sua população e a soma das UFs. **Municípios** abre a edição municipal de 2026, mesmo ao selecionar um ano anterior no globo. A aba **Cadastros e eventos** (`/geo/3d?modo=atual`) mantém os intervalos próprios das coletas recentes.

O modo População usa as texturas Natural Earth II do CesiumJS e as divisas aproximadas do [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) instaladas com a aplicação. As divisas são fixas e servem para visualização. Em navegadores sem WebGL, use o seletor de UF, as barras e o CSV.

Para reproduzir a cópia a partir da raiz do repositório, com o ambiente de desenvolvimento instalado, execute os comandos abaixo.

```sh
curl --fail --location 'https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/all/variaveis/9324?localidades=N3%5Ball%5D' --output /tmp/ibge-6579.json
backend/.venv/bin/python tools/populacao_uf.py /tmp/ibge-6579.json
make test-backend
```

O conversor confere a edição e o total de 2026. Se o IBGE revisar os números ou publicar uma edição, confira as fontes e atualize em conjunto o conversor, os testes e as referências municipais.

## De uma evidência ao plano de ação

O [Atlas municipal](municipios.md) compara a rede de saúde com a população e permite transformar uma ficha em ação de projeto. Em **Núcleo → Monitores**, compare versões e use **Criar ação** ao lado de uma mudança. Na página de um gêmeo, abra a ação para registrar os valores da unidade e sua versão. A equipe acompanha os próximos prazos no **Centro de operações** e os indicadores de conclusão no **Plano de ação**.

## Planejar capacidade por setor

O [guia de soluções](solucoes.md) mostra como usar o CNES na solução setorial de saúde, criar unidades ligadas ao Atlas, simular capacidade, revisar ações e guardar aplicativos no Núcleo. Os sete modelos podem ser adaptados em JSON e distribuídos pela [biblioteca aberta](../biblioteca/).

## Investigar um território

1. Em **Núcleo → Contratações públicas**, selecione um dia encerrado e use **Coletar do PNCP**. Por exemplo, 10/09/2026 teve publicações nas 27 UFs na consulta de teste. O conector é opcional e requer internet.
2. Compare o valor global ou a quantidade de publicações pelo seletor do mapa. Clique numa UF para abrir os municípios da unidade contratante. Busque pelo nome ou código IBGE. Confira o lote de origem e abra **Linhagem do dia** para comparar revisões.
3. Use **Abrir no Atlas** para ver o boletim daquela UF e data. **Ver municípios no Núcleo** refaz o caminho inverso. A soma representa o valor global dos instrumentos publicados como despesa. Não é uma medida de pagamento nem de execução orçamentária.
4. Em **Atlas → Linha do tempo**, filtre por tipo de evento, UF e datas. O mapa e a lista usam os filtros aplicados em **Filtrar**. Clique em uma UF no mapa para restringir os resultados. **Ver Brasil** limpa a UF e mantém o período. A UF é a associação registrada na fonte, sem inferência por coordenadas.
5. Escolha um projeto e clique em **Salvar recorte**. Uma janela móvel de 7, 30 ou 90 dias termina no dia UTC da consulta. Datas fixas mantêm o período. Nos dois casos, reabrir o recorte consulta a versão atual dos registros. O resultado pode mudar após novas coletas.
6. Para focos de calor, **Atlas → Visão nacional → Ver focos e casos no mapa** abre os sete dias do projeto. A linha do tempo aponta os casos desse projeto que incluem o ID do foco nas evidências. O catálogo de eventos é comum à instalação. A escolha de um projeto determina quais vínculos privados são exibidos.

**Baixar GeoJSON** inclui todas as páginas, IDs e o número da coleta quando disponível. Registros sem coordenadas têm geometria nula. Os dados dos casos ficam fora do arquivo. Acima de 10 mil eventos, a lista continua paginada e o mapa mostra totais por UF. Reduza o recorte para visualizar pontos e exportar. Focos de calor representam detecções por satélite. Várias detecções podem pertencer a um mesmo incêndio.

## Experimente com dados do Brasil

1. No **Núcleo → Catálogo de dados**, execute **IBGE — IPCA mensal** e **BrasilAPI — Feriados**. Confira os resultados em **Execuções**. Ambos requerem internet.
2. No **Atlas → Linha do tempo**, filtre por feriado nacional e pelo ano coletado. O link de cada coleta permite conferir os registros originais. As datas usam UTC e a UF filtra os eventos vinculados diretamente a um estado, sem estimar a UF por coordenadas. Feriados nacionais aparecem com o filtro de todas as regiões.
3. Em **Núcleo → Painéis**, adicione um gráfico de IPCA mensal para o Brasil, salve e clique em **Linhagem**. O diagrama liga a coleta à observação mais recente e às configurações salvas que usam diretamente a série e a entidade. A lista mostra até dez revisões dessa observação. Consultas SQL livres e dependências indiretas ficam fora do cálculo.
4. Clique em **Testar busca**. Pergunte “Qual foi a última variação mensal do IPCA no Brasil?” e execute o teste. A busca recebe apenas a pergunta. A avaliação confere se a observação esperada entrou no contexto e em qual posição. Experimente remover a palavra IPCA ou escolher outra série esperada para verificar os limites da busca.
5. Na **Infra**, confira a situação do processador de coletas desta instância e as conclusões e falhas das últimas 24 horas. Os links de histórico abrem todas as execuções com o filtro indicado. O contador de 24 horas e o histórico completo podem ter totais diferentes.

Para trabalhar sem conexão, use o [exemplo local do Pará](operacoes.md). A avaliação de até cinco perguntas funciona sem Ollama. Use **Executar testes** para um resultado temporário ou **Executar e salvar no projeto** para guardar a busca e comparar a posição da evidência em dias diferentes. A exatidão do texto gerado ainda requer revisão humana.

## Pesquisa de produto e próximos passos

Referências públicas consultadas em dezembro de 2026. A comparação considera capacidades documentadas e fluxos de trabalho. A organização da interface, os nomes e as decisões de implementação são do Mirante. Cada linha distingue o que existe da próxima entrega sugerida.

| Referência pública | O que já se pode fazer no Mirante | Próxima entrega e critério de verificação |
| --- | --- | --- |
| [Gotham](https://www.palantir.com/platforms/gotham/) e [Map](https://www.palantir.com/docs/foundry/map/overview/) | Salvar recortes temporais por UF, abrir os casos relacionados e exportar os mesmos IDs da linha do tempo. | Permitir filtrar por polígonos e conferir a cobertura de cada dia antes de comparar períodos. |
| [Foundry](https://www.palantir.com/platforms/foundry/) e [Object Explorer](https://www.palantir.com/docs/foundry/object-explorer/overview/) | Explorar entidades, relações, indicadores e ações. | Salvar conjuntos dinâmicos por projeto, como as usinas de uma bacia por faixa de potência. Aplicar o mesmo conjunto a painéis e mapas e registrar entradas e saídas após uma coleta. |
| [Workshop](https://www.palantir.com/docs/foundry/workshop/overview/) e [Automate](https://www.palantir.com/docs/foundry/automate/overview/) | Montar aplicativos, comparar versões e criar uma ação ligada a uma alteração, preservando os dois registros. | Verificar, após a próxima coleta, se a mudança que motivou a ação persiste. |
| [Data Lineage](https://www.palantir.com/docs/foundry/data-lineage/overview/) | Localizar a origem de uma observação e as referências diretas em gráficos e condições. | Rastrear transformações por coluna e mostrar o impacto de uma mudança de unidade antes de publicar a nova versão. |
| [AIP](https://www.palantir.com/platforms/aip/) e [AIP Evals](https://www.palantir.com/docs/foundry/aip-evals/overview/) | Testar e guardar a recuperação de indicadores. Comparar versões do assistente de preços sobre a mesma memória, com perguntas, gabarito e referências. | Medir a precisão de citações e omissões em textos livres do Assistente usando conjuntos revisados por especialistas. |
| [Monitoring views do Foundry](https://www.palantir.com/docs/foundry/monitoring-views/overview/) | Acompanhar fila, falhas, serviços e atualização de INPE e ANEEL. | Permitir prazos de atualização por fonte e notificações locais. Uma fonte atrasada deve gerar um único incidente até a recuperação. |
| [Apollo](https://www.palantir.com/platforms/apollo/) | Consultar a versão da API e os componentes da instalação. | Criar um manifesto de versões e validar restauração de banco e imagem em uma instalação de teste. Distribuição e reversão automatizadas entre ambientes ainda estão fora do produto. |

## Onde investir primeiro no Brasil

**1. Defesa civil e meio ambiente.** O conector do INPE já consulta arquivos mensais para recuperar dias históricos. O próximo passo é vincular [boletins do Cemaden](https://www.gov.br/cemaden/pt-br/assuntos/monitoramento) com data, fonte e território. Manter separadas as observações e a interpretação do analista.

**2. Compras públicas.** O [PNCP](https://www.gov.br/pncp/pt-br/pncp/manuais) alimenta os agregados diários de despesas e os avisos individuais de pregões eletrônicos. A próxima etapa é comparar períodos com cobertura explícita dos dias e separar órgãos e categorias. Integrar despesas do [Portal da Transparência](https://portaldatransparencia.gov.br/api-de-dados) somente quando houver chaves e conceitos compatíveis.

**3. Confiabilidade.** Ampliar a cobertura de retificações entre datas, municípios homônimos e séries com dados ausentes. Priorizar fontes agregadas, licenças compatíveis e uma instalação básica que rode sem GPU.
