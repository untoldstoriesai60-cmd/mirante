# Exercício de acolhimento civil

[Simular no navegador](https://mirante-gilt.vercel.app/acolhimento/) · [Baixar o exemplo no GitHub](../biblioteca/abrigos.json) · [Entender o cálculo](solucoes.md#cálculo-do-cenário)

Uma equipe de treinamento precisa conferir se o reforço de vagas em um abrigo fictício chega a tempo. É um exercício de mesa para capacitação em proteção e defesa civil. O simulador não consulta vagas reais, não cadastra pessoas e não encaminha pedidos a órgãos públicos.

## Reproduzir com o Núcleo

1. No simulador público, clique em **Restaurar**. Há 80 vagas, demanda inicial de 70, crescimento diário de 5% e 20 vagas adicionais a partir do quarto dia. Abra **Conferir valores por dia** para ver os resultados. **Baixar CSV** salva a tabela e o déficit de referência sem reforço.
2. Use **Baixar exercício para o Núcleo**. O arquivo traz as premissas selecionadas. Para fazer o exercício padrão sem acesso à internet, use `biblioteca/abrigos.json` do repositório em uma instalação atualizada.
3. Em **Núcleo → Soluções setoriais**, selecione um projeto de treinamento. Como analista com escrita ou administrador, abra **Importar extensão do projeto**, escolha o arquivo, clique em **Validar extensão**, confira o texto e os números e clique em **Instalar no projeto**. A instalação cria o modelo naquele projeto. Nenhum gêmeo é criado até a confirmação.
4. Abra **Abrigos temporários → Novo gêmeo**. Confira as premissas e mantenha a indicação de exercício fictício no nome e na fonte. Clique em **Salvar gêmeo**. Em **Simular capacidade**, confira os sete dias, a taxa de 5%, indisponibilidade zero, 20 vagas extras e início no quarto dia. Clique em **Simular**. Confira a tabela e, se quiser conservar o resultado localmente, dê um nome ao cenário e clique em **Guardar cenário**.
5. Altere somente o início do reforço para o terceiro dia e simule de novo. Use a mesma instalação da extensão para quantas variações precisar. A chave `abrigos_exercicio` só pode ser instalada uma vez por projeto. Para repetir uma importação diferente em paralelo, use outro projeto de treinamento.

| Dia | Demanda | Vagas com reforço no dia 4 | Déficit sem reforço | Déficit com reforço no dia 4 | Déficit com reforço no dia 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 74 | 80 | 0 | 0 | 0 |
| 2 | 78 | 80 | 0 | 0 | 0 |
| 3 | 82 | 80 | 2 | 2 | 0 |
| 4 | 86 | 100 | 6 | 0 | 0 |
| 5 | 90 | 100 | 10 | 0 | 0 |
| 6 | 94 | 100 | 14 | 0 | 0 |
| 7 | 99 | 100 | 19 | 0 | 0 |

Para cada dia *d* de 1 a 7, a demanda é o teto de 70 × 1,05ᵈ. A capacidade inicial recebe o reforço a partir do dia selecionado, inclusive. O déficit é o máximo entre zero e demanda menos capacidade. O cálculo considera cada dia separadamente. Ele não estima o total de pessoas distintas ao longo da semana, não representa filas acumuladas e não prevê uma enchente. Os valores são hipotéticos e não constituem recomendação de atendimento.

## O que avaliar em uma oficina

- Uma pessoa gera o JSON. Outra repete o cenário, sem orientação de quem o criou, e compara as sete linhas com o CSV. Registre o tempo, o número de divergências e os campos que criaram dúvida.
- Pergunte por que o reforço ainda deixa um déficit de duas vagas, qual hipótese explica a diferença entre os dias 3 e 4 e quais informações faltariam para avaliar a situação real.
- Compare os resultados com uma planilha simples. Se o Mirante economizar tempo, peça que outro grupo reproduza o exercício. Se uma equipe detectar uma falha, inclua o caso no conjunto de testes antes de publicar uma nova edição.

A separação em projeto de treinamento facilita a revisão. Use exclusivamente números fictícios. Não inclua nomes, endereços ou documentos pessoais nos campos livres. O servidor recusa vínculos de gêmeos de exercício a entidades ou instalações do projeto e recusa seu uso como evidência de um plano de ação. Os demais recursos do projeto, como campos de texto e documentos, continuam disponíveis aos membros autorizados.

## Formato aberto

O campo opcional `exercise` em `mirante.solution/v1` contém seis números inteiros. `capacity`, `demand` e `addition` variam de 0 a 100.000.000. `days` varia de 1 a 30, `start` de 1 a `days`, e `growth` de −50 a 25 em pontos percentuais da taxa diária. Os limites da interface pública são menores. A extensão de exercício usa `source` igual a `none` e apenas a ação de medição `measure`. A indisponibilidade inicial é zero. O modelo pode ser exportado e lido como JSON. Versões anteriores à introdução do campo precisam de atualização para validá-lo.

## Contexto institucional e caminhos de pesquisa

O [art. 16 da Lei Complementar 97](https://www2.camara.leg.br/legin/fed/leicom/1999/leicomplementar-97-9-junho-1999-377583-normaatualizada-pl.html) inclui a cooperação com a defesa civil entre as atribuições subsidiárias gerais das Forças Armadas. O Ministério da Defesa descreve o [apoio humanitário](https://www.gov.br/defesa/pt-br/assuntos/exercicios-e-operacoes/acoes-humanitarias) e a coordenação entre instituições na [Operação Acolhida](https://www.gov.br/defesa/pt-br/assuntos/exercicios-e-operacoes/acoes-humanitarias/operacao-acolhida). O exercício de enchente foi criado para o Mirante com dados fictícios e não representa uma operação real.

O [S2iD](https://www.gov.br/mdr/pt-br/assuntos/protecao-e-defesa-civil/sistema-integrado-de-informacoes-sobre-desastres) já oferece registro de desastres e pedidos de reconhecimento e de recursos. Esses processos permanecem nos sistemas oficiais. O Mirante não tem integração com o S2iD nem envia informações à administração pública.

Uma hipótese de pesquisa é avaliar a reprodutibilidade de exercícios em locais com conectividade limitada. Um grupo universitário e uma equipe de proteção e defesa civil poderiam repetir o mesmo caso em instalações separadas. A [Assessoria de Ensino e Fomento à Pesquisa do Ministério da Defesa](https://www.gov.br/defesa/pt-br/assuntos/ensino-e-pesquisa/assessoria-de-ensino-e-fomento-a-pesquisa) descreve o Pró-Defesa como programa de cooperação científica entre instituições civis e militares. A participação depende dos requisitos de cada chamada. Não há parceria, homologação, edital aberto ou elegibilidade do Mirante confirmados.

Fontes consultadas em 12 de dezembro de 2026.
