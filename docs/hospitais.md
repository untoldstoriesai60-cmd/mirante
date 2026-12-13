# Saúde: operação hospitalar

O produto Saúde mostra, em tempo quase real, o hospital: os leitos ocupados, quem espera leito, quem pode ter alta, as salas cirúrgicas, a escala de enfermagem e a situação da rede regional. A ocupação vem do prontuário. O Mirante não substitui o prontuário: ele lê o que o prontuário registra, sugere decisões, registra o que a equipe decidiu e confere se a decisão chegou ao prontuário.

A pesquisa que embasou o produto, com fontes, está em [pesquisa-hospitais.md](pesquisa-hospitais.md).

## Telas

| Tela | Endereço | Para que serve |
| --- | --- | --- |
| Central de capacidade | `/saude` | Ocupação por unidade, previsão de leitos para 24 h, superlotação do PS (NEDOCS) e alertas com atalho para a tela certa |
| Mapa de leitos | `/saude/leitos` | Cada leito com o paciente, os dias de internação, a alta prevista e as pendências. Higienização, bloqueio e reserva são operados aqui |
| Alocação e regulação | `/saude/alocacao` | Quem espera leito no PS, na recuperação pós-anestésica e na fila da central de regulação. O Mirante sugere leitos e explica cada sugestão |
| Altas | `/saude/altas` | Pacientes aptos ou com alta prevista, pendências por equipe, sala de alta e destino |
| Centro cirúrgico | `/saude/cirurgias` | Agenda das salas com a revisão 6-4-2 e fila de cirurgia eletiva com prazos por prioridade |
| Escala de enfermagem | `/saude/escala` | Profissionais escalados por turno comparados com o dimensionamento do Cofen e sugestões de remanejamento |
| Integração e conciliação | `/saude/integracao` | Mensagens recebidas do prontuário, decisões ainda não confirmadas e teste da integração HL7 |
| Rede de saúde | `/saude/rede` | Boletins agregados de cada hospital da rede, sem dados de paciente |

O botão **Simular 1 hora** só aparece no hospital de demonstração. Ele avança o relógio do hospital sintético: chegam pacientes, saem altas e leitos são limpos.

## Como começar

1. Ligue o produto Saúde na instalação. As edições `saude_publica` e `hospitais` já o incluem. A edição `completa` também. Veja [comercial.md](comercial.md).
2. Dê à equipe a habilitação `DADOS_SAUDE`. Sem ela, a API devolve 403 em todas as rotas do produto.
3. Abra `/saude` e escolha **Criar hospital de demonstração**, ou cadastre a estrutura real em `PUT /api/hospital/estrutura`: unidades, leitos, quartos, sexo do quarto, isolamento e tipo de leito.
4. Ligue o prontuário. Veja a seção a seguir.

O hospital de demonstração (`DEMO-0001`) tem oito unidades e 118 leitos, um histórico de 28 dias, cerca de 480 casos cirúrgicos, a escala da semana e três hospitais vizinhos. Todos os nomes são inventados e aparecem marcados como **[DEMONSTRAÇÃO]**.

## Integração com o prontuário

O prontuário (ou o motor de integração do hospital, como Mirth/NextGen Connect, Rhapsody ou InterSystems) envia ao Mirante os eventos de admissão, transferência e alta.

**HL7 v2 ADT**: `POST /api/hospital/hl7?hospital=<código>`, com o corpo em texto. Aceita uma ou várias mensagens, com ou sem moldura MLLP. A resposta traz um ACK por mensagem: `AA` quando aplicada, `AE` quando a mensagem é válida mas não pôde ser aplicada e `AR` quando está malformada.

| Evento | Efeito |
| --- | --- |
| A04 | Paciente registrado no PS |
| A14 | Pedido de internação: paciente passa a aguardar leito |
| A05 | Pré-internação (cirurgia eletiva) |
| A01 | Internação no leito informado em PV1-3. Sem leito, vira A14 |
| A02 | Transferência interna |
| A03 | Alta: o leito vai para higienização |
| A08 | Atualização de dados |
| A11, A12, A13, A27 | Cancelamentos de internação, transferência, alta e pedido |
| A20 | Situação do leito (livre, higienização, bloqueado) |

**FHIR R4**: `POST /api/hospital/fhir` com um `Bundle` que traga `Encounter`, `Patient` e `Location`. A situação do `Encounter` vira o evento correspondente (`planned` → A14, `arrived` → A04, `in-progress` → A01, `finished` → A03). A RNDS usa FHIR R4, então o mesmo formato serve para hospitais que já publicam na rede nacional.

Para automação, use o token de automação da instalação (`MIRANTE_AUTOMATION_TOKEN`) no cabeçalho `X-Mirante-Token`. A tela de integração tem um testador que envia uma mensagem A04 de exemplo.

### Modos de operação

