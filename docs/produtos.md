# Produtos do Mirante

O Mirante atende equipes que precisam conferir dados públicos brasileiros e registrar uma decisão. A página inicial apresenta quatro áreas com navegação própria. Clique no nome do produto para trocar de área. No celular, abra o menu no topo. O logotipo leva de volta ao início.

| Produto | Entrada | Ferramentas |
| --- | --- | --- |
| Atlas | `/atlas` | Command Center, triagem, mapas 2D e 3D, linha do tempo, grafo, cenários e busca |
| Núcleo | `/nucleo` | Data Hub, linhagem, ontologia, pipelines, aprovações, Analytics e painéis |
| IA | `/ia` | Copilot, agentes e avaliação da busca de evidências |
| Infra | `/infra` | Monitoramento, projetos, permissões e auditoria |

Um único backend e um único banco atendem as quatro áreas. A sessão é compartilhada. A separação de acesso continua nos [papéis e permissões de projeto](seguranca.md). Uma pessoa com acesso a um indicador global pode consultar sua origem, mas só vê os painéis e pipelines que já tem permissão para abrir.

## Experimente com dados do Brasil

1. No **Núcleo → Data Hub**, execute **IBGE — IPCA mensal** e **BrasilAPI — Feriados**. Confira os resultados em **Execuções**. Ambos requerem internet.
2. No **Atlas → Linha do tempo**, filtre por feriado nacional e pelo ano coletado. O link de cada coleta permite conferir os registros originais. As datas usam UTC e a UF filtra os eventos vinculados diretamente a um estado, sem estimar a UF por coordenadas. Feriados nacionais aparecem com o filtro de todas as regiões.
3. Em **Núcleo → Painéis**, adicione um gráfico de IPCA mensal para o Brasil, salve e clique em **Linhagem**. O diagrama liga a coleta à observação mais recente e às configurações salvas que usam diretamente a série e a entidade. A lista mostra até dez revisões dessa observação. Consultas SQL livres e dependências indiretas ficam fora do cálculo.
4. Clique em **Testar busca**. Pergunte “Qual foi a última variação mensal do IPCA no Brasil?” e execute o teste. A busca recebe apenas a pergunta. A avaliação confere se a observação esperada entrou no contexto e em qual posição. Experimente remover a palavra IPCA ou escolher outra série esperada para verificar os limites da busca.
5. Na **Infra**, confira a situação do processador de coletas desta instância e as conclusões e falhas das últimas 24 horas. Os links de histórico abrem todas as execuções com o filtro indicado. O contador de 24 horas e o histórico completo podem ter totais diferentes.

Para trabalhar sem conexão, use o [exemplo local do Pará](operacoes.md). A avaliação de até cinco perguntas funciona sem Ollama e mantém os resultados em memória apenas enquanto a tela está aberta. Ela mede a recuperação de evidências. A exatidão do texto gerado ainda requer revisão humana.

## Pesquisa de produto e próximos passos

Referências públicas consultadas em dezembro de 2026. A comparação considera capacidades documentadas e fluxos de trabalho. A organização da interface, os nomes e as decisões de implementação são do Mirante. Cada linha distingue o que existe da próxima entrega sugerida.

| Referência pública | O que já se pode fazer no Mirante | Próxima entrega e critério de verificação |
| --- | --- | --- |
| [Gotham](https://www.palantir.com/platforms/gotham/) e [Map](https://www.palantir.com/docs/foundry/map/overview/) | Consultar eventos, cruzar ativos e focos, revisar casos e navegar entre mapa e grafo. Map também documenta análise espacial e temporal no Foundry. | Salvar uma seleção temporal por território e reproduzi-la no mapa. Os mesmos IDs devem aparecer na linha do tempo e na exportação. |
| [Foundry](https://www.palantir.com/platforms/foundry/) e [Object Explorer](https://www.palantir.com/docs/foundry/object-explorer/overview/) | Explorar entidades, relações, indicadores e ações. | Salvar conjuntos dinâmicos por projeto, como as usinas de uma bacia por faixa de potência. Aplicar o mesmo conjunto a painéis e mapas e registrar entradas e saídas após uma coleta. |
| [Data Lineage](https://www.palantir.com/docs/foundry/data-lineage/overview/) | Localizar a origem de uma observação e as referências diretas em gráficos e condições. | Rastrear transformações por coluna e mostrar o impacto de uma mudança de unidade antes de publicar a nova versão. |
| [AIP](https://www.palantir.com/platforms/aip/) e [AIP Evals](https://www.palantir.com/docs/foundry/aip-evals/overview/) | Conferir citações e testar a recuperação de um indicador na base local. | Salvar baterias de perguntas em português com resultados esperados e versões dos dados. Comparar duas versões do assistente e registrar omissões, citações inválidas e respostas sem apoio. |
| [Monitoring views do Foundry](https://www.palantir.com/docs/foundry/monitoring-views/overview/) | Acompanhar fila, falhas, serviços e atualização de INPE e ANEEL. | Permitir prazos de atualização por fonte e notificações locais. Uma fonte atrasada deve gerar um único incidente até a recuperação. |
| [Apollo](https://www.palantir.com/platforms/apollo/) | Consultar a versão da API e os componentes da instalação. | Criar um manifesto de versões e validar restauração de banco e imagem em uma instalação de teste. Distribuição e reversão automatizadas entre ambientes ainda estão fora do produto. |

## Onde investir primeiro no Brasil

**1. Defesa civil e meio ambiente.** Conectar os filtros do mapa, da linha do tempo e dos casos é a prioridade de menor custo. O projeto já possui dados do INPE, ANEEL e IBGE. Uma equipe poderia reconstruir um período de queimadas, conferir lacunas nos arquivos e salvar o recorte para o próximo turno. Vincular os [boletins do Cemaden](https://www.gov.br/cemaden/pt-br/assuntos/monitoramento) como contexto com data, fonte e território. Manter separadas as observações e a interpretação do analista.

**2. Compras públicas.** Prototipar a [API de consultas do PNCP](https://www.gov.br/pncp/pt-br/pncp/manuais) para uma UF e um mês. Guardar identificador da contratação, órgão, período, município, categoria e valores agregados. Tratar retificações sem duplicar totais. Comparar com despesas do [Portal da Transparência](https://portaldatransparencia.gov.br/api-de-dados) apenas quando houver chaves e conceitos compatíveis. Valor contratado e despesa paga representam etapas diferentes.

**3. Confiabilidade antes de ampliar a operação.** Introduzir testes com séries revisadas, localidades homônimas, datas de referência diferentes e coletas incompletas. Só depois ampliar o uso de modelos locais e a distribuição para várias instalações. Priorizar dados agregados, licenças compatíveis e uma instalação básica que rode sem GPU.

As referências brasileiras acima são propostas de integração. O cadastro de uma fonte no catálogo não significa que um conector esteja implementado.
