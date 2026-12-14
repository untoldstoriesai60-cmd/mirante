# Explorador de objetos

O Explorador de objetos serve para fazer perguntas à ontologia sem escrever consulta: escolha um tipo de objeto, filtre, veja como as propriedades se distribuem, siga os vínculos para outro tipo e compare dois conjuntos. A tela fica em **Núcleo → Explorador de objetos** (`/nucleo/explorador`).

O fluxo segue o que a Palantir publica sobre o Object Explorer do Foundry ([documentação](https://www.palantir.com/docs/foundry/object-explorer/overview/)). O que o Mirante faz diferente está em [Marcações e finalidade](#marcações-e-finalidade).

## Começar

A página inicial lista os **tipos de objeto** com a quantidade que você pode ver, e as **explorações e listas salvas** (as suas e as compartilhadas). Clique num tipo para abrir a exploração.

A exploração tem três partes:
- a **barra de filtros**, no alto;
- os **gráficos**, um por propriedade;
- a **tabela de resultados**, com ordenação, páginas e seleção.

Tudo o que está na tela fica no endereço da página. **Copiar link** manda a mesma exploração para outra pessoa, que verá só o que as permissões dela permitem.

## Filtros

Os filtros se somam: cada um restringe o anterior.

| Filtro | Como criar | Exemplo |
| --- | --- | --- |
| Texto | Caixa **Buscar texto**. Marque **excluir** para ficar com os que não têm o texto. | "Campinas"; sem "teste" |
| Valor | Clique numa barra de gráfico, ou em **+ Filtro** com a condição "é" ou "não é". Vários valores: separe por `;`. | situação é vigente |
| Intervalo | Clique numa coluna do histograma ou da linha do tempo, ou "entre" em **+ Filtro**. Números e datas. | valor de 100 mil até 500 mil |
| Contém | "contém" em **+ Filtro**. | objeto contém "merenda" |
| Vazio ou preenchido | "sem valor" ou "tem valor" em **+ Filtro**. | sem data de término |
| Área | Clique numa célula do mapa. | objetos no oeste do Pará |
| Vínculo | Escolha um tipo de vínculo em **+ Filtro**: "tem o vínculo" ou "não tem o vínculo". | contratos sem fornecedor ligado |
| Lista salva | Abra uma lista salva. | os 12 contratos que você separou |

O **×** de cada filtro o remove; **Limpar** remove todos.

## Gráficos

Cada propriedade aparece no gráfico que combina com ela:
- **lista de valores**, para texto com poucos valores distintos. A medida pode ser **Contagem**, **Soma** ou **Média** de uma propriedade numérica (pela API, também máximo e mínimo);
- **histograma**, para números. Quando poucos valores muito altos achatariam o gráfico, a última coluna junta a cauda ("X ou mais");
- **linha do tempo**, para datas, por dia ou por mês;
- **mapa de agrupamentos**, para objetos com localização.

Clique numa barra, coluna ou célula para filtrar por ela. **Adicionar gráfico** inclui outra propriedade; o **×** do gráfico o tira da tela. O Mirante não sugere gráfico para propriedades em que quase todo valor é único, como códigos.

## Seguir vínculos

O cartão **Objetos ligados** mostra, para os objetos filtrados, quantos objetos de cada tipo estão ligados a eles. **Ver esses objetos** abre o outro tipo já filtrado pelo vínculo. Exemplo: de "contratos vigentes acima de R$ 1 milhão" para "os fornecedores desses contratos".

## Comparar dois conjuntos

**Comparar conjuntos** cria um conjunto B ao lado do A, cada um com seus filtros e sua cor (azul e laranja). Os gráficos mostram os dois lado a lado. Clique na barra de filtros de um conjunto para escolher qual deles os cliques nos gráficos filtram. **Encerrar comparação** volta a um conjunto só.

## Salvar e exportar

- **Salvar exploração** guarda filtros, gráficos e comparação com um nome. Ela pode ficar só para você ou compartilhada com todos os usuários da instalação.
- Marque linhas na tabela e use **Salvar N como lista**: um conjunto fixo de objetos, que não muda quando os dados mudam.
- Compartilhar uma lista não dá acesso aos objetos. Cada pessoa vê só os objetos da lista que pode ver.
- Só quem criou pode alterar ou apagar. Administradores também podem.
- **CSV** baixa os resultados filtrados, com `;` como separador. Precisa do papel de analista.

## Marcações e finalidade

O Explorador segue as mesmas regras de acesso do resto do Mirante:
- objetos com marcação que você não tem não aparecem em lugar nenhum, nem nos totais;
- propriedades com marcação aparecem como `[protegido]`, e não podem ser filtradas nem usadas em gráfico. Tentar filtrar por elas devolve erro;
- objetos com dado pessoal, sem uma finalidade registrada, entram no total do tipo, mas ficam fora dos filtros e dos gráficos. Se entrassem, um filtro revelaria o conteúdo que a marcação protege. A tela avisa quantos ficaram de fora;
- com a finalidade registrada, esses objetos entram, e cada um que for usado num filtro ou gráfico fica no registro de acessos com a ação "explorar".

## Pela API

| Rota | O que faz |
| --- | --- |
| `GET /api/explorador/tipos` | Tipos com contagem visível |
| `POST /api/explorador/consulta` | Filtros, gráficos, vínculos e uma página de resultados |
| `POST /api/explorador/exportar` | CSV dos resultados (analista) |
| `GET`, `POST /api/explorador/salvos` | Listar e criar explorações e listas |
| `GET`, `PUT`, `DELETE /api/explorador/salvos/{id}` | Abrir, alterar ou apagar |

Exemplo de consulta:

```json
{
  "tipo": "contrato",
  "filtros": [
    {"op": "em", "campo": "properties.situacao", "valores": ["vigente"]},
    {"op": "entre", "campo": "properties.valor", "min": 100000},
    {"op": "vinculo", "direcao": "saida", "alvo": {"tipo": "empresa"}, "negar": true}
  ],
  "graficos": [{"campo": "properties.orgao", "agregacao": {"op": "soma", "campo": "properties.valor"}}]
}
```

Combine filtros com `{"op": "ou", "filtros": [...]}` e negue com `{"op": "nao", "filtro": {...}}`.

## Limites

- A análise considera até 50.000 objetos por tipo. Acima disso, a tela avisa e pede um filtro. Filtros por vínculo valem para até 20.000 objetos.
- Não há gráfico de pizza, grade nem tabela de estatísticas, e não dá para arrastar um intervalo no histograma.
- A busca de texto não tem "começa com".
- A tela não foi testada em PostgreSQL.
