# Prontidão institucional

[Conheça as cinco telas](https://mirante-gilt.vercel.app/defesa/prontidao/) · [Exporte o exemplo](../site/defesa/prontidao/mirante-continuidade.json) · [Leia o relatório corrigido](../site/defesa/prontidao/mirante-relatorio-continuidade.txt)

Uma sala reúne a posição de serviços essenciais em um projeto. Cada **corte** preserva os dados disponíveis naquele instante. A equipe pode registrar o que observou, contestar uma medição, conferir as conclusões e documentar o parecer humano. A demonstração pública contém capturas e arquivos fictícios. A instalação local executa os fluxos e controla o acesso.

![Quadro de prontidão com quatro serviços de uma rede hospitalar fictícia](../site/defesa/prontidao/mirante-prontidao.png)

## Abrir a instalação

Siga o [início rápido](../README.md#início-rápido-podman-ou-docker). A partir de uma instalação atualizada, abra **Defesa → Prontidão institucional** em `/defesa/prontidao`. Para o modo individual basta a plataforma básica. Para testar revisão entre contas, habilite o perfil de autenticação e conceda a duas contas de analista acesso de edição ao mesmo projeto. A administração de membros fica em Governança. O perfil de IA é opcional.

| Área | Rota | O que é possível conferir |
| --- | --- | --- |
| Defesa | `/defesa/prontidao` | Demanda e capacidade, histórico, participação, comentários e condução da sala |
| Núcleo | `/nucleo/continuidade` | Serviços, fontes, medições e relações com comentários, relatórios e pareceres |
| IA | `/ia/relatorios` | Conclusões estruturadas, avaliação por regra, proposta opcional do Ollama, revisão e exportação |

A sala exibe as três opções no topo. Compartilhe o endereço com outro membro da mesma instalação. Os parâmetros `project` e `sala` selecionam a sala. `corte` fixa uma posição, inclusive para rever o histórico. Use **Acompanhar o corte atual** para seguir os próximos informes. A aplicação consulta a versão no servidor a cada 2,5 segundos enquanto a sala está aberta. O quadro de entrada verifica novas salas a cada sete segundos.

## Acompanhamento de unidades do projeto

1. Em **Núcleo → Soluções setoriais**, cadastre uma unidade com capacidade e demanda agregadas. Use **Acompanhar na Defesa** ou selecione de uma a doze unidades em **Abrir acompanhamento**. Unidades marcadas como fictícias pelo modelo de solução são excluídas. A origem de dados digitados pelo usuário deve ser conferida por quem abriu o projeto.
2. Selecione um serviço. A ficha informa horário, versão e unidade de medida. Uma unidade pausada tem capacidade efetiva zero. Uma medição incompleta tem falta desconhecida. A evolução compara o mesmo serviço ao longo dos cortes. Os números de serviços com unidades diferentes não são somados.
3. Use **Preparar ação com esta evidência** para abrir o plano de ação do Núcleo. Escolha um responsável, prazo e resultado esperado. É necessário registrar a ação explicitamente. O Núcleo rejeita evidência de uma versão desatualizada.
4. Confirme uma nova medição em Soluções. A coordenação da sala usa **Atualizar medições** para criar outro corte. O sistema exige mudança de versão em pelo menos uma unidade e preserva os cortes anteriores. As mensagens são sincronizadas automaticamente, a incorporação dos dados é manual.

## Exercícios com instrutor

O cenário **Saúde militar** acompanha a indisponibilidade de prontuários em três hospitais fictícios. **Indústria estratégica** acompanha a continuidade de processos contratuais, auditoria, certificação e pagamentos em cinco dias simulados. Ambos têm quatro informes. A sala não cria unidades ou ações reais nesses modos.

1. A primeira pessoa escolhe um roteiro e usa **Iniciar exercício**. Outra abre a mesma sala no mesmo projeto. Cada analista pode confirmar leitura uma vez por corte e comentar a ficha selecionada. A lista de participantes que confirmaram fica no diário.
2. No primeiro corte de saúde, abra C1.1. São 104 solicitações e capacidade para 80. Verifique no Núcleo a origem do número. O arquivo clínico está sem demanda informada. Essa ausência não significa que a fila está vazia.
3. Em **IA → Relatórios**, use **Usar dados do corte**. Substitua 24 por zero em C1.1 e clique em **Avaliar agora**. O resultado esperado é 75%. Corrija e repita para chegar a 100%. Registre o relatório e peça o parecer de outra conta. Uma devolução permanece no histórico. Envie uma nova versão em outro registro.
4. O instrutor pode pausar a sessão, retomar, liberar o próximo informe ou encerrar. Registre as contribuições antes de avançar. Rascunhos pendentes ficam apenas no formulário aberto. Só o corte atual aceita escrita. O encerramento bloqueia inclusive pareceres pendentes e habilita a revisão consolidada no quadro.
5. Às 18h, o arquivo ainda tem 270 prontuários para uma capacidade de 245. Verifique por que três serviços cobertos não bastam para afirmar a recuperação de toda a rede.

O servidor só entrega os informes já liberados. Os roteiros fazem parte do código aberto. A progressão organiza um exercício, sem garantir sigilo do material de avaliação.

## Como a avaliação funciona

O servidor recebe uma conclusão por serviço, com referência da medição, situação e falta declarada. Calcula a falta como o maior valor entre zero e demanda menos capacidade efetiva. Se faltar um dos valores, a situação é **Sem dado** e a quantidade deve ficar nula. Identificadores estranhos ao corte e serviços repetidos são rejeitados.

A regra `continuidade/v1` calcula a porcentagem inteira de serviços consistentes entre todos os serviços do corte. Cada omissão, referência errada, situação incompatível ou falta divergente invalida aquele serviço. O servidor refaz a avaliação ao registrar. A nota verifica consistência interna e não certifica a realidade da fonte, qualidade de texto livre ou prontidão de uma organização. Um relatório com divergência pode ser registrado para discussão e devolvido. O aceite exige 100% e uma ação humana.

**Propor com Ollama** envia ao modelo configurado os códigos, referências, capacidades e demandas do corte, sem nomes, comentários ou títulos. Os valores agregados ainda podem ser sensíveis. Confira o destino configurado antes de habilitar esse uso. A resposta deve seguir o formato estruturado. A proposta recebe a mesma avaliação, pode ser corrigida e não gera parecer nem registro automático. **Usar dados do corte** preenche pelo cálculo local e dispensa o modelo.

## Dados, autoria e limites

- A ontologia da sala é uma projeção privada por projeto. Os serviços mantêm identidade estável. As medições são específicas do corte. Os vínculos são tipados e navegam nas duas direções. O catálogo público não recebe dados da sala.
- O servidor serializa os acréscimos no diário e rejeita controles de coordenação com versão vencida. A colaboração reúne mensagens, confirmações e versões de relatórios. Não há editor de texto compartilhado caractere a caractere.
- A conta criadora conduz a sessão. Analistas do projeto podem contribuir. Leitores só consultam e exportam. A conta de automação não participa. Com login, a revisão exige outra conta. Sem login todos aparecem como `local` e o parecer é individual.
- A API fica em `/api/projects/{project_id}/readiness`. Os limites por sala são 32 cortes de acompanhamento, 64 relatórios e 400 eventos antes do bloqueio de contribuições comuns. A coordenação ainda pode encerrar.
- O TXT preserva a comparação e o parecer existente no momento da exportação. O JSON inclui todos os cortes liberados, as relações, os nomes de usuário e os comentários. Não redistribua arquivos internos sem autorização. Os arquivos não têm assinatura digital nem reimportação automática.
- Versão alfa para dados agregados. Não inclua prontuários individuais, informações classificadas ou cadastros pessoais. Não houve homologação institucional, validação de campo ou teste de carga em escala de produção.

## Verificação

`make test-backend` cobre permissões, concorrência, preservação das medições, pontuação e respostas simuladas do modelo. `make test-ui` executa o fluxo entre duas janelas no Chromium, do comentário até a revisão e a abertura do corte seguinte.
