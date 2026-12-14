# Mineração de processos

A Mineração de processos mostra o caminho que os casos fazem de verdade, comparado com o caminho que deveriam fazer. Serve para achar onde os casos param, por onde desviam e quais estouram prazo. A tela fica em **Núcleo → Mineração de processos** (`/nucleo/processos`).

O ciclo segue o que a Palantir publica sobre o Machinery do Foundry ([documentação](https://www.palantir.com/docs/foundry/machinery/overview/)):
1. definir os estados e as transições esperadas;
2. ligar os dados;
3. minerar o que aconteceu;
4. incorporar ou excluir o que apareceu;
5. acompanhar os casos.

## Experimente com contratações pela Lei 14.133

Clique em **Carregar contratações (Lei 14.133)**. O cenário cria cerca de 300 processos de contratação com **dados simulados**. A definição tem dez estados, da demanda ao contrato assinado:

> demanda → estudo técnico preliminar → termo de referência → pesquisa de preços → parecer jurídico → edital publicado → sessão pública → habilitação → homologado → contrato assinado

Também estão definidos os desfechos "deserto" e "revogado". O parecer jurídico tem prazo de 15 dias.

O que o cenário esconde para você achar:
- **Impugnações** e **redistribuições** de processo acontecem, mas não estão na definição. A mineração mostra os dois estados como novos.
- A unidade de **Obras** leva cerca de 2,2 vezes mais tempo no parecer jurídico que as outras.
- Alguns processos estão parados no parecer há mais de 15 dias.

Um roteiro de 5 minutos:
1. Em **Mostrar nos estados**, escolha **Tempo no estado (mediana)**. O parecer jurídico se destaca.
2. Clique no estado do parecer. Em **Quais casos**, escolha os que estão agora no estado.
3. Use **Abrir N no Explorador**. No [Explorador de objetos](explorador.md), o gráfico por unidade demandante mostra Obras na frente.
4. Mude o modo para **Mineração**. Impugnado e redistribuído aparecem como novos.
5. Clique em impugnado e use **Incorporar à definição**: impugnação é prevista em lei. Clique em redistribuído e use **Excluir da análise**: é ruído administrativo.

**Remover cenário** apaga o processo, os eventos e os objetos de demonstração.

## A tela

**Modo Definição** mostra só o processo definido. Os casos que saem da definição ficam fora das contas, a não ser que você marque **Incluir casos fora da definição**.

**Modo Mineração** mostra tudo o que os dados contêm. As cores dizem de onde vem cada elemento:
- **está na definição e nos dados**: cor normal;
- **só nos dados (minerado)**: destacado, com as ações Incorporar e Excluir;
- **só na definição, sem dados**: tracejado.

O controle **Transições mineradas** mantém só as transições mais frequentes até a porcentagem escolhida dos casos. As demais ficam ocultas, e a tela diz quantas. **Incorporar à definição tudo que está minerado** aceita tudo de uma vez.

**Mostrar nos estados** troca o número de cada estado:

| Medida | O que conta |
| --- | --- |
| Casos que passaram | Quantos casos passaram pelo estado em algum momento |
| Casos parados agora | Quantos casos estão nele agora |
| Tempo no estado (mediana) | Quanto tempo os casos passaram nele |
| Tempo dos casos atuais | Há quanto tempo os casos de agora estão nele |

A espessura das setas acompanha quantos casos fizeram aquela transição.

**Painel lateral.** Clique num estado ou numa transição para ver os detalhes e os casos. Numa transição, escolha entre os casos que a fizeram **em qualquer momento** ou **como última transição**. Clique num caso para ver a linha do tempo dele: estados, horários, quem fez e qual ação. Se o caso é um objeto da ontologia, **Abrir o objeto** leva à ficha dele.

**Abaixo do grafo**, três abas:
- **Caminhos**: as sequências de estados mais comuns, com quantos casos seguiram cada uma, a duração mediana dos concluídos e um aviso quando o caminho sai da definição. Clique num caminho para ver os casos;
- **Durações**: a distribuição da duração dos casos, separando concluídos e em andamento. Clique numa faixa para ver os casos;
- **Prazos**: os casos parados além do prazo do estado, dos mais atrasados para os menos.

Qualquer seleção de casos pode virar uma lista no Explorador de objetos, com **Abrir N no Explorador**.

## De onde vêm os eventos

Cada evento é um caso, um estado e um horário. Pessoa e ação são opcionais.

**Da própria ontologia.** Um processo ligado a um tipo de objeto e a uma propriedade de estado registra sozinho cada mudança dessa propriedade. A mudança pode vir de uma ação da ontologia ou de uma edição. O evento guarda quem fez e o nome da ação. No cenário da Lei 14.133, o tipo é `processo_contratacao`, a propriedade é `situacao` e a ação é `avancar_contratacao`.

**De um CSV.** Use **Importar registro (CSV)** num processo existente ou **Novo processo a partir de CSV** para começar do zero e minerar. O arquivo pode usar `;` ou `,` e aceita os nomes de coluna:

| Coluna | Nomes aceitos |
| --- | --- |
| Caso (obrigatória) | `processo`, `caso`, `numero_processo`, `processId`, `case_id` |
| Estado (obrigatória) | `estado`, `situacao`, `etapa`, `fase`, `status`, `state`, `activity` |
| Horário (obrigatória) | `data_hora`, `data`, `quando`, `timestamp` |
| Pessoa | `responsavel`, `usuario`, `ator`, `user` |
| Ação | `acao`, `evento`, `action` |
| Remover | `excluido`, `isDeleted`: com `sim` ou `true`, apaga o evento |

As datas podem vir como `25/03/2026 14:30` ou ISO 8601. Sem fuso, o horário é lido como de Brasília. Linhas repetidas são ignoradas, e a resposta diz quantas linhas entraram, quantas foram puladas e por quê. Cada arquivo aceita até 200.000 linhas.

Exemplo:

```csv
processo;estado;data_hora;responsavel
2026/0001;demanda;02/03/2026 09:00;ana
2026/0001;etp;05/03/2026 16:20;ana
2026/0001;parecer_juridico;19/03/2026 10:05;bruno
```

**Pela API.** `POST /api/processos/{chave}/eventos` com `{"eventos": [{"caso": "...", "estado": "...", "quando": "..."}]}`.

## Marcações

Quando o caso é um objeto da ontologia, valem as regras do objeto:
- quem não vê o objeto não vê o caso, e o caso não entra nas contas;
- casos com dado pessoal só entram com uma finalidade registrada. Sem ela, a tela diz quantos ficaram de fora. Com ela, cada acesso fica no registro com a ação "processo".

## Pela API

| Rota | O que faz |
| --- | --- |
| `GET`, `POST /api/processos` | Listar e criar processos |
| `GET`, `PUT /api/processos/{chave}` | Ver e alterar a definição |
| `DELETE /api/processos/{chave}` | Apagar (administrador) |
| `POST /api/processos/{chave}/analise` | Grafo, medidas, caminhos, durações e prazos |
| `POST /api/processos/{chave}/casos` | Casos de uma seleção |
| `GET /api/processos/{chave}/casos/{caso}` | Linha do tempo de um caso |
| `POST /api/processos/{chave}/eventos` | Enviar eventos |
| `POST /api/processos/{chave}/importar` | Enviar um CSV como `{"conteudo": "..."}` |
| `POST /api/processos/{chave}/aceitar` | Incorporar estados e transições à definição |
| `POST /api/processos/{chave}/excluir` | Excluir ou trazer de volta elementos da análise |
| `POST`, `DELETE /api/processos/demo/contratacoes` | Carregar ou remover o cenário |

Exemplo de definição:

```json
{
  "key": "atendimento",
  "nome": "Atendimento ao cidadão",
  "estados": [
    {"key": "aberto", "inicial": true},
    {"key": "triagem", "sla_horas": 48},
    {"key": "resolvido", "final": true}
  ],
  "transicoes": [{"de": "aberto", "para": "triagem"}, {"de": "triagem", "para": "resolvido"}]
}
```

Para ligar a um tipo de objeto, inclua `"tipo"` e `"propriedade_estado"`.

## Limites

- Não há editor visual da definição. A definição vem pela API, ou nasce de um CSV e da incorporação do que foi minerado.
- Não há medidas por pessoa responsável nem simulação de mudanças no processo.
- Os dados do cenário da Lei 14.133 são simulados.
- A tela não foi testada em PostgreSQL.
