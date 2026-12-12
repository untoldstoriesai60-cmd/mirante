# Soluções setoriais

Abra **Núcleo → Soluções setoriais** em `/solucoes` e confira o projeto selecionado. As sete soluções vêm com a instalação. Cada uma tem uma visão territorial e um modelo de capacidade. A instalação local sem autenticação funciona como administrador. Para trabalhar com mais pessoas, configure [login e permissões](seguranca.md).

Para experimentar uma extensão em um projeto de treinamento, veja o [exercício de abrigos temporários](acolhimento.md). Ele usa apenas dados fictícios e pode ser reproduzido sem conexão no Núcleo.

## Uma decisão de capacidade em dez minutos

1. Abra **Saúde**. Em **CNES · abril de 2026**, selecione **Hospitais gerais e especializados**. Clique no Pará e marque Belém e Ananindeua. Na tabela de comparação, confira a quantidade de hospitais, UBS e estabelecimentos de cada município. A pesquisa aceita nome, código municipal de seis dígitos e UF.
2. Em **Comparação do recorte**, clique em **Criar gêmeo**. A seleção sugere o nome e a UF. Se o registro tiver entidade no catálogo, confira o vínculo. Para um cadastro reservado ao projeto, escolha uma empresa ou ativo do Atlas.
3. Experimente uma unidade fictícia com **120 leitos em operação** e **109 leitos necessários**. Identifique o exemplo no nome e no campo de origem da medição. A quantidade de hospitais de uma cidade, por si só, não informa quantos leitos estão disponíveis.
4. Em **Simular capacidade**, escolha 14 dias, crescimento diário de 2%, indisponibilidade de 0% e 35 leitos extras a partir do sexto dia. Clique em **Simular**. O pico do déficit cai de 24 leitos para 1. A demanda de 121 leitos no quinto dia excede a oferta antes do reforço.
5. Dê um nome e clique em **Guardar cenário**. Abra a entrada no histórico para rever os parâmetros, o gráfico e os valores diários. Mesmo que a capacidade mude depois, a simulação salva preserva a versão original.
6. Para registrar uma medição nova, informe os totais e uma justificativa. Revise os efeitos antes de **Confirmar ação**. Use **Criar aplicativo pessoal** para combinar as unidades com documentos e alertas. O aplicativo abre no [editor de blocos](monitoramento.md). Compartilhe-o no projeto quando estiver pronto.

## O que cada solução mede

| Solução | Contexto territorial | Objeto usado no planejamento |
| --- | --- | --- |
| Saúde | CNES, IBGE/AMS e lotes municipais do projeto | Rede hospitalar em leitos |
| Ambiental | Focos de calor do INPE por UF nos últimos 30 dias | Capacidade de vistoria de uma base |
| Governo | Pregões eletrônicos do PNCP por UF nos últimos 30 dias | Processos por dia da equipe de compras |
| Energia | Potência de usinas com UF no catálogo | Unidade geradora em MW |
| Logística | Portos com UF no catálogo | Toneladas movimentadas por dia |
| Agro | Produção anual de soja em grão por UF, IBGE/PAM | Capacidade de armazenagem em toneladas |
| Indústria | Índice mensal de produção industrial por UF pesquisada, IBGE/PIM-PF | Peças por dia em uma linha |

Os registros do catálogo e as coletas públicas podem ter cobertura parcial. **Sem dados** indica ausência de valor. O índice industrial usa base 2022 = 100. O resumo mostra o maior índice do recorte, pois somar índices estaduais produziria um número sem interpretação econômica. Para mudar o período da coleta, abra **Catálogo de dados**. Depois de conferir a execução, volte e clique em **Atualizar recorte**. A janela de eventos usa dias UTC e inclui hoje.

## Como interpretar os dados de Saúde

