# Pesquisa: como a Palantir opera hospitais

Esta pesquisa desmonta a oferta da Palantir para hospitais a partir de fontes públicas: o que ela vende, como as peças se encaixam e o que se sabe dos resultados. Ela serviu de base para o produto [Saúde](hospitais.md). As páginas foram lidas em 13/12/2026.

**Limite da pesquisa.** A Palantir não publica a documentação dos produtos de saúde nem telas completas. A reconstrução usa três tipos de fonte:

1. as páginas da Palantir e dos hospitais clientes, que são material de divulgação;
2. os relatórios de impacto à proteção de dados (DPIA) que o NHS England publicou para os produtos da sua plataforma federada, que descrevem módulos, fluxos de dados e controles com detalhe técnico;
3. críticas de organizações independentes, que também têm posição tomada.

Os números de resultado citados aqui são declarados pela Palantir, pelos hospitais ou pelo NHS. Não foi encontrada avaliação independente revisada por pares da plataforma inteira.

## O que a Palantir vende

A página [Palantir for Hospitals](https://www.palantir.com/offerings/palantir-for-hospitals/) chama o produto de "sistema operacional com IA para hospitais" e o divide em três pilares:

| Pilar | Descrição da Palantir | Resultados declarados |
| --- | --- | --- |
| Gestão de capacidade | "Fonte única de verdade" do fluxo de pacientes, com fluxos de trabalho próprios | Tampa General: espera na recuperação pós-anestésica 28% menor, tempo para alocar paciente 83% menor. Cleveland Clinic: +7,6% de transferências recebidas, 38 min a menos de espera no PS por internação. Nebraska Medicine: +2000% de uso da sala de alta |
| Ciclo de receita | Encontrar reembolso incorreto a partir das notas clínicas e do prontuário e fechar o ciclo com a operadora | Mount Sinai: cartas sobre negativas de cobertura de 45–60 min para 8 min. Nebraska Medicine: revisão de recurso de 15 para 3 min |
| Escala e dimensionamento | Escala de enfermagem e de salas cirúrgicas, do planejamento ao dia | HCA: 30 mil usuários, 90% menos trabalho administrativo na escala. Cleveland Clinic: 40% menos tempo ocioso de sala em ortopedia. Tampa General: +30% de cumprimento da relação enfermeiro/paciente |

Clientes citados na página: Mount Sinai, Tampa General, HCA Healthcare e Cleveland Clinic. Há também a [Nebraska Medicine](https://www.businesswire.com/news/home/20240917343520/en/Nebraska-Medicine-and-Palantir-Announce-Pioneering-Partnership-to-Use-AI-Technology-to-Advance-Healthcare), anunciada em 2024.

No Reino Unido, a Palantir lidera o consórcio que opera a [plataforma federada de dados do NHS](https://www.palantir.com/uk/healthcare/) (NHS FDP), com Accenture, PwC, Carnall Farrar e NECS. O contrato foi assinado em 22/11/2023, segundo o [relatório ao conselho do NHS England](https://www.england.nhs.uk/long-read/federated-data-platform-update). A tecnologia de proteção de privacidade (PET) foi contratada à parte, com a IQVIA.

## Como as peças se encaixam

### 1. Dados: o prontuário é a fonte

Em Tampa, a Palantir integra "escalas de enfermagem, censo de pacientes, agendas cirúrgicas e mais" na ontologia do Foundry e constrói sobre ela aplicações e modelos preditivos ([estudo de impacto](https://www.palantir.com/impact/tampa-general-hospital/)). A página [Federal Health](https://www.palantir.com/offerings/federal-health/) cita interoperabilidade com HL7, FHIR e OMOP e com as terminologias LOINC e SNOMED.

Os DPIAs do NHS mostram o mesmo desenho. O produto de alta [OPTICA](https://www.england.nhs.uk/wp-content/uploads/2025/06/fdp-dia-optica-acute.pdf) recebe dois fluxos:

- o sistema de administração de pacientes ou o prontuário eletrônico (PAS/EPR);
- o laboratório.

Os dois se ligam pelo número do NHS. Um conector lê os sistemas de origem direto ou fica dentro da rede do hospital e envia os dados por HTTPS de saída. O [Inpatient Care Coordination Solution](https://www.england.nhs.uk/wp-content/uploads/2025/06/fdp-dpia-inpatient-css.pdf) recebe dados "quase em tempo real" do prontuário. Ele também cruza a escala de trabalho, as férias e a situação do pré-operatório.

### 2. Ontologia: os objetos do hospital

Os objetos que aparecem nas páginas e nos DPIAs são:

- paciente e internação, com a lista de quem está no hospital;
- leito e unidade;
- pendência de alta, com responsável de qualquer organização;
- caso na fila cirúrgica, com prioridade e prazo;
- sessão de sala cirúrgica;
- turno e profissional;
- ação registrada.

Sobre eles ficam as aplicações.

### 3. Aplicações: "Tiles" e painéis por função

A central de coordenação de Tampa ([TGH Care Coordination Center](https://www.tgh.org/about-tgh/care-coordination-center)) usa "mais de 20 aplicações de IA", chamadas de *Tiles*:

- Patient Manager: situação e necessidades de cada paciente;
- Capacity Snapshot: leitos disponíveis ao vivo;
- Discharge Barriers: obstáculos à alta;
- Imaging Expediter: fila de exames de imagem;
- Surgical Tube Map: fluxo do centro cirúrgico.

Funcionam junto com um "gêmeo digital do fluxo de pacientes". A central, antes chamada CareComm, é operada em parceria com a GE HealthCare e usa a plataforma da Palantir. O hospital declara US$ 40 milhões de economia, 20 mil diárias evitadas, 25% menos desvio de ambulâncias e o equivalente a 30 leitos a mais.

Na Cleveland Clinic, o módulo **Hospital 360** mostra a ocupação atual e a demanda projetada de leitos para planejar enfermagem e leitos. Na escala, a previsão de demanda por unidade é comparada com a escala de seis semanas, para equilibrar antes do plantão e reduzir os remanejamentos de última hora ([estudo de impacto](https://www.palantir.com/impact/cleveland-clinic/)).

### 4. Ações: a decisão volta ao sistema de origem

O detalhe mais útil vem do DPIA do Inpatient CCS. No módulo de alertas da fila eletiva, as correções feitas pela equipe "são gravadas num registro de mudanças (*Change Log*) para a equipe de qualidade de dados revisar e aplicar no prontuário". Depois, o produto "verifica se as mudanças pedidas foram aplicadas, usando o feed dos sistemas de origem".

Ou seja, a plataforma não escreve no prontuário. Ela registra a decisão e confere se ela aconteceu.

O mesmo DPIA descreve:

- **Agendamento cirúrgico assistido.** Sugere casos para preencher o tempo livre das salas a partir de uma fila ordenada por regras definidas pelo hospital. "Todas as sugestões exigem revisão das equipes clínica e operacional antes de serem implementadas."
- **Revisão 6-4-2.** As equipes revisam as sessões com seis, quatro e duas semanas de antecedência e pedem mais casos para salas com pouca ocupação. As ações ficam numa aba "Theatre Actions" para acompanhamento e auditoria.

No OPTICA:

- a lista de pacientes internados vem do prontuário e não pode ser editada;
- pacientes que não atendem os "critérios para permanecer internado" ou que têm tarefas de alta entram na lista de acompanhamento de alta;
- equipes do hospital e da assistência social do município criam tarefas para o mesmo paciente, numa lista compartilhada;
- as tarefas não voltam ao prontuário: cada profissional registra no sistema da sua organização;
- a alta segue quatro caminhos, do retorno para casa sem novas necessidades até a instituição de longa permanência.

### 5. Governança

Nos DPIAs:

- o hospital é o controlador, a Palantir é operadora e a NECS é suboperadora. O NHS England não tem acesso aos dados dos produtos locais;
- o acesso combina papéis com controle por finalidade (*purpose-based access control*);
- o responsável pelo ativo de informação aprova cada acesso com base na finalidade;
- o prazo de retenção é definido por cada hospital.

O programa criou um grupo de acompanhamento com organizações de pacientes e o *National Data Guardian*, órgão de supervisão do uso de dados de saúde na Inglaterra. Também publicou, com a Patients Association, um guia do Foundry para pacientes.

## O que dizem os críticos

| Fonte | Afirmação | Observação |
| --- | --- | --- |
| [Foxglove, via Computer Weekly](https://www.computerweekly.com/news/366644346/NHS-trusts-operating-on-fewer-patients-with-Palantir-FDP-warns-Foxglove) | Cerca de 30% dos hospitais ingleses que usam as ferramentas de agenda cirúrgica do FDP fazem menos procedimentos do que antes | A Foxglove faz campanha contra o contrato |
| Health Foundation, citada pelo [City AM](https://www.cityam.com/?p=2446625) | "Nenhuma melhora perceptível" nos atrasos de alta com o OPTICA | O NHS England publica queda de 14,1% a 14,9% nos dias de atraso para internações longas. O City AM é artigo de opinião |
| [AFSC](https://afsc.org/sites/default/files/2026-06/palantir-in-healthcare_final.pdf) (junho de 2026) | Enfermeiros de hospitais clientes dizem que as escalas geradas são insustentáveis e com erros | Relatório de organização de defesa de direitos |
| [The Times](https://www.thetimes.com/uk/healthcare/article/palantir-software-halves-sepsis-deaths-hospital-tampa-bmbk83pdq) (junho de 2026) | O Sepsis Hub de Tampa teria reduzido pela metade as mortes por sepse | Afirmação de resultado clínico, não de operação. Não há estudo publicado citado |

A lição para o Mirante: resultado de operação hospitalar precisa ser medido pelo próprio hospital, com linha de base, antes de virar argumento de venda.

## Do modelo da Palantir ao Mirante

| Palantir | Mirante |
| --- | --- |
| Conectores para o prontuário, HL7 e FHIR | `POST /api/hospital/hl7` (ADT v2, com ACK por mensagem) e `POST /api/hospital/fhir` (Bundle R4, formato da RNDS) |
| Capacity Snapshot e Hospital 360 | Central de capacidade com ocupação por unidade e previsão de 24 h que mostra a conta |
| Patient Manager | Mapa de leitos com paciente, dias internado, alta prevista e pendências |
| Alocação de pacientes (Tampa, -83% de tempo) | Sugestão de leitos com regras explícitas e justificativa obrigatória para sair delas |
| Discharge Barriers e OPTICA | Painel de altas com pendências por equipe, sala de alta e destino |
| Agendamento assistido e 6-4-2 do Inpatient CCS | Centro cirúrgico com metas 6-4-2, sugestão de casos e validação da fila |
| Escala da Cleveland Clinic e da HCA | Escala de enfermagem com o dimensionamento do Cofen e remanejamento sugerido |
| *Change Log* e conferência pelo feed de origem | Ações pendentes até o prontuário confirmar, com divergências na tela de integração |
| Controle por finalidade | Checkpoint com finalidade e base legal da LGPD, registro de acesso e habilitação `DADOS_SAUDE` |
| Florida Capacity System (coliderado por Tampa) | Rede de saúde com boletins agregados e supressão de contagens pequenas |

Ficaram de fora:

- **Ciclo de receita.** O equivalente brasileiro seria o tratamento de glosas no padrão TISS da ANS. É o próximo candidato, mas exige integração com faturamento e convênios.
- **Alertas clínicos**, como o Sepsis Hub. No Brasil, software que apoia decisão clínica sobre um paciente é dispositivo médico (Anvisa, RDC nº 657/2022) e exige regularização e validação clínica.
- **Elegibilidade para internação domiciliar**, como no Mount Sinai. Depende de regras clínicas de cada serviço.
- **Cartas geradas por IA.** O Mirante tem um assistente local, mas não foi ligado ao produto Saúde.

## Contexto brasileiro

- **LGPD.** Dado de saúde é sensível (art. 5º, II). As bases para tratamento estão no art. 11, II. Para hospitais, a principal é a alínea f: "tutela da saúde, exclusivamente, em procedimento realizado por profissionais de saúde, serviços de saúde ou autoridade sanitária". O art. 11, § 4º, veda o uso compartilhado de dados de saúde para obter vantagem econômica, salvo exceções. O § 5º proíbe operadoras de planos de selecionar riscos com dados de saúde ([texto da lei](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm)).
- **Permanência no PS.** A [Resolução CFM nº 2.077/2014](https://sistemas.cfm.org.br/normas/arquivos/resolucoes/BR/2014/2077_2014.pdf), art. 14, fixa 24 horas como limite de permanência no serviço de urgência e emergência.
- **Dimensionamento de enfermagem.** O [Parecer Normativo Cofen nº 1/2024](https://www.cofen.gov.br/parecer-normativo-no-1-2024-cofen/) traz as horas de enfermagem por nível de cuidado e a proporção de enfermeiros. A [Resolução Cofen nº 743/2024](https://www.cofen.gov.br/resolucao-cofen-no-743-de-12-de-marco-de-2024/) revogou a Resolução nº 543/2017.
- **Software como dispositivo médico.** A [RDC Anvisa nº 657/2022](https://www.gov.br/anvisa/pt-br/assuntos/produtosparasaude/temas-em-destaque/arquivos/2024/rdc-657-2022-en.pdf) regula o software com finalidade médica. Resumos jurídicos da norma indicam que software usado só para gestão administrativa ou financeira do serviço de saúde fica fora dessa definição. Confira o texto oficial antes de vender.
- **Interoperabilidade.** A Rede Nacional de Dados em Saúde (RNDS), do programa Conecte SUS ([Portaria GM/MS nº 1.434/2020](https://saude.campinas.sp.gov.br/saude/lista_legislacoes/legis_2020/U_PT-MS-GM-1434-REP_280520.pdf)), usa FHIR R4 ([atualizações técnicas](https://www.gov.br/saude/pt-br/composicao/seidigi/rnds/atualizacoes-tecnicas)).
- **Superlotação do PS.** O escore NEDOCS é usado pelo programa [Lean nas Emergências](https://medicinasa.com.br/lean-nas-emergencias-reduz-superlotacao-em-hospitais-publicos/) do Ministério da Saúde.

## Fontes

Palantir:

- [Palantir for Hospitals](https://www.palantir.com/offerings/palantir-for-hospitals/)
- [Estudo de impacto: Cleveland Clinic](https://www.palantir.com/impact/cleveland-clinic/)
- [Estudo de impacto: Tampa General Hospital](https://www.palantir.com/impact/tampa-general-hospital/)
- [Palantir for Healthcare (Reino Unido)](https://www.palantir.com/uk/healthcare/)
- [Federal Health](https://www.palantir.com/offerings/federal-health/)

Hospitais e NHS:

- [TGH Care Coordination Center](https://www.tgh.org/about-tgh/care-coordination-center)
- [NHS England: atualização sobre a plataforma federada (dez. 2023)](https://www.england.nhs.uk/long-read/federated-data-platform-update)
- [NHS England: perguntas frequentes sobre o FDP](https://www.england.nhs.uk/digitaltechnology/nhs-federated-data-platform/fdp-faqs/)
- [NHS England: estudos de caso do FDP](https://www.england.nhs.uk/digitaltechnology/nhs-federated-data-platform/impact/case-studies/)
- [DPIA do OPTICA Acute](https://www.england.nhs.uk/wp-content/uploads/2025/06/fdp-dia-optica-acute.pdf)
- [DPIA do Inpatient Care Coordination Solution](https://www.england.nhs.uk/wp-content/uploads/2025/06/fdp-dpia-inpatient-css.pdf)

Críticas e imprensa:

- [Computer Weekly sobre a Foxglove](https://www.computerweekly.com/news/366644346/NHS-trusts-operating-on-fewer-patients-with-Palantir-FDP-warns-Foxglove)
- [City AM](https://www.cityam.com/?p=2446625)
- [AFSC: Palantir in Healthcare](https://afsc.org/sites/default/files/2026-06/palantir-in-healthcare_final.pdf)
- [The Times sobre o Sepsis Hub](https://www.thetimes.com/uk/healthcare/article/palantir-software-halves-sepsis-deaths-hospital-tampa-bmbk83pdq)
- [Business Wire: Nebraska Medicine e Palantir](https://www.businesswire.com/news/home/20240917343520/en/Nebraska-Medicine-and-Palantir-Announce-Pioneering-Partnership-to-Use-AI-Technology-to-Advance-Healthcare)