- **Integrado** (prontuário ligado). O prontuário é a fonte da verdade. Reservas de leito, agendamentos cirúrgicos, validações da fila e decisões da regulação ficam **pendentes** até o prontuário registrar o mesmo fato. Se o prontuário registrar outra coisa, ou se passarem `MIRANTE_SAUDE_CONCILIACAO_HORAS` horas (padrão: 6) sem confirmação, a ação vira **divergente** e aparece na tela de integração. A equipe confere e confirma ou descarta com uma nota.
- **Manual** (sem prontuário). A equipe registra internações, transferências e altas no próprio Mirante (`POST /api/hospital/movimentacoes`). Esses registros não ficam pendentes. Só as decisões que dependem de outro sistema, como a resposta à central de regulação, continuam aguardando confirmação.

Esse registro de mudanças foi copiado do modelo dos produtos do NHS: o Mirante nunca grava no prontuário. Ele guarda a mudança pedida e confere, pelo feed do prontuário, se ela foi aplicada.

## Regras usadas

### Alocação de leito

O Mirante só sugere leitos livres ou em higienização que passam nestas regras:

- o tipo de unidade é o pedido (enfermaria, pediatria, semi-intensiva, UTI);
- menor de 18 anos não vai para enfermaria de adulto, e adulto não vai para a pediatria;
- quarto de enfermaria ocupado por paciente do outro sexo fica bloqueado;
- paciente em isolamento só vai para leito de isolamento.

Entre os leitos que passam, a pontuação favorece leito já livre, unidade da especialidade do paciente, quarto com paciente do mesmo sexo e unidade menos cheia. Ela penaliza o uso de leito de isolamento sem necessidade.

Alocar fora das regras exige marcar a opção de forçar e escrever uma justificativa de pelo menos 15 caracteres. A justificativa fica no histórico do paciente e no registro de ações.

### Previsão de 24 horas

Por tipo de leito:

- **oferta** = leitos livres + leitos em higienização + 85% das altas com o paciente apto + 50% das altas previstas para o dia;
- **demanda** = pacientes aguardando + pré-internações + cirurgias agendadas que pedem o leito + internações não eletivas esperadas, calculadas pela média dos últimos 28 dias.

A tela mostra cada termo da conta. Não há modelo opaco.

### Superlotação do PS (NEDOCS)

Usa a fórmula publicada por Weiss e colaboradores (2004), adotada pelo programa Lean nas Emergências do Ministério da Saúde, com teto de 200. As faixas vão de 1 (não superlotado) a 6 (perigosamente superlotado). Ventiladores no PS e o tempo de espera do último paciente vêm dos parâmetros do hospital. O restante vem do censo.

### Permanência no PS

A Resolução CFM nº 2.077/2014, art. 14, fixa em 24 horas o tempo máximo de permanência no serviço de urgência e emergência. Acima disso, o paciente aparece em vermelho na alocação e gera alerta na central.

### Dimensionamento de enfermagem

Segue o Parecer Normativo Cofen nº 1/2024, que substituiu a Resolução Cofen nº 543/2017:

| Nível de cuidado | Horas por paciente em 24 h | Enfermeiros na equipe |
| --- | --- | --- |
| Mínimo | 4 | 33% |
| Intermediário | 6 | 33% |
| Alta dependência | 10 | 36% |
| Semi-intensivo | 10 | 42% |
| Intensivo | 18 | 52% |

A equipe por turno é calculada com a constante de Marinho, KM = 7 / jornada semanal × (1 + 15% de índice de segurança técnica). O nível de cuidado de cada paciente vem do plano de alta (classificação de Fugulin ou equivalente). PS e recuperação pós-anestésica ficam fora desse sistema: usam a equipe fixa definida pelo hospital.

As sugestões de remanejamento só tiram profissionais de unidades com sobra. Unidades críticas (UTI e semi-intensiva) só recebem profissionais que trabalham em unidades críticas.

### Centro cirúrgico (6-4-2)

A revisão 6-4-2 olha as salas com seis, quatro e duas semanas de antecedência. O Mirante sinaliza salas abaixo destas metas de ocupação:

| Antecedência | Meta |
| --- | --- |
| até 2 semanas | 85% |
| até 4 semanas | 70% |
| até 6 semanas | 50% |

Para o tempo livre de uma sala, o Mirante sugere casos da fila. A ordem é: prioridade, proporção do prazo já consumida e data de entrada na fila. Só entram casos com pré-operatório apto e da especialidade da sala, respeitando o intervalo entre cirurgias. Os prazos padrão por prioridade são 30, 90, 180 e 365 dias. Casos sem contato há mais de 90 dias aparecem para validação. Também há alerta quando as cirurgias que pedem UTI num dia passam dos leitos de UTI livres.

Todos os parâmetros ficam na estrutura do hospital (`GET /api/hospital/estrutura`) e podem ser ajustados pelo administrador.

## Proteção dos dados

Dado de saúde é dado sensível (LGPD, art. 5º, II). O produto segue estas regras:

- **Habilitação**: só quem tem a marcação `DADOS_SAUDE` abre o produto.
- **Finalidade e base legal**: as telas com pacientes pedem um checkpoint. A finalidade pode ser tutela da saúde, processo ou atendimento ao titular. A base legal pode ser o art. 11, II, a (obrigação legal), e (proteção da vida) ou f (tutela da saúde). As bases do art. 7º não valem para dado sensível.
- **Registro de acessos**: cada tela com pacientes entra no registro de acesso a dados pessoais, uma vez a cada 15 minutos por tela. Ver o nome de um paciente exige um motivo e é sempre registrado.
- **Minimização**: as telas mostram iniciais, sexo e idade. O nome fica cifrado no banco. O identificador do paciente (prontuário, CNS ou CPF, conforme o PID-3) vira pseudônimo com HMAC. O número do atendimento fica guardado para conciliar com o prontuário. A chave vem de `MIRANTE_SAUDE_CHAVE`; sem ela, o Mirante gera uma chave no banco, o que só serve para teste.
- **Titular**: `POST /api/hospital/titular` (administrador) devolve o que o Mirante guarda sobre um identificador, para atender pedidos do art. 18 da LGPD.
- **Retenção**: `POST /api/hospital/retencao` (administrador) apaga nome e iniciais de atendimentos encerrados há mais de N dias. O prontuário continua sendo o registro clínico.
- **Rede**: o boletim enviado à rede só tem contagens. Contagens de pacientes aguardando menores que 5 aparecem como `<5`. O servidor recusa boletins com campos de paciente.

Veja também [lgpd.md](lgpd.md).

## O que o produto não faz

- **Não gera alerta clínico.** Um detector de sepse ou de piora clínica, como o Sepsis Hub de Tampa, seria software como dispositivo médico (Anvisa, RDC nº 657/2022) e exigiria regularização e validação clínica. Fica fora deste produto.
- **Não faz faturamento.** O ciclo de receita (glosas, recursos ao convênio) é outro pilar da oferta da Palantir. Não foi implementado.
- **Não decide sozinho.** Toda sugestão de leito, caso cirúrgico ou remanejamento passa por uma pessoa, e a decisão fica registrada com o nome de quem decidiu.

## API

| Método e rota | O que faz |
| --- | --- |
| `GET /api/hospital/hospitais` | Hospitais, unidades e catálogos |
| `POST /api/hospital/demo` | Cria (ou recria) o hospital de demonstração |
| `GET` e `PUT /api/hospital/estrutura` | Unidades, leitos e parâmetros |
| `GET /api/hospital/central` | Indicadores, capacidade, alertas |
| `GET /api/hospital/previsao` | Previsão de 24 h com o método |
| `GET /api/hospital/nedocs` | Escore NEDOCS e suas parcelas |
| `GET /api/hospital/leitos` | Mapa de leitos (pede checkpoint) |
| `POST /api/hospital/leitos/{id}/operacao` | Liberar, higienizar, bloquear, desbloquear |
| `GET /api/hospital/aguardando` | Pacientes e pedidos à espera de leito (pede checkpoint) |
| `GET /api/hospital/sugestoes` | Leitos sugeridos para um paciente ou pedido |
| `POST /api/hospital/reservar` e `/cancelar-reserva` | Reserva de leito |
| `POST /api/hospital/solicitacoes` | Pedido da central de regulação |
| `POST /api/hospital/solicitacoes/{id}/decidir` e `/chegada` | Resposta e chegada do paciente regulado |
| `POST /api/hospital/movimentacoes` | Registro manual de internação, transferência ou alta |
| `GET` e `PATCH /api/hospital/internacoes/{id}` | Detalhe e plano de alta |
| `POST /api/hospital/internacoes/{id}/identificacao` | Mostra o nome, com motivo registrado |
| `POST /api/hospital/internacoes/{id}/pendencias` e `PATCH /pendencias/{id}` | Pendências da alta |
| `GET /api/hospital/altas` | Painel de altas |
| `GET /api/hospital/cirurgias/fila` e `/salas` | Fila e agenda cirúrgica |
| `POST /api/hospital/cirurgias/salas/{id}/agendar` | Agenda casos numa sala |
| `POST /api/hospital/cirurgias/casos/{id}/validar` e `/desmarcar` | Validação e desmarcação |
| `GET /api/hospital/escala` e `/escala/plantao` | Escala da semana e do turno |
| `POST /api/hospital/escala/{id}/remanejar` e `/falta` | Remanejamento e falta |
| `POST /api/hospital/hl7` e `/fhir` | Entrada do prontuário |
| `GET /api/hospital/eventos` e `/acoes` | Mensagens recebidas e decisões registradas |
| `POST /api/hospital/acoes/{id}/conferir` | Confirma ou descarta uma divergência |
| `GET /api/saude-rede` | Boletins da rede |
| `GET /api/saude-rede/boletim` | Boletim agregado deste hospital |
| `POST /api/saude-rede/publicar` e `/boletins` | Publica ou recebe boletins |