- **CNES de abril de 2026**. A referência do Ministério da Saúde distribuída pelo Ipea/geobr contém 615.401 registros. Mantivemos 479.574 estabelecimentos sem motivo de desativação registrado na competência, em 5.571 municípios. O filtro usa `co_motivo_desab IS NULL`. São 5.530 hospitais gerais (tipo 05), 1.044 especializados (07) e 43.596 centros de saúde ou UBS (02). O total de estabelecimentos abrange outras categorias, inclusive consultórios. Os tipos selecionados não representam todas as modalidades de assistência hospitalar.
- Ao selecionar uma UF e uma medida de hospitais, o mapa exibe pontos aproximados. Usamos a origem das coordenadas escolhida pelo geobr, CNES ou geocodebr, e arredondamos para três casas decimais. Pode haver sobreposição, imprecisão ou pontos fora do enquadramento. Para contar, use a tabela. O tom da UF reflete o total estadual. A busca filtra as linhas, os totais do recorte e os pontos.
- **CNES 2015**. Contagem histórica de 360.177 códigos distintos por município em 5.570 municípios. O arquivo tem tratamento diferente do recorte de 2026. Evite calcular crescimento direto entre essas contagens.
- **AMS 2005 e 2009**. Em uma dessas bases, solicite a coleta das UFs no Catálogo de dados. Para um município, clique em **Coletar AMS** na linha da cidade no CNES. Depois selecione a base e **Municípios coletados**. O nível municipal usa apenas as cidades já consultadas. A AMS disponibiliza leitos, leitos destinados ao SUS, tomógrafos e estabelecimentos. Veja [indicadores e fontes](conectores.md).
- **Lote municipal do projeto**. Use **Importar indicadores municipais → Baixar exemplo fictício**. Preencha a fonte e o mês. Revise a amostra antes de gravar. Cada lote tem sua própria competência, autor e resumo SHA-256 dos valores normalizados.

### Layout dos totais municipais

Use CSV UTF-8 de até 1 MB com cabeçalho e uma linha por município. Informe `municipio` com seis dígitos ou o código completo do IBGE com sete dígitos e pelo menos uma medida. Todos os valores devem ser não negativos. Aceitamos duas casas decimais em gastos, sem separador de milhar. Deixe em branco um valor desconhecido e use zero apenas para ausência medida. Exemplo fictício

```csv
municipio;unidades;leitos;leitos_sus;profissionais;equipamentos;internacoes;gastos;casos;populacao
1501402;24;520;380;1600;35;260;450000,50;82;1270000
150060;5;45;25;80;6;52;22000;14;120000
```

Com leitos e população positiva, a cobertura corresponde a mil vezes o total de leitos dividido pelo total da população. O cálculo agrega apenas as linhas com as duas medidas válidas. O importador rejeita cabeçalhos extras, duplicações e leitos SUS acima do total informado. Não envie prontuários, nomes de pacientes, identificadores pessoais ou células pequenas que permitam reidentificação. Os campos de texto livre também exigem revisão humana. Profissionais, internações, gastos e notificações dependem de totais fornecidos pelo projeto.

## Modelo e ações

Um gêmeo digital aqui representa o estado registrado de uma unidade. Os valores são inteiros na unidade definida pela solução, com atualização manual ou via API. O vínculo guarda a origem. Alterar o cadastro de origem não atualiza as medições. Ações afetam o estado dentro do Mirante, sem emitir ordens externas ou encaminhar pacientes. A ferramenta é para planejamento agregado e não toma decisões clínicas.

| Ação | Efeito confirmado |
| --- | --- |
| Atualizar medição | Substitui capacidade nominal e demanda |
| Pausar operação | Zera a capacidade efetiva e mantém a nominal |
| Retomar operação | Volta a usar a capacidade nominal |
| Redistribuir demanda | Move demanda entre duas unidades da mesma solução e projeto, até a folga do destino ativo |

A API confere as versões e grava a redistribuição e os dois históricos em uma transação. Um conflito retorna HTTP 409. Atualize e revise a proposta antes de confirmar novamente. O histórico registra ator, momento, justificativa e estados de cada ação.

### Cálculo do cenário

O dia 1 já inclui uma aplicação do crescimento diário. A demanda do dia `d` é `ceil(demanda inicial × (1 + crescimento / 100)^d)`. A oferta do cenário é `floor(capacidade efetiva × (1 − indisponibilidade / 100))`, acrescida do reforço a partir do dia indicado. A referência conserva a capacidade efetiva e usa a mesma curva de demanda. Em cada dia, o déficit é o maior entre zero e a diferença entre demanda e oferta. O horizonte vai de 1 a 90 dias.

