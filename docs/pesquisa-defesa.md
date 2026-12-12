# Como a Palantir organiza informações para equipes de defesa e resposta a crises

Pesquisa de produto de 12/12/2026 · [Sala de situação](https://mirante-gilt.vercel.app/defesa/sala/) · [Roteiro de exercício e método](sala.md)

## O que foi possível observar

O [Gotham](https://www.palantir.com/platforms/gotham/) é apresentado pela Palantir como uma plataforma para integrar dados de múltiplas origens, construir uma visão comum entre funções e registrar a origem de produtos de análise. O material de [Defesa](https://www.palantir.com/offerings/defense/) descreve um portfólio mais amplo. A abertura em vídeo do Gotham é uma peça institucional. Para entender a interface, as melhores referências encontradas foram as demonstrações do Gotham Europa, as imagens do estudo de resposta a desastres e a documentação pública de Map no Foundry.

As fontes abaixo têm alcances diferentes. Uma captura mostra a disposição de controles. Um vídeo ilustra uma sequência de interação. A documentação descreve comportamento. A descrição comercial de um caso é um relato do fornecedor. Esta pesquisa não inclui acesso a sistemas internos, entrevistas com clientes ou avaliação independente de desempenho.

| Origem | O que se vê ou se lê na fonte | Escolha aplicada no Mirante |
| --- | --- | --- |
| [Gaia, aplicativo do Gotham](https://www.palantir.com/docs/foundry/geospatial/add-ontology-data-to-gaia/) · capturas de uma camada de aeroportos e de busca por cidades | A coluna esquerda lista camadas e itens. No centro fica o mapa. À direita, a seleção da camada de aeroportos inclui o nome da consulta de origem, a contagem de objetos, o estado da carga e opções visuais. Na busca por cidades, a lista e as áreas destacadas compartilham o filtro. | Lista e mapa abrem a mesma ficha, inclusive ao chegar pelo boletim. A ficha mostra a fonte e o saldo inicial. A conferência do TXT volta ao horário do documento, recalcula o esperado e indica a primeira divergência. A sala usa um conjunto fixo de cinco abrigos. |
| [Gotham Europa](https://www.palantir.com/platforms/gotham/europa/) · demonstração de colaboração | No vídeo de Chat, uma conversa contém uma referência visual. A navegação passa por um mapa com painel de seleção e lista tabular e volta à conversa. O site também apresenta o uso conjunto de Dossier, Chat e Slides. | Um informe abre o abrigo correspondente no horário do boletim. A tela de revisão mostra decisões, contagens pendentes e uma cópia que pode ser reaberta. A aplicação atual não implementa chat ou coedição ao vivo. |
| [Resposta a desastres em Ishikawa](https://www.palantir.com/impact/disaster-response/) · imagem do Common Operating Picture | A captura mostra controles de camadas e filtros à esquerda, mapa central e uma lista de locais com estados à direita. Outra tela combina sequência cronológica, mapas e série temporal. | A configuração brasileira mantém a lista de abrigos à esquerda, detalhes e cálculos à direita e uma linha temporal compartilhada. O mapa é fictício e funciona offline. |
| [Foundry Map · Timeline](https://www.palantir.com/docs/foundry/map/timeline/) e [Time selection](https://www.palantir.com/docs/foundry/map/time-selection/) | A animação mostra séries temporais relacionadas a objetos, controles de reprodução e um cursor comum. A documentação diferencia instante, janela e intervalo da visualização. | O cursor seleciona um instante. As três faixas mostram as 48 horas de forma condensada em nove marcações de seis em seis horas. O boletim usa um corte e a revisão cobre todas as 48 h. |
| [Readiness](https://www.palantir.com/offerings/readiness/) | A Palantir apresenta visões de recursos, pessoal e finanças orientadas à disponibilidade. Um total isolado de recursos não esclarece quando podem ser usados. | A reserva da rede, os limites físicos por abrigo, o horário da entrada e os saldos locais ficam separados. O laboratório de atraso permite testar a mesma quantidade com outro horário. |
| [Secure Collaboration](https://www.palantir.com/offerings/defense/secure-collaboration/) | A página descreve o compartilhamento de informação e o trabalho conjunto entre equipes em ambientes com requisitos distintos. | O registro local distingue autoria, revisão e recebimento, com controle por projeto. O JSON de intercâmbio contém decisões e a edição do cenário. Não há classificação de segurança nem certificação de ambiente governamental. |

As interfaces da Palantir foram consultadas como referência. Todos os elementos gráficos da sala, incluindo a carta do vale, foram construídos para o Mirante. O exemplo de Ishikawa é uma implementação que a empresa descreve como tecnologia Palantir. A fonte não basta para atribuir cada tela ao Gotham.

## O que há por trás das telas

**Gotham e Foundry têm interfaces próprias e podem compartilhar objetos.** A [documentação de integração](https://www.palantir.com/docs/foundry/object-link-types/enable-gotham-integration/) descreve configurações em que tipos definidos no Foundry ficam disponíveis no Gotham. As possibilidades variam conforme a instalação. A documentação do Gaia mostra tanto a busca por objetos quanto o uso de conjuntos salvos no Object Explorer. Em vez de presumir uma interface universal, é mais útil perguntar o que acompanha o dado de uma tela a outra.

| Função | Evidência pública | Consequência para o Mirante |
| --- | --- | --- |
| Representar o que existe | A [Ontology](https://www.palantir.com/docs/foundry/ontology/overview/) define tipos de objeto, propriedades, relações e funções. Várias aplicações podem usar essa representação. | Um abrigo tem identificador persistente no exercício. Uma observação pertence ao par abrigo e horário. Um plano se refere à edição do cenário. Uma revisão se refere a uma versão do plano. A integração geral entre o Núcleo e essa representação ainda é uma oportunidade. |
| Validar o que muda | As [Actions](https://www.palantir.com/docs/foundry/action-types/overview/) agrupam mudanças, parâmetros, critérios de submissão e possíveis efeitos, como uma notificação. A mesma regra pode aparecer em mais de uma aplicação. | O navegador antecipa o saldo. A API valida autorização, limite local, reserva total e edição. O servidor recalcula os resultados. O teste compara cada linha com o navegador. Não há ordem externa nem envio de mensagem. |
| Permitir análise com IA | O [AIP](https://www.palantir.com/docs/foundry/aip/overview/) trata da integração de modelos, controle e observabilidade. No [AIP Evals](https://www.palantir.com/docs/foundry/aip-evals/overview/), um teste define entrada, saída esperada e critério de avaliação. Métricas podem ser comparadas por caso e por execução. | A sala atual calcula tudo por regra. Uma futura avaliação de resumos pode usar boletins verificados e testar se a IA omite uma lacuna, troca o horário, inventa uma entrega ou soma pessoas contadas em instantes diferentes. |
| Distribuir software | A [documentação do Apollo](https://www.palantir.com/docs/apollo/) separa produtos, versões, canais de distribuição, ambientes, aprovação de mudanças e retirada de versões. | Guardar a edição exata do exercício torna o cálculo reproduzível. O HTML e o contêiner foram exercitados sem rede. Permanecem em aberto a assinatura de versões, a distribuição para várias instalações e a reversão coordenada. |

### Percurso de uma informação

Considere a ficha B03. A equipe que preenche o exercício sabe que foram distribuídos 35 kits no ginásio. A equipe seguinte precisa saber se houve compra, reposição ou consumo de saldo. A ficha mostra que havia 20 kits, o plano acrescentou 20 e restaram cinco. A decisão aponta para o ginásio no primeiro dia às 18h. Um boletim entregue às 12h não pode antecipar essa informação.

Uma planilha isolada pode conter a mesma conta. O ganho ao ligar as telas é permitir ao leitor sair da frase no relatório, abrir a ficha no mesmo instante, identificar a entrada que afetou o saldo e repetir o cálculo em outra instalação. Para avaliar o resultado, troque o número cinco por quatro no TXT. O leitor deve conseguir localizar a linha e justificar o valor esperado sem conversar com o autor. Em seguida entregue o plano sem o reforço e observe se a equipe distingue uma divergência de versão de uma divergência de contagem.

A vantagem de produto que vale testar no Brasil é a portabilidade dessa verificação. Um município, uma entidade de assistência e uma universidade podem usar a mesma edição local, sem conta comum ou cópia de cadastros pessoais. A hipótese é que exercícios revisados por profissionais, regras brasileiras documentadas e arquivos intercambiáveis aumentem a confiança entre equipes. A hipótese exige medição em campo.

## O que se aprende com o caso de Ishikawa

Após o terremoto de 2024 na península de Noto, a prefeitura de Ishikawa, no Japão, tinha informações provenientes de sistemas públicos, do aplicativo LINE e de organizações de apoio. A Palantir relata a organização de uma base comum para atendimento e, depois das chuvas intensas, uma visão territorial combinando condições ambientais e localidades. Para equipes brasileiras, uma pergunta importante é como transmitir um estado incompleto a outra organização sem perder o que falta confirmar.

No exercício do Mirante, uma unidade deixa de informar o número de pessoas e continua registrando a distribuição de kits. Colorir o abrigo como atendido com base apenas no saldo de materiais seria um erro. A tela preserva a lacuna, mantém o livro de estoque e indica a hora do último informe de pessoas. Quem recebe o plano precisa reconhecer as lacunas antes de confirmar. Usamos apenas dados agregados e fictícios.

## Um fluxo que pode ser avaliado

| Etapa | Pergunta da equipe | Evidência que fica disponível |
| --- | --- | --- |
| Reconstrução | O que estava informado às 18h? | Marcador de horário, cobertura de quatro de cinco abrigos e fichas por unidade |
| Interpretação | Por que a falta de vagas é parcial? | Escola Lagoa sem contagem, com último informe identificado e excluído da soma |
| Alternativas | O que muda com dois módulos e dois lotes? | Comparação da referência com o plano nos mesmos horários |
| Sensibilidade | O que muda se o reforço chegar no turno seguinte? | Tabela por abrigo com referência, plano e atraso de seis horas |
| Comunicação | Outra equipe consegue entender as escolhas? | Boletim com origem, horário, justificativas e pendências até aquele instante |
| Revisão | O resultado é reproduzível? | JSON mínimo, edição do cenário, recálculo pelo servidor e histórico de versões |

**Cuidado com a retrospectiva.** O modo livre deixa a turma ver o roteiro inteiro. O [exercício por turnos](https://mirante-gilt.vercel.app/defesa/sala/?turnos=1) revela um informe de cada vez, bloqueia alterações nos horários encerrados durante a sessão e abre a comparação no fim. A restrição é didática. O arquivo portátil contém os dados das 48 horas. Qualquer participante pode sair do exercício e voltar à edição livre.

## Aplicação brasileira

O [Plano Nacional de Proteção e Defesa Civil 2025–2035](https://www.gov.br/mdr/pt-br/assuntos/protecao-e-defesa-civil/pn-pdc) cobre prevenção, mitigação, preparação, resposta e recuperação. A sala se concentra em preparação por exercício de mesa. O Ministério da Integração e do Desenvolvimento Regional já oferece o [S2iD, incluindo o módulo PLANCON](https://www.gov.br/mdr/pt-br/assuntos/protecao-e-defesa-civil/sistema-integrado-de-informacoes-sobre-desastres), para elaboração de planos de contingência. A sala não acessa o S2iD, não envia notificações a órgãos e não substitui instrumentos oficiais.

Para um primeiro piloto na região de Campinas e Paulínia, a proposta é reunir alguém de proteção civil, uma pessoa de assistência social e um revisor independente. O participante que recebe o boletim deve indicar a fonte de cada número, perceber a lacuna, reproduzir o saldo do ginásio e explicar o efeito do atraso. Medir o tempo necessário e registrar divergências em cada etapa. O piloto ainda não foi realizado.

## Prioridades após o piloto

1. **Sessão conduzida por instrutor.** Sincronizar equipes em dispositivos diferentes, com liberação de informes pelo instrutor e registro do que estava disponível em cada tela no fechamento de cada turno.
2. **Interoperabilidade de exercícios.** Definir, com equipes municipais, um contrato de dados agregados com origem, instante de observação, instante de recebimento, unidade e revisões. Testar correções tardias e divergências entre duas fontes.
3. **Colaboração.** Permitir comentários ligados a uma ficha e a uma versão, com indicações de leitura e tratamento de mudanças concorrentes. Medir quantas dúvidas persistem na passagem de turno.
4. **Acessibilidade e campo.** Testar a leitura em projetores, computadores sem GPU, celulares e com leitores de tela. Oferecer uma versão de impressão de alto contraste.
5. **Avaliação.** Criar uma biblioteca de exercícios públicos revisados por profissionais. Priorizar casos em que um indicador agregado parece bom e oculta uma unidade sem atendimento. A utilidade depende de essas equipes conseguirem reproduzir decisões e encontrar erros antes do encerramento.
