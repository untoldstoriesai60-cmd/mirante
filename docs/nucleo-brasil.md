# Núcleo e IA no Brasil · o que vale construir

Pesquisa de produto de 12/12/2026 · [Demonstração](https://mirante-gilt.vercel.app/precos/?qtd=200) · [Método e testes](precos.md)

**Recomendação para o primeiro piloto em Campinas e Paulínia.** Entregar uma pesquisa de preços que outra pessoa consiga conferir sem pedir a planilha original ao autor. Medir se o revisor identifica embalagens diferentes, compras repetidas e fontes insuficientes com menos retrabalho. A hipótese vem de documentação pública, telas de produtos e registros oficiais. Ainda faltam entrevistas e observação do trabalho de uma equipe local.

## O que as interfaces da Palantir ensinam

As imagens e explicações de [Foundry](https://www.palantir.com/platforms/foundry/) e [AIP](https://www.palantir.com/platforms/aip/) permitem observar o fluxo de interação. O funcionamento interno e a adoção por clientes não podem ser deduzidos de uma captura de tela. Os exemplos a seguir vêm da documentação pública, sem acesso a instalações de clientes.

| Referência oficial consultada | Escolha de produto observada | Aplicação no Mirante |
| --- | --- | --- |
| [Workshop](https://www.palantir.com/docs/foundry/workshop/overview/) e [tela de aplicação sobre objetos](https://www.palantir.com/docs/resources/foundry/workshop/overview-object-apps-workshop-module.png) | Filtros, lista e contexto do objeto selecionado convivem na tela. A próxima ação aparece junto dos detalhes. | No Núcleo, motivos de exclusão à esquerda, linhas no centro e origem, datas e justificativa à direita. Buscar ou ordenar mantém os valores calculados. Salvar a memória habilita uma revisão com responsável. |
| [AIP Logic](https://www.palantir.com/docs/foundry/logic/overview/) | Funções de IA com entradas, lógica, testes e saídas delimitadas. | A pergunta seleciona uma de seis consultas e pode ser recusada. O serviço local calcula preços e seleciona as fontes. O modelo não recebe privilégios de escrita. |
| [AIP Chatbot Studio](https://www.palantir.com/docs/foundry/chatbot-studio/overview/) | A conversa usa informação e ferramentas de um domínio. | O assistente parte de uma memória específica do projeto. A resposta abre as linhas do cálculo. No caso da mediana são as compras centrais da sequência ordenada. |
| [AIP Evals](https://www.palantir.com/docs/foundry/aip-evals/overview/) | Conjuntos de casos, resultados esperados, execuções e comparação de métricas por caso. | O laboratório separa regras, termos técnicos, chamadas ao modelo e retornos inválidos. É possível guardar o gabarito e identificar uma regressão mesmo quando a nota total se mantém. |

O que merece investimento é a continuidade entre dado, interpretação, revisão e nova execução. Um exemplo concreto é o número da compra. Ele serve para agrupar itens, calcular o peso de cada compra, abrir uma citação e explicar a escolha a outra pessoa. Se cada tela usar uma chave diferente, a equipe volta a conferir as tabelas à mão. A implementação atual cobre um fluxo de materiais. Ainda não oferece um construtor geral de funções de IA com implantação e monitoramento contínuo.

## Onde já há oferta no Brasil

| Necessidade | O que a oferta pública ou privada já cobre | O que vale investigar com usuários |
| --- | --- | --- |
| Encontrar valores registrados | [Compras.gov.br](https://www.gov.br/compras/pt-br/sistemas/conheca-o-compras/pesquisa-de-precos) tem área do gestor, versão Lite sem login e [consulta por catálogo](https://www.gov.br/compras/pt-br/acesso-a-informacao/manuais/manual-fase-interna/manual-pesquisa-de-precos/tutorial-pesquisa-de-precos-em-dados-abertos.pdf). O [PNCP](https://www.gov.br/pncp/pt-br) publica atos das contratações. | Quantas decisões sobre embalagem, escala e repetição o revisor precisa reconstruir ao receber uma pesquisa? |
| Planejar compras de saúde | O [Banco de Preços em Saúde](https://www.gov.br/saude/pt-br/acesso-a-informacao/banco-de-precos) atende medicamentos e dispositivos e usa o CATMAT. | A mesma compra pode aparecer em duas bases? Quais campos permitem confirmar a apresentação e a identidade sem duplicar a amostra? |
| Preparar uma licitação | O [Banco de Preços](https://www.bancodeprecos.com.br/) divulga busca em múltiplas fontes, especificação de objetos e suporte ao termo de referência. A descrição é do fornecedor. | A equipe já tem uma solução contratada? Qual parte da revisão ainda ocorre fora dela? |
| Controle e auditoria | A [Alice da CGU](https://www.gov.br/cgu/pt-br/assuntos/auditoria-e-fiscalizacao/alice) atua na análise de licitações e editais. | Separar um aviso estatístico de uma constatação formal. Qual evidência é necessária antes de abrir uma revisão? |
| Preparar dados para outros projetos | A [Base dos Dados](https://basedosdados.org/) oferece conjuntos estruturados para análise. | A equipe conseguiria reutilizar o método e os testes em ambiente próprio, sem criar uma segunda base central? |

A comparação não demonstra exclusividade de mercado. O maior risco é construir uma segunda interface para uma tarefa já resolvida. A oportunidade específica a validar é a passagem entre pessoas e ferramentas, com versão dos dados, critérios de exclusão, cálculo reexecutável e testes em português no mesmo projeto.

## Evidência local e limites

Na [consulta de papel em SP](precos.md) há quatro linhas elegíveis em Campinas. Duas têm o mesmo preço de R$ 17,60 e pertencem à mesma compra. O critério de agrupamento altera a simulação de 200 pacotes em R$ 225,00. O revisor pode abrir as linhas e decidir qual tratamento é defensável. Para álcool em gel, a edição inclui em Campinas uma linha por mililitro e outra por galão de 5 L. Juntá-las numa série única distorceria a escala.

Em Paulínia não encontramos itens elegíveis no exemplo de papel do período. A [prefeitura](https://www.paulinia.sp.gov.br/) direciona para um [portal de licitações](https://transparencia-paulinia.smarapd.com.br/#/dinamico/7/Licitacoes). O [TCESP](https://transparencia.tce.sp.gov.br/municipio/paulinia/2025) apresenta receitas e despesas por exercício. Uma despesa paga, um aviso de licitação e um preço unitário homologado descrevem etapas distintas. Antes de ligar as fontes, conferir processo, unidade gestora, item, período, quantidade e estágio. Manter o vínculo pendente quando as chaves forem insuficientes. Essas fontes municipais ainda não alimentam a pesquisa de preços do Mirante.

## Como construir uma vantagem duradoura em código aberto

1. **Catálogo de casos difíceis.** Um exemplo deve ter origem pública autorizada ou ser sintético, resultado esperado, motivo, revisor e data. Começar pelas diferenças entre folha e pacote, frasco e galão, preço abaixo de um centavo, resultado tardio, itens irmãos e duas publicações da mesma aquisição. Aumentar cobertura por apresentação antes de adicionar mais fontes.
2. **Linguagem de trabalho.** Uma dúvida real como “total de processos” deve virar um caso testável. A equipe pode baixar só as perguntas e o gabarito. Separar os exemplos de desenvolvimento de uma bateria inédita, mantida por um revisor. Publicar acertos por tipo, recusas indevidas, respostas indevidas e tempo em uma máquina comum. Uma troca de modelo deve ser comparada à versão sem modelo.
3. **Validação por quem revisa.** Preservar uma versão que possa sair da instalação e ser conferida por outro órgão. O verificador atual roda só com Python. O próximo teste é repetir uma revisão sem a presença do autor e conferir se os motivos são suficientes.
4. **Contribuições voluntárias.** Perguntas, exclusões, nomes e notas de trabalho ficam na instalação. Uma equipe interessada pode propor um caso público mínimo após revisão, com permissão de uso e sem dados pessoais. Não coletar telemetria de conteúdo por padrão. Publicar correções como testes evita repetir a mesma falha em outra implantação.

O código e os dados abertos podem ser copiados. A vantagem depende do tempo para corrigir um erro reportado, do número de casos difíceis revisados por terceiros e da confiança que uma equipe tem ao adotar uma versão nova. Sem evidência de reuso, esse diferencial ainda é uma hipótese.

## Piloto proposto para a Região Metropolitana de Campinas

Começar com quem monta uma pesquisa de preços e quem recebe o processo para revisão. Convidar separadamente uma equipe de compras administrativas, uma de suprimentos de saúde e uma de controle interno. Para uma avaliação técnica, buscar um grupo de extensão ou pesquisa em sistemas de informação. Essas são sugestões de perfis. Nenhuma instituição foi contatada para este estudo.

1. **Ouvir antes de mostrar.** Pedir que expliquem o último caso público em que precisaram refazer uma pesquisa. Que arquivos receberam? Onde identificaram uma unidade incompatível? Como outra pessoa verificou a conta? Qual informação não poderia sair da rede?
2. **Medir a tarefa atual.** Usar dois conjuntos públicos de dificuldade semelhante, com pelo menos uma unidade incompatível, uma compra repetida e um recorte sem cobertura. Metade dos participantes começa pelo método habitual e metade pelo Mirante. Alternar os conjuntos para reduzir efeito de memória.
3. **Entregar a outra pessoa.** O revisor recebe o resultado sem ajuda do autor. Registrar tempo até reproduzir o total, justificativas que precisou pedir, erros não percebidos e se reconheceu a falta de amostra. Repetir no mínimo uma vez sem internet.
4. **Avaliar a IA separadamente.** Recolher, com autorização, perguntas sem identificação. Dois revisores definem o gabarito antes da execução. Registrar desacordos e guardar um conjunto que o desenvolvedor ainda não viu. Medir também quantas vezes um número plausível respondeu à pergunta errada.
5. **Decidir o próximo investimento.** Metas iniciais propostas para discussão com os participantes são reduzir em 25% o tempo mediano de revisão, reproduzir todos os totais e não aceitar silenciosamente embalagens incompatíveis no exercício. Publicar tamanho da amostra, falhas e tempos individuais anonimizados se houver consentimento. Ganhos de tempo não compensam falhas de unidade.

| Se o piloto mostrar… | Próxima entrega | Como verificar |
| --- | --- | --- |
| Falta de preços comparáveis em Paulínia | Prototipar vínculo com uma fonte municipal, mantendo casos ambíguos em fila de revisão | Medir a proporção de vínculos confirmados manualmente, com amostra dos descartados |
| Divergência em suprimentos de saúde | Validar CATMAT, apresentação e duplicidade com o BPS em um único grupo de materiais | Dois revisores conseguem reproduzir a lista de compras independentes |
| Gasto de tempo com justificativas | Comparação visual de duas memórias, destacando linhas removidas e impacto no total | Revisor identifica a mudança sem abrir planilhas auxiliares |
| Muitas recusas ou respostas deslocadas da IA | Aumentar a bateria de perguntas inéditas antes de trocar o modelo | Comparar taxas de resposta indevida e de recusa por classe em casos reservados |

O resultado mais útil desse piloto pode ser descobrir que o gargalo está no cadastro de itens ou no acesso à fonte municipal. Se isso acontecer, priorizar a qualidade da base antes de ampliar a conversa com IA.
