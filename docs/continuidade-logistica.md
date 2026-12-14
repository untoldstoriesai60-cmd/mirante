# Continuidade logística no Rio Grande do Sul

[Atlas → Continuidade logística](/atlas/distribuicao) é um exercício civil com três centros fictícios. O mapa usa a malha municipal do Atlas. Os marcadores são ilustrativos e os traços indicam vínculos de apoio. O exercício não contém previsão meteorológica, navegação, veículos identificados, integração com câmeras rodoviárias ou envio de ordens.

**Perigo imediato** — Acione o plano de emergência e procure o abrigo resistente indicado. Afaste-se de janelas, docas e coberturas de grande vão. Proteja cabeça e pescoço. Não tente salvar mercadorias. Confira as pessoas em segurança e aguarde liberação das autoridades e avaliação da estrutura antes do retorno. Bombeiros 193 e Defesa Civil 199. Consulte a [Defesa Civil RS](https://www.defesacivil.rs.gov.br/), os [alertas oficiais](https://www.gov.br/mdr/pt-br/assuntos/protecao-e-defesa-civil/alertas-de-desastres) e as orientações sobre [abrigo](https://www.weather.gov/safety/tornado-during) e [preparo da empresa](https://www.osha.gov/tornado/preparedness).

## Reproduzir

1. Inicie a instalação normal do Mirante com Atlas ativo. Em **Continuidade logística**, comece pelo exemplo. O perfil de leitura vê o exemplo. O de analista pode recalcular, perguntar e registrar.
2. Selecione um plano na tabela e um centro no mapa. Arraste para deslocar, amplie, use o botão de restauração e mova a régua entre 0 e 72 horas. A linha branca é a hora selecionada. A marca amarela é o prazo de 24 horas. A curva verde conta as entregas acumuladas.
3. Teste 12 h, 36 h e 72 h de parada. Em **Testar atrasos**, selecione uma célula. A tabela mostra a fila da primeira opção em cada cenário. Em **Como calculamos**, confira as hipóteses em uso.
4. Pergunte “E se o apoio de Caxias ficar indisponível?”. Veja a proposta e clique em **Simular sem Caxias** para aplicá-la. A comparação da consulta usa os melhores planos de cada cenário, independentemente da linha que o usuário estiver explorando.
5. **Registrar escolha** guarda a justificativa e uma cópia do estudo. Confira **Histórico** e **Explorar uma cópia**. Exporte o JSON para conferir os valores por hora. O arquivo inclui a justificativa se a escolha foi registrada. Evite informações pessoais. Na instalação sem login, todos compartilham a conta local.

## O que a experiência reaproveita do AIP

A análise é funcional e usa apenas demonstrações e documentação pública. A implementação foi escrita para o Mirante.

| Responsabilidade | Referência pública | Escopo da implementação |
| --- | --- | --- |
| Contexto de negócio | [Ontology](https://www.palantir.com/docs/foundry/ontology/overview/) | Estruturas tipadas de centro, carteira, disponibilidade, estoque e custos. Dados de exercício locais, sem ERP. |
| Perguntas e ferramentas | [AIP Chatbot Studio](https://www.palantir.com/docs/foundry/chatbot-studio/overview/), [Tools](https://www.palantir.com/docs/foundry/chatbot-studio/tools/), [AIP Logic](https://www.palantir.com/docs/foundry/logic/overview/) | Classificação em uma análise permitida, parâmetros validados em código e texto montado a partir de resultados calculados. |
| Hipótese isolada | [Ontology scenarios, beta](https://www.palantir.com/docs/foundry/ontology/overview-ontology-scenario/) | Nova execução em memória. Sem sincronização com uma base de produção ou alteração de pedidos. |
| Escolha humana | [Action types](https://www.palantir.com/docs/foundry/action-types/overview/) | Gravação explícita em banco local. O servidor recalcula o estudo, confere a revisão SHA-256 e recusa planos inviáveis. O hash serve para checar consistência, sem valor de assinatura. |
| Validação | [AIP Evals](https://www.palantir.com/docs/foundry/aip-evals/overview/), [governança](https://www.palantir.com/docs/foundry/aip/ethics-governance/) | Testes automatizados de invariantes, isolamento por usuário, falha do modelo e perguntas urgentes. Sem plataforma completa de avaliação. |

### Modelo local opcional

Com os produtos Atlas e IA ativos, configure o processo do backend. Para reproduzir a demonstração com Ollama na mesma máquina e o modelo já instalado, use as variáveis abaixo. O download inicial exige rede ou fornecimento local dos pesos.

```sh
ollama pull qwen2.5:1.5b
export MIRANTE_OLLAMA_URL=http://127.0.0.1:11434
export MIRANTE_OLLAMA_MODEL=qwen2.5:1.5b
```

Em contêineres da instalação, use o endereço interno do serviço Ollama. O endereço do serviço deve ser confiável. A integração aceita loopback e o nome de serviço ollama, desativa proxies de ambiente e redirecionamentos e rejeita modelos sinalizados como remotos. Se necessário, restrinja também a saída de rede da infraestrutura. A página de [modelos hospedados pelo cliente no AIP](https://www.palantir.com/docs/foundry/aip/self-host-models/) descreve uma possibilidade do produto de referência. O Mirante usa seu próprio cliente Ollama.

A consulta envia ao modelo o catálogo de análises e o texto digitado. Não envia a carteira, a justificativa, os arquivos de vídeo ou o histórico. O modelo devolve um nome de análise em JSON. Uma falha de conexão, modelo ausente ou resposta inválida ativa regras locais identificadas na tela. O aviso de segurança fica sempre visível. Perguntas com sinais explícitos de urgência recebem orientação fixa antes de qualquer chamada ao modelo. Isso não constitui um serviço de emergência ou triagem clínica.

### Cálculo reproduzível

A meta é entregar até a hora 24. Há 3.600 pedidos de uma unidade na hora zero, sem entrada de novos pedidos. Os apoios usam estoque próprio e só operam em condições seguras.

| Centro | Espera | Processa/h | Estoque inicial | Viagem | Ativação extra | Extra por pedido |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Canoas | 36 h | 180 | 3.600 | 2 h | R$ 0 | R$ 0 |
| Caxias do Sul | 2 h | 120 | 1.800 | 4 h | R$ 4.200 | R$ 8 |
| Santa Cruz do Sul | 2 h | 80 | 1.440 | 5 h | R$ 2.800 | R$ 10 |

- Para cada plano, aloque os pedidos por hora de chegada, até a hora 72. Em caso de empate, dê preferência ao menor custo variável. A primeira entrega requer espera, uma hora inteira de carregamento e viagem. Os atrasos manuais aumentam o tempo de viagem dos dois apoios.
- Caxias começa a entregar na hora 7. Até a hora 24, pode entregar 18 × 120, limitado a 1.800 pelo estoque. Santa Cruz começa na hora 8 e entrega 17 × 80 = 1.360. Resultado de 3.160 no prazo, 80 em trânsito e 360 por expedir. O custo em 72 h é 4.200 + 1.800 × 8 + 2.800 + 1.440 × 10 = R$ 35.800.
- Compare os quatro planos pela menor fila em 24 h, depois pela fila em 72 h, custo extra e hora de conclusão. A ordenação escolhe entre políticas fixas. Ela não resolve um problema geral de otimização de cargas.
- Com parada de 12 h, Canoas e Caxias bastam para cumprir a meta por R$ 18.600. Os dois apoios adiantariam o fim da hora 24 para a 20, por R$ 10.480 a mais. Com parada de 72 h, os dois apoios esgotam o estoque e sobram 360 pedidos mesmo no fim do exercício.
- Uma operação real exige novos pedidos por hora, mix de produtos, estoques confirmados, turnos, segurança de cada acesso, tempos medidos, frota, contratos e autorização de reabertura. Não há estimativa de danos, custo total ou probabilidade de tornado.

### API e verificação

O prefixo é `/api/distribuicao`. Use `GET /exemplo`, `POST /simular` com `parametros`, `POST /consultar` com `parametros` e `pergunta`. Para registrar, envie `POST /decisoes` com `parametros`, `revisao`, `plano` e `motivo`. O histórico em `GET /decisoes` devolve até 30 entradas próprias. O detalhe em `GET /decisoes/{id}` devolve a cópia original. Não há alteração de pedidos reais.

Execute `make test-backend`, `make test-frontend` e `make test-ui`. Os testes específicos ficam em `backend/tests/test_distribution.py`. O modelo real é opcional nos testes automatizados.

## Como avaliar uma futura fonte de trânsito

No exercício atual, a entrada de trânsito é manual, em horas adicionais iguais para os dois apoios. A marcação de veículos no leitor de vídeo do Mirante continua manual e separada deste fluxo.

A documentação de [mídia](https://www.palantir.com/docs/foundry/media-sets-advanced-formats/media-overview/), [reprodução por instante](https://www.palantir.com/docs/foundry/workshop-widgets/video-display/) e [ingestão contínua](https://www.palantir.com/docs/foundry/data-integration/streaming-guide/) do Foundry mostra capacidades diferentes. Ver uma imagem e um mapa sincronizados não basta para distinguir entre gravação e fonte ao vivo. Uma interface deve mostrar a hora da captura, a hora do recebimento e a idade da última atualização válida. Um vídeo gravado pode ser reproduzido em velocidade normal.

Para o caso de Canoas, o dado mais útil é o tempo adicional de viagem e a condição de acesso, por origem e período. Uma contagem de veículos, mesmo correta, não confirma que o acesso está liberado. Uma contagem baixa pode significar pouco movimento, interdição ou indisponibilidade da fonte.

| Fonte consultada | Possibilidade de uso civil | Limite a verificar |
| --- | --- | --- |
| [Controle e monitoramento da EPTC](https://prefeitura.poa.br/eptc/controle-e-monitoramento-da-mobilidade) | A Prefeitura de Porto Alegre informa eventos e bloqueios via Waze for Cities. | A página de reserva de imagens informa que não há cessão direta de imagens a particulares. Não há autorização presumida para integrar a rede. |
| [Motiva Gaúcha](https://rodovias.motiva.com.br/gaucha/) | O portal apresenta câmeras e tráfego. | Confirmar com a operadora se há dados agregados, licença para uso automático, cobertura, frequência e condições de redistribuição. |
| [PNCT do DNIT](https://servicos.dnit.gov.br/dadospnct) | [Contagens e séries de tráfego](https://servicos.dnit.gov.br/dadospnct/metodologia) podem ajudar a escolher faixas de sensibilidade. | Verificar a referência temporal. Dados históricos não demonstram a duração atual de uma viagem. |

Em um piloto, registre fonte, vigência, instante da medição, trecho, duração usual, duração observada, condição de acesso e qualidade. Teste primeiro em paralelo à operação. Compare com o tempo real de entregas encerradas e acompanhe o erro absoluto em minutos, a idade dos dados, a cobertura e o efeito sobre a decisão. Uma interdição confirmada requer uma restrição explícita. A ausência de atualização deve ser exibida como desconhecida. Para isso, o simulador precisaria aceitar restrições por acesso e atrasos distintos por centro.

Prefira dados agregados na origem. Avalie com o responsável pelo tratamento a finalidade, a hipótese legal, o mínimo necessário, os controles de acesso e o descarte de qualquer dado pessoal. Consulte a [LGPD](https://www2.camara.leg.br/legin/fed/lei/2018/lei-13709-14-agosto-2018-787077-normaatualizada-pl.html) e o [guia da ANPD](https://www.gov.br/anpd/pt-br/assuntos/noticias/anpd-lanca-guia-orientativo-sobre-legitimo-interesse). Inferência local por si só não assegura anonimização.