O cálculo é determinístico e não carrega fila entre dias. Não estima duração de internações, probabilidade de eventos ou efeito causal de uma medida. As premissas precisam de revisão local.

## Catálogo, aplicativos e extensões

Em **Núcleo → Editor de ontologia**, um administrador pode criar ou editar tipos, definir o formato dos campos, marcar obrigatoriedade e escolher ações de análise. Alterações de esquema são conferidas contra as entidades já cadastradas. O botão **Relações** permite definir origem e destino de um novo vínculo. Analistas podem localizar duas entidades e ligá-las. O catálogo é compartilhado pela instalação.

Use **Exportar JSON** em uma solução para obter seu modelo. Edite `key` e `name`, confira textos e use **Importar extensão do projeto**. O formato `mirante.solution/v1` aceita fontes conhecidas ou `none`, uma lista de ações permitidas e até dez blocos adicionais. Pausa e retomada devem ser oferecidas juntas. A instalação rejeita chaves duplicadas. Ela não carrega scripts ou URLs novos. As aplicações criadas a partir de um modelo são cópias editáveis.

Nos editores de aplicativos, painéis e pipelines, abra **Modelos da biblioteca** para exportar o modelo salvo ou carregar um arquivo com `kind`, `name` e `items`. Revise os parâmetros e escolha **Validar e criar cópia**. Instale antes as extensões referenciadas pelos blocos de gêmeos. Aplicativos e painéis importados são pessoais. Os pipelines ficam compartilhados no projeto e aguardam execução manual.

Veja a [biblioteca de exemplos](../biblioteca/), o [SDK para Python](../sdk/python/) e a [implementação de novos conectores](conectores.md#como-escrever-um-conector).

## Fontes e reprodução

Ministério da Saúde, Cadastro Nacional de Estabelecimentos de Saúde. Distribuição e tratamento espacial pelo [Ipea/geobr](https://github.com/ipea/geobr), com [metodologia de coordenadas](https://github.com/ipea/geobr/blob/master/r-package/R/read_health_facilities.R) e [publicação v2.0.0](https://github.com/ipea/geobr_prep_data/releases/tag/v2.0.0). Códigos e nomes pelo [IBGE Localidades](https://servicodados.ibge.gov.br/api/docs/localidades). Referência do pacote geobr, versão 2.0.0, de Pereira, R. H. M., Barbosa, R. J. e colaboradores (2026), *Download Official Spatial Data Sets of Brazil*. O recorte histórico usa os nomes municipais da tabela do IBGE consultada na geração.

Os arquivos distribuídos com o Mirante contêm totais municipais e pontos aproximados de hospitais. As bases originais podem conter identificadores pessoais. Para reproduzir, use uma área privada temporária, mantenha os originais fora do repositório e descarte-os conforme as regras locais. A partir da raiz, com o ambiente do backend instalado, rode

```bash
work=$(mktemp -d)
curl -fLsS 'https://github.com/ipea/geobr_prep_data/releases/download/v2.0.0/healthfacilities_202604.parquet' -o "$work/2026.parquet"
curl -fLsS 'https://www.ipea.gov.br/geobr/data_gpkg/health_facilities/2015/cnes_2015.gpkg' -o "$work/2015.gpkg"
curl -fLsS 'https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado' -o "$work/municipios.json"
backend/.venv/bin/python tools/cnes_202604.py "$work/2026.parquet" > "$work/cnes202604.json"
backend/.venv/bin/python tools/aggregate_cnes.py "$work/2015.gpkg" "$work/municipios.json" > "$work/cnes2015.json"
cmp "$work/cnes202604.json" backend/app/seed/cnes202604.json
cmp "$work/cnes2015.json" backend/app/seed/cnes2015.json
```

Os scripts conferem o SHA-256 dos arquivos geográficos e totais de controle. A API de localidades pode mudar nomes e códigos. Revise divergências antes de atualizar os arquivos distribuídos.
