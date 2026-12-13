# LGPD e segurança da informação

O Mirante cruza empresas, contratos, sanções e candidaturas. Algumas dessas fontes oficiais trazem pessoas físicas, como sócios, sancionados, candidatos e doadores de campanha. Este guia explica o que entra, como o acesso é controlado e o que o órgão que opera a instalação ainda precisa fazer.

O Mirante não substitui a análise jurídica do órgão. Quem decide o tratamento é o controlador (LGPD, art. 5º, VI), com apoio do encarregado (art. 41).

## O que entra e o que fica de fora

| Fonte | Pessoas físicas | Como entram |
| --- | --- | --- |
| Receita Federal (BrasilAPI ou arquivos abertos do CNPJ) | Sócios de empresas já presentes no grafo | Nome, CPF mascarado como a Receita publica (`***123456**`), qualificação, data de entrada e faixa etária. Endereço, telefone e e-mail dos estabelecimentos não entram no lake. |
| CEIS e CNEP (Portal da Transparência) | Pessoas sancionadas | Nome, documento mascarado, sanção, órgão e período. |
| TSE (arquivos abertos) | Candidatos e doadores de campanha | Nome, CPF mascarado na entrada, cargo, partido, UF e valores declarados. O CPF completo do arquivo não é gravado. |
| PNCP | Fornecedor pessoa física | CPF mascarado e nome. |

Toda pessoa física recebe a marcação `DADOS_PESSOAIS`. O CPF mascarado sozinho não identifica ninguém. Por isso, o identificador é o par CPF mascarado e nome normalizado, e a resolução de duplicatas passa por decisão humana registrada.

As fontes públicas não trazem dados de saúde, biometria, origem racial, religião ou orientação sexual (art. 11). A marcação `DADOS_SENSIVEIS` existe para dados do próprio órgão que precisem dela.

A exceção é o produto [Saúde](hospitais.md). Ele recebe do prontuário do hospital cliente os pacientes internados ou em atendimento, sob a marcação `DADOS_SAUDE`. O hospital é o controlador e o Mirante trata os dados em nome dele.

## Marcações

As marcações seguem a Lei de Acesso à Informação (Lei 12.527/2011) e a LGPD. Uma pessoa só vê um objeto se tiver todas as marcações dele.

| Marcação | Tipo | Exige finalidade |
| --- | --- | --- |
| Ostensivo | Classificação, nível 0 | não |
| Reservado | Classificação, nível 1 (LAI, art. 24, até 5 anos) | não |
| Secreto | Classificação, nível 2 (até 15 anos) | não |
| Ultrassecreto | Classificação, nível 3 (até 25 anos) | não |
| Dados pessoais | Controle (LGPD, art. 5º, I) | sim |
| Dados pessoais sensíveis | Controle (LGPD, art. 11) | sim |
| Sigilo fiscal | Controle (CTN, art. 198) | sim |
| Investigação | Controle | sim |
| Defesa | Controle | não |
| Dados de saúde | Controle (LGPD, art. 11, e sigilo profissional) | sim |

A marcação no Mirante não classifica um documento. A classificação continua sendo ato da autoridade competente (LAI, art. 27). A marcação reproduz no sistema a decisão já tomada.

Quem não tem habilitação recebe "não encontrado", como se o objeto não existisse. Isso evita revelar que há algo sigiloso sobre uma empresa ou pessoa. Uma propriedade com marcação própria some para quem não tem a habilitação e aparece como "[protegido]" para quem a tem, mas ainda não registrou a finalidade.

## Habilitações

Em **Infra → Privacidade e acesso** (`/infra/privacidade`), um administrador concede ou revoga uma marcação para uma conta. Cada concessão exige uma justificativa de pelo menos 10 caracteres, como um ato, uma portaria ou uma função. Com Keycloak, as habilitações também podem vir de papéis do realm chamados `habilitacao:<MARCAÇÃO>`, por exemplo `habilitacao:SIGILO_FISCAL`.

A conta local, sem login, vê tudo. Use esse modo só em demonstração ou numa máquina isolada.

## Finalidade e base legal

Abrir um dado marcado como pessoal, sensível, fiscal ou de investigação exige um registro de finalidade (checkpoint). O Mirante pede isso na hora, numa janela, e depois repete a consulta.

