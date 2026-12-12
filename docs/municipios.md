# Atlas municipal e plano de ação

O [Atlas aberto](https://mirante-gilt.vercel.app/atlas/) é uma consulta estática sem login. O mapa no Mirante local, em **Atlas → Atlas municipal**, permite comparar até cinco municípios da mesma UF, selecionar região e população mínima, baixar tabelas e abrir ações de projeto. Todos os recortes desta versão usam as referências distribuídas com o software. Coletas ou importações manuais em outros módulos não alteram esses números.

## Repetir uma análise do Pará

1. Abra [o recorte dos municípios do Pará sem hospital geral ou especializado](https://mirante-gilt.vercel.app/atlas/?uf=PA&medida=population&regra=none). Com os dados desta edição, há **26 de 144 municípios**. O filtro considera cadastros ativos na competência analisada. A população é a estimativa de residentes, sem informação sobre deslocamentos, atendimento no SUS ou demanda.
2. Escolha **Baixar recorte**. O [arquivo de exemplo](../biblioteca/para-sem-hospitais.json) permite repetir o exercício sem conexão.
3. Na instalação local, acesse `/atlas/municipios` e use **Abrir recorte**. A aplicação lê o JSON no navegador, consulta os dados locais e compara os conjuntos de códigos. Na mesma edição devem aparecer zero entradas, zero saídas e valores iguais nos municípios em comum. Se houver diferenças, confira o campo alterado e as duas edições. Clique no nome para abrir a ficha do município ou use **Baixar diferenças** para levar todas as alterações à planilha.
4. Use **Limpar filtros** e busque Belém na lista. Selecione o nome para mudar a ficha. Compare com outros municípios. Uma busca por texto limita a lista, enquanto os filtros superiores também alteram o mapa e a exportação.
5. Baixe CSV para a planilha ou GeoJSON para visualização. Para guardar a análise na equipe, confira o projeto, clique em **Criar ação**, descreva o resultado esperado e selecione responsável, prioridade e prazo. O servidor consulta a referência ao salvar. O arquivo de recorte não fornece os valores da ação.
6. No **Núcleo → Plano de ação**, registre a justificativa para iniciar, enviar à revisão, devolver, concluir ou reabrir. No **Centro de operações** aparecem as três próximas ações abertas, em ordem de prazo, prioridade e identificação mais recente.

Uma pergunta útil é quais cadastros devem ser verificados com o gestor local. A taxa do município pode refletir a existência de serviços em municípios vizinhos, diferenças de classificação ou problemas de atualização. Não use a taxa isolada para decidir abertura de unidade ou conduta assistencial.

## Definições

| Medida | Fonte e cálculo |
| --- | --- |
| População e variação | [IBGE, tabela 6579](https://sidra.ibge.gov.br/tabela/6579), variável 9324, nível municipal N6. Variação percentual igual a 100 × (estimativa de 2026 / estimativa de 2025 − 1). |
| Hospitais | [CNES via Ipea/geobr](solucoes.md#fontes-e-reprodução), abril de 2026, estabelecimentos ativos dos tipos 05 e 07. Inclui públicos e privados. |
| Centros de saúde e UBS | Mesmo recorte do CNES, tipo 02. A interface abrevia o indicador como UBS. |
| Taxas | Soma de cadastros dividida pela soma da população de 2026 do mesmo território. Multiplique por 10 mil para centros e UBS e por 100 mil para hospitais. A classificação abaixo da taxa estadual usa a razão sem arredondar. |
| Referências | Região geográfica imediata, UF e país completos. Os filtros do usuário não mudam esses denominadores. A região imediata do IBGE é uma divisão geográfica distinta da região de saúde. |
| Malha | IBGE 2025, distribuição simplificada do [Ipea/geobr](https://github.com/ipea/geobr_prep_data/releases/tag/v2.0.0). Generalizada novamente para a tela. Coordenadas geográficas aproximadas em graus, base SIRGAS 2000. O arquivo serve para explorar dados, sem precisão cadastral. |

O mapa destaca o município selecionado em amarelo. A escala usa quintis dos valores positivos na seleção. Empates recebem a mesma cor. Zero, queda e áreas fora do recorte têm cores próprias. A escala muda com o filtro. Em uma seleção com poucos valores pode haver classes vazias.

Os 5.571 códigos incluem Brasília e Fernando de Noronha. A referência inclui Boa Esperança do Norte, MT, código 5101837. A malha original do geobr contém também as áreas operacionais Lagoa Mirim e Lagoa dos Patos, sem correspondência na tabela de população municipal. Os dois polígonos não integram o Atlas.

### Controles da edição

| Território | População 2025 | População 2026 | Hospitais | Centros e UBS |
| --- | ---: | ---: | ---: | ---: |
| Brasil | 213.421.037 | 214.211.951 | 6.574 | 43.596 |
| Pará | 8.711.196 | 8.756.324 | 267 | 1.763 |
| Belém, PA | 1.397.315 | 1.396.157 | 41 | 95 |

### Formatos e permissões

- `mirante.municipios/v2` inclui `edition`, `criteria`, `ids` e `values`. Os critérios são UF, código de região imediata opcional, medida, regra e população mínima. A lista de IDs usa códigos IBGE de sete dígitos. A instalação continua lendo arquivos v1, que permitem comparar apenas a composição do recorte. Para abrir um v2 use uma instalação atualizada.
- `values` associa cada código às duas populações estimadas e às contagens de estabelecimentos, hospitais gerais, hospitais especializados e centros de saúde/UBS. O arquivo deve ter até 512 KB. Para os municípios em comum, a diferença é o valor local menos o informado no arquivo. As taxas e os limites geográficos ficam fora da comparação. O CSV de diferenças inclui um registro por campo alterado, sem entradas e saídas. Para uma nova competência, confira se as definições são comparáveis.
- A edição declarada pelo remetente não é autenticada. Uma diferença pode decorrer de uma atualização, revisão dos dados ou edição do arquivo por terceiros. Confira a fonte antes de usar. Os valores importados são lidos no navegador e não alteram a referência local. As novas ações usam apenas os números do servidor.
- As ações aceitam origem manual, município, gêmeo ou mudança em monitor. Uma mudança específica entre duas versões do mesmo monitor pode gerar uma ação por projeto. A mesma mudança comparada a outra base tem identidade diferente. O encerramento da ação não encerra o alerta.
- A evidência registrada é uma fotografia da referência. Os atalhos abrem a aplicação de origem, que pode já ter sido atualizada. Um gêmeo alterado depois de abrir o formulário exige nova consulta. As mudanças de etapa e planejamento verificam a versão para impedir sobreposição de edições.
- Leitores veem a fila e o histórico do projeto. Analistas com escrita e administradores registram ações. A conta de automação fica fora dessas rotas. Com autenticação ativa, outra conta autorizada precisa concluir a revisão. No modo individual a mesma pessoa testa todo o fluxo.
- `mirante.acao/v1` contém responsável, justificativas, referências e histórico. A exportação vai para um arquivo local e não deve ser compartilhada sem revisão. O plano não herda a lista restrita ou a proteção HMAC dos informes. Todos os membros do projeto podem ver suas ações.
- **Resultados do projeto** compara os últimos 30 dias civis, incluindo hoje, com os 30 anteriores em horário de Brasília. Criadas e concluídas pertencem a coortes diferentes. As conclusões contam ações atualmente encerradas pela data do último encerramento. Se uma ação reabrir, os totais históricos podem mudar. O tempo mediano em horas vai da criação até a conclusão. **No prazo** usa o último prazo registrado. **Com referência** inclui origens distintas de manual. O JSON `mirante.resultados/v1` inclui apenas contagens, intervalos e medianas. Grupos pequenos ainda podem revelar atividade. Revise antes de publicar.

## Reproduzir as referências e o site

Os scripts exigem o ambiente do backend. As dependências geográficas abaixo são de preparação e não entram na aplicação. A partir da raiz do repositório, em Bash, baixe as referências e instale as ferramentas temporárias.

```bash
work=$(mktemp -d)
for year in 2025 2026; do
  curl -fLsS "https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/$year/variaveis/9324?localidades=N6%5Ball%5D" -o "$work/pop${year:2}"
done
curl -fLsS 'https://servicodados.ibge.gov.br/api/v1/localidades/municipios?view=nivelado' -o "$work/locality"
curl -fLsS 'https://github.com/ipea/geobr_prep_data/releases/download/v2.0.0/municipalities_2025_simplified.parquet' -o "$work/geo25"
backend/.venv/bin/python -m pip install --no-deps --target "$work/libs" shapely==2.1.2 numpy==2.2.6
npm install --prefix "$work/maps" --ignore-scripts mapshaper@0.8.22
PYTHONPATH="$work/libs" backend/.venv/bin/python tools/municipios.py "$work" "$work/maps/node_modules/.bin/mapshaper"
backend/.venv/bin/python tools/atlas_publico.py
make test-backend
```

O primeiro script verifica os códigos, o SHA-256 da malha original, as populações nacionais e as geometrias, depois grava os arquivos por UF e a tabela de metadados. A coleta usada nesta edição ocorreu em 12/12/2026. O IBGE pode revisar estimativas ou nomes. Se houver divergência, confira os insumos e registre a nova edição antes de substituir as referências.

O segundo script usa apenas os arquivos públicos versionados. Gera as tabelas do site e copia as malhas para a distribuição independente em `site/atlas/dados`. A suíte compara todas as UFs e o recorte do Pará entre as duas distribuições. Para testar o site localmente, sirva a pasta `site/` com HTTP e abra `/atlas/`.
