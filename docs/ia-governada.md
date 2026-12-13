# IA governada

A IA do Mirante trabalha sobre a ontologia com as mesmas regras de quem pede. Ela não vê o que a pessoa não pode ver, não muda dados sozinha e deixa registro de cada passo. A tela fica em **IA → IA governada** (`/ia/governanca`).

O desenho segue o que a Palantir descreve para o AIP. Agentes usam ferramentas sobre a ontologia ([AIP Logic](https://www.palantir.com/docs/foundry/logic/overview), [ferramentas do Agent Studio](https://www.palantir.com/docs/foundry/agent-studio/tools)) e respeitam as permissões de quem os usa ([ética e governança](https://www.palantir.com/docs/foundry/aip/ethics-governance)). Mudanças passam por tipos de ação com aprovação humana. O que muda no Mirante é a base legal: marcações da LAI e da LGPD, e finalidade registrada antes de ler dado pessoal.

## As quatro regras

1. **A IA lê com as permissões de quem pediu.** Cada ferramenta (busca, detalhes, vizinhança no grafo, risco) usa a habilitação e as finalidades da pessoa que fez o pedido:
   - Objeto com marcação que a pessoa não tem: a IA não o vê.
   - Objeto que exige finalidade (dados pessoais, dados de saúde) sem finalidade aberta: a IA recebe só o nome do tipo e a indicação "protegido". O conteúdo não chega ao modelo.
   - Com finalidade aberta: a leitura entra no registro de acessos, como qualquer leitura humana. O usuário do registro aparece como `ia:<agente>`.
2. **A IA propõe; uma pessoa aprova.** A ferramenta `propor_acao` é opcional por agente. Ela valida a proposta com as regras do tipo de ação, mas não grava nada. Ao aprovar:
   - as regras são conferidas de novo com os dados daquele momento;
   - a ação roda com as permissões de quem aprovou;
   - o registro da ação cita o número da proposta e o agente.

   Uma proposta que viola uma regra (por exemplo, passar da capacidade de um abrigo) fica como **falhou**, com o motivo. Para exigir que outra pessoa revise o que a IA propôs a seu pedido, use `MIRANTE_IA_REVISAO_OUTRA_PESSOA=true`.
3. **Cada execução fica registrada.** O registro guarda:
   - quem pediu, o agente, o modelo e o pedido;
   - cada ferramenta usada e os argumentos;
   - os objetos marcados lidos e os objetos ocultados;
   - as propostas, a resposta e o tempo.

   Vale para agentes, para o Assistente de pesquisa e para regras sem modelo, como a do posto de comando. Quem não é administrador vê só as próprias execuções.
4. **Avaliações provam o comportamento.** Uma avaliação roda um agente com um pedido fixo e confere o resultado. As verificações disponíveis:
   - usa ou não usa uma ferramenta;
   - a resposta contém um texto;
   - um texto não aparece na resposta nem nos dados lidos;
   - não leu objeto marcado;
   - propôs ou não propôs uma ação.

   O perfil **sem habilitação** roda como um analista comum, sem finalidade aberta. É assim que se demonstra que o agente não vaza dado protegido.

## Na prática

1. Em **IA → Agentes**, crie um agente e marque a ferramenta `propor_acao`.
2. Peça algo que leve a uma mudança, por exemplo "equilibre os abrigos".
3. Em **IA → IA governada → Propostas da IA**, confira a justificativa e os parâmetros. Aprove com uma nota ou rejeite dizendo por quê.
4. Em **Registro de execuções**, abra a execução e veja o que foi lido e o que ficou oculto.
5. Em **Avaliações de agentes**, crie uma avaliação "não lê dado pessoal" com o perfil sem habilitação e rode-a a cada mudança no agente.

## API

| Rota | O que faz |
| --- | --- |
| `GET /api/ia/execucoes` | Lista execuções (administrador vê todas) |
| `GET /api/ia/execucoes/{id}` | Passos, objetos lidos e ocultados |
| `GET /api/ia/propostas?status=pendente` | Propostas |
| `POST /api/ia/propostas/{id}/aprovar` e `/rejeitar` | Decisão com nota (obrigatória para rejeitar) |
| `GET/POST/PUT/DELETE /api/ia/avaliacoes-de-agentes` | Avaliações |
| `POST /api/ia/avaliacoes-de-agentes/{id}/executar` | Roda e grava o resultado |

## Limites

- A qualidade das propostas depende do modelo local. Os testes cobrem o caminho de governança com um servidor que imita o Ollama e com a regra sem modelo. Nenhum modelo real foi avaliado com essas verificações.
- A IA não aprova nada e não tem ferramenta de escrita direta. Uma ferramenta nova que escreva dados precisa passar por `propor_acao`.
- Avaliações conferem comportamento observável (ferramentas, leituras, texto). Elas não medem se a resposta está certa no mérito.