1. Escolha a finalidade: política pública, controle de contratações, investigação, segurança pública, defesa nacional, defesa civil, tutela da saúde, processo judicial ou atendimento ao titular.
2. Escolha a base legal: LGPD, art. 7º, II, III, VI ou VII; art. 7º, §§ 3º e 4º; art. 11, II, a, e ou f; art. 23; ou art. 4º, III.
3. Escreva a justificativa, com pelo menos 20 caracteres. Informe o processo, ofício ou protocolo, se houver.
4. Escolha a validade, de 1 a 12 horas. Encerre antes, se terminar.

O servidor recusa combinações incoerentes:

- A exceção do art. 4º, III, vale só para segurança pública, defesa nacional e investigação. Essas três finalidades exigem essa base.
- Dados sensíveis aceitam apenas as hipóteses do art. 11, II (alíneas a, e e f), ou a exceção do art. 4º, III. As bases do art. 7º não valem para dado sensível.
- Dados de saúde (`DADOS_SAUDE`) aceitam só as finalidades de tutela da saúde, processo e atendimento ao titular, e só as bases do art. 11, II, a, e ou f. A janela mostra apenas essas opções.

## Registro de acessos

Cada leitura de um objeto com dado pessoal grava quem leu, quando, a ação (ler, listar, relatório) e a finalidade registrada. Listas também ficam registradas, porque mostram nomes. Sem finalidade ativa, a lista mostra "Dados pessoais protegidos" no lugar do nome.

O registro atende o art. 37 (registro das operações) e permite responder ao titular. Só administradores consultam o registro completo.

## Atendimento ao titular

O art. 18 garante ao titular confirmação, acesso e correção. O art. 19 manda responder em formato simplificado de imediato ou de forma completa em até 15 dias.

1. Em **Infra → Privacidade e acesso**, procure a pessoa em **Atendimento ao titular**. Também é possível abrir a ficha em **Atlas → Investigação** e usar **Relatório do titular**.
2. Registre a finalidade "Atendimento a pedido do titular" quando a janela pedir.
3. Baixe o JSON. Ele traz os dados, as fontes, os identificadores, os vínculos e os acessos com data, ação, finalidade e base legal.

O relatório omite os nomes de quem acessou. O registro interno guarda esses nomes, e o órgão decide como fornecê-los.

## Retenção

Políticas de retenção anonimizam ou excluem registros depois de um prazo:

- **Entidades**: por tipo e marcação. Anonimizar troca o nome por um pseudônimo e mantém apenas UF e município.
- **Registro de acessos**: exclui entradas antigas.
- **Trilhas**: exclui pontos de posição antigos.

Crie e aplique as políticas em **Privacidade e acesso**. Cada aplicação guarda data e resultado. Lembre que os arquivos brutos no lake têm prazo próprio. Use **Apagar linhas** no dataset para remover fisicamente as linhas de uma pessoa.

## Relatório de impacto (RIPD)

A ANPD pode exigir um relatório de impacto (art. 38). O relatório descreve os dados, a forma de coleta, as medidas de segurança e a mitigação de riscos. Use este roteiro como ponto de partida:

1. **Tratamento.** Finalidade do órgão, fontes ativadas (tabela acima), tipos de objeto e volume aproximado.
2. **Base legal.** Bases usadas em cada finalidade e a norma que atribui a competência ao órgão (art. 23).
3. **Necessidade.** Por que o CPF mascarado e o nome bastam. Campos descartados na coleta (endereço, telefone, e-mail).
4. **Medidas.** Marcações, habilitações nominais, finalidade com prazo, registro de acessos, retenção, autenticação pelo Keycloak e cópias cifradas. Veja também [Segurança e governança](seguranca.md).
5. **Riscos.** Homônimos (o CPF mascarado não é único), uso fora da finalidade, vazamento de exportações e decisões automatizadas.
6. **Mitigação.** Resolução de entidades só com decisão humana e reversível. Alertas de compras são sinais para análise, não conclusões. Exportações de dossiê ficam no registro.
7. **Revisão.** Data da próxima revisão e responsável.

## O que o Mirante não faz

- Não coleta dados pessoais de redes sociais, telefonia, localização de celulares ou bases que não sejam públicas por lei.
- Não identifica pessoas por imagem.
- Não toma decisões sobre pessoas. Sinais de alerta em compras indicam onde olhar.
- Não substitui o registro do órgão no inventário de dados pessoais nem a indicação do encarregado.
