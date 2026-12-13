# Governo e empresas: como separar e vender

Hoje quem roda o repositório vê os cinco produtos. Este guia mostra como a Palantir separa o lado comercial do lado de governo, o que o Mirante já faz e o que falta decidir para vender.

As informações sobre a Palantir vêm de fontes oficiais, lidas em 13/12/2026: o relatório anual de 2025 (Form 10-K, entregue em 17/02/2026), o relatório do terceiro trimestre de 2026 (Form 10-Q, entregue em 03/11/2026), as páginas de produto em palantir.com e a documentação do Foundry.

## Como a Palantir separa

**1. O segmento é o tipo de cliente.** A Palantir informa dois segmentos de negócio. O relatório anual diz que eles foram definidos pela estrutura de gestão e pelo "tipo de cliente":

- **Comercial** atende principalmente clientes fora do governo.
- **Governo** atende órgãos do governo dos EUA e de outros países.

Em 2025 a receita foi de US$ 4,5 bilhões: 54% de governo e 46% comercial. Nos nove primeiros meses de 2026, a divisão foi de 51% e 49%. A empresa diz que gerencia clientes "por conta, não por setor".

**2. Os produtos são os mesmos nos dois lados.** O relatório anual descreve quatro plataformas:

| Plataforma | Para quem, segundo o relatório |
| --- | --- |
| Foundry | Todos os clientes comerciais e muitos clientes de governo. |
| Gotham | Usado "amplamente em funções de governo", ligado às ofertas de defesa e inteligência. |
| AIP | Clientes comerciais e de governo, vendido junto com Foundry, Gotham e Apollo. |
| Apollo | Entrega e atualiza as outras plataformas em nuvem, no cliente ou em redes isoladas. |

O relatório também diz que os clientes "podem juntar essas plataformas num único ecossistema". Ou seja, a separação não está no código.

**3. O que muda é a oferta.** A [página de ofertas](https://www.palantir.com/offerings/) lista cerca de 30 soluções montadas sobre as mesmas plataformas:

- **Setor privado:** antilavagem de dinheiro, energia, varejo, seguros, hospitais, cadeia de suprimentos.
- **Governo:** Defesa, Inteligência, saúde federal, gestão financeira de governo, prontidão e MetaConstellation.

**4. Cada cliente tem a própria instalação.** Na documentação do Foundry, um *enrollment* é uma instância da plataforma. Ela tem uma ou mais *organizations*, que funcionam como silos estritos entre grupos de usuários. No painel de controle, a função [Application access](https://www.palantir.com/docs/foundry/administration/configure-application-access/) deixa o administrador esconder aplicações por grupo. A própria documentação avisa que isso "não é um recurso de segurança" e só simplifica a interface. A proteção vem de marcações, organizações e papéis.

**5. Três formas de contratação.** O relatório anual descreve três fontes de receita:

- **Palantir Cloud:** assinatura do software hospedado pela Palantir, com operação e manutenção.
- **On-Premises Software:** licença por prazo para rodar no ambiente do próprio cliente, também com operação e manutenção.
- **Serviços profissionais:** suporte, configuração, treinamento e modelagem da ontologia.

Os contratos costumam ter de um a cinco anos. Muitos podem ser rescindidos por conveniência.

**6. Como a Palantir entra nos clientes:**

- Pilotos e bootcamps, em geral por conta própria, com dados reais do cliente.
- Um nível gratuito para desenvolvedores, com acesso limitado ao Foundry e ao AIP.
- O programa Palantir for Builders, para startups e pequenas e médias empresas.
- Marketplaces de nuvem: AWS, Google Cloud, Azure e Oracle.
- Vendas diretas por conta.
- Plataformas setoriais, como a Skywise, da aviação.
- Parcerias, como a feita com a Fujitsu.

**7. O que só existe do lado de governo.** O relatório cita:

- Certificações de segurança dos EUA: FedRAMP e níveis de impacto IL2, IL4, IL5 e IL6.
- Contratos com informação classificada.
- Habilitação de segurança de pessoas e de instalações.
- Controle de exportação (EAR e ITAR).

A Palantir também vende esse credenciamento a outras empresas. O [FedStart](https://www.palantir.com/offerings/fedstart/) roda o software de terceiros dentro do ambiente já credenciado da Palantir, com preço por uso.

## O que isso significa para o Mirante

**Um código, várias edições.** Não vale separar repositórios. O que se separa é a instalação: cada cliente roda a sua, com os produtos que contratou.

**O código é aberto.** O Mirante está sob Apache-2.0, então qualquer pessoa pode rodar todos os produtos. A configuração da edição organiza a entrega e reduz o que fica exposto, mas não protege receita. A receita vem do que a Palantir também cobra:

- Instalação e hospedagem.
- Operação e atualização.
- Suporte.
- Integração com os sistemas do cliente.
- Responsabilidade contratual.

**Uma decisão que é sua.** Há dois caminhos:

| Caminho | Como funciona | Prós e contras |
| --- | --- | --- |
| Tudo aberto, cobrar pelo serviço | Mantém a licença atual. Vende instalação, nuvem dedicada, suporte e implantação. | Ganha confiança de órgãos públicos e facilita auditoria. Qualquer concorrente pode usar o código. |
| Núcleo aberto, módulos fechados | Uma distribuição comercial com módulos fora do repositório, como Defesa ou conectores para sistemas de clientes. | Protege o diferencial. Exige separar o código e muda a relação com quem contribui. O código já publicado continua Apache-2.0. |

Minha recomendação é manter tudo aberto enquanto o Mirante está em alfa e cobrar pelo serviço. Vale reavaliar quando houver o primeiro contrato.

## Edições do Mirante

A edição é definida na configuração do servidor:

```bash
MIRANTE_EDICAO=empresas              # completa, governo, defesa, empresas, saude_publica ou hospitais
MIRANTE_CLIENTE="Distribuidora Exemplo S.A."
MIRANTE_PRODUTOS=atlas,nucleo,ia     # opcional: substitui os produtos da edição
MIRANTE_MODULOS_DESLIGADOS=precos    # opcional: cop, abrigos, exercicios, prontidao, posto, precos, hospital, rede_saude
```

| Edição | Segmento | Produtos | Para quem |
| --- | --- | --- | --- |
| `completa` (padrão) | governo | todos os seis | Demonstração e desenvolvimento |
| `governo` | governo | Atlas, Núcleo, IA, Infra | Prefeituras, estados, órgãos de controle e de política pública |
| `defesa` | governo | Atlas, Núcleo, IA, Infra, Defesa | Defesa civil, Forças Armadas, segurança de fronteira |
| `empresas` | empresas | Atlas, Núcleo, IA, Infra | Empresas privadas |
| `saude_publica` | governo | Atlas, Núcleo, IA, Infra, Saúde | Secretarias de saúde e hospitais públicos |
| `hospitais` | empresas | Núcleo, IA, Infra, Saúde | Hospitais privados e filantrópicos, inclusive os que atendem o SUS |

O que muda em cada instalação:

- **Menu e portal** mostram só os produtos e telas ligados. Quem abre uma tela desligada pelo endereço vê um aviso.
- **O servidor recusa** as rotas dos módulos desligados com 403. A recusa vale para a interface e para chamadas diretas à API. As tarefas de fundo do quadro operacional também param.
- **A Defesa só liga no segmento governo.** O servidor não sobe com `MIRANTE_EDICAO=empresas` e `MIRANTE_PRODUTOS` incluindo `defesa`.
- **Finalidades e bases legais** seguem o segmento. A janela de finalidade mostra apenas as opções válidas, e o servidor recusa as demais.
- **Infra → Monitoramento** mostra a edição, o cliente, os produtos e cada módulo.

Módulos que podem ser desligados um a um:

| Módulo | Produto | Telas | Segmento |
| --- | --- | --- | --- |
| `cop` | Defesa | Quadro operacional | só governo |
| `abrigos` | Defesa | Sala de situação, Planos e turnos | só governo |
| `exercicios` | Defesa | Oficina humanitária, Rodadas e revisões | só governo |
| `prontidao` | Defesa | Prontidão institucional | só governo |
| `posto` | Defesa | Posto de comando na borda (cenário simulado) | só governo |
| `precos` | Núcleo | Pesquisa de preços, Laboratório de IA | só governo |
| `hospital` | Saúde | Central, leitos, alocação, altas, centro cirúrgico, escala, integração | governo e empresas |
| `rede_saude` | Saúde | Rede de saúde | governo e empresas |

A Pesquisa de preços segue a IN SEGES/ME nº 65/2021, que vale para compras públicas. Por isso fica fora da edição de empresas.

O produto Saúde liga nos dois segmentos: um hospital filantrópico que atende o SUS é pessoa jurídica de direito privado. Os dados de pacientes ficam sob a marcação `DADOS_SAUDE`, com as mesmas finalidades e bases legais nos dois segmentos. Veja o [guia do produto](hospitais.md).

### Finalidades por segmento

| Segmento | Finalidades | Bases legais |
| --- | --- | --- |
| Governo | política pública, controle de contratações, investigação, segurança pública, defesa nacional, defesa civil, tutela da saúde, processo, atendimento ao titular | art. 7º, II, III, VI e VII; art. 7º, §§ 3º e 4º; art. 11, II, a, e e f; art. 23; art. 4º, III |
| Empresas | integridade e due diligence de terceiros, prevenção à lavagem de dinheiro, proteção do crédito, execução de contrato, tutela da saúde, processo, atendimento ao titular | art. 7º, II, V, VI, VII, IX e X; art. 7º, §§ 3º e 4º; art. 11, II, a, e e f |

A edição de empresas não oferece:

- O art. 7º, III, e o art. 23, que são bases próprias do poder público.
- A exceção do art. 4º, III. O art. 4º, § 2º, da LGPD veda esse tratamento por pessoa de direito privado, salvo em procedimento sob tutela de pessoa jurídica de direito público.

Veja também o guia de [LGPD e segurança da informação](lgpd.md).

## Proposta comercial

### O que vender em cada segmento

- **Governo:**
  - Prefeituras e estados: Atlas e Núcleo, com indicadores municipais, contratações públicas e pesquisa de preços.
  - Órgãos de controle: investigação de compras por CNPJ, sócios e sanções.
  - Defesa civil: abrigos, exercícios e quadro operacional.
- **Defesa:** consciência situacional, defesa civil, monitoramento ambiental e de fronteira, busca e salvamento. Sem direcionamento de armas (veja o [quadro operacional](quadro-operacional.md)).
- **Empresas:**
  - Due diligence de fornecedores e parceiros: cadastro CNPJ, quadro societário, CEIS e CNEP, contratos públicos.
  - Risco ambiental na cadeia: alertas DETER e focos de queimada perto de fornecedores.
  - Integração de dados internos com IA local.

### Formas de contratação

| Forma | O que inclui | Equivalente na Palantir |
| --- | --- | --- |
| Mirante Nuvem | Instalação dedicada por cliente, hospedada no Brasil, com operação, atualização e suporte | Palantir Cloud |
| Mirante no ambiente do cliente | Instalação no datacenter ou na nuvem do cliente, com assinatura de suporte e atualizações | On-Premises Software |
| Implantação | Ontologia, conectores para sistemas do cliente (SEI, SIAFI, ERPs), treinamento | Serviços profissionais |
| Piloto | Algumas semanas com dados reais do cliente e um problema definido | Pilotos e bootcamps |
| Comunidade | O repositório aberto | Nível para desenvolvedores |

### Caminhos de contratação pública

- **Lei 14.133/2021:** licitação e contratação de software e serviços.
- **Contrato Público para Solução Inovadora (CPSI), da Lei Complementar 182/2021 (Marco Legal das Startups):** serve para testar uma solução, como um piloto pago.
  - Valor máximo de R$ 1,6 milhão por contrato.
  - Vigência de até 12 meses, prorrogável por mais 12 (art. 14).
  - Depois do teste, o órgão pode contratar o fornecimento sem nova licitação, por até 24 meses, prorrogáveis por mais 24 (art. 15).

### Equivalentes brasileiros do credenciamento de governo

- **Informação classificada:** o Decreto 7.845/2012 regula o credenciamento de segurança de órgãos, empresas e pessoas, sob o Núcleo de Segurança e Credenciamento do GSI/PR.
- **Defesa:** a Lei 12.598/2012 prevê o credenciamento como Empresa Estratégica de Defesa (EED) pelo Ministério da Defesa.
- **Nuvem em órgão federal:** siga as normas do GSI/PR sobre computação em nuvem.

Nada disso está feito. São decisões e processos da empresa, não do software.

## Licenças das fontes numa instalação paga

O código é livre, mas cada fonte de dados tem os próprios termos. Antes de vender, revise a licença de cada conector ligado no **Catálogo de dados**. Algumas já pedem atenção:

- **OpenSky Network:** os termos permitem uso não comercial e pesquisa. Para o quadro operacional numa instalação paga, é preciso um acordo com a OpenSky ou outra fonte de tráfego aéreo.
- **Open-Meteo:** a API gratuita é para uso não comercial. O uso comercial tem plano próprio.
- **AISStream:** a chave é gratuita. Confira os termos de uso comercial antes de vender.

Dados abertos do governo brasileiro (IBGE, INPE, PNCP, Receita Federal, CGU e TSE) podem ser reutilizados, mas a regra de finalidade da LGPD continua valendo para os dados pessoais.

## O que ainda falta

- **Acesso por grupo dentro da instalação**, como o Application access da Palantir. Hoje a edição vale para todos os usuários da instalação.
- **Várias organizações isoladas na mesma instalação**, para quando duas instituições colaboram. Hoje a recomendação é uma instalação por cliente.
- **Entrega e atualização de várias instalações**, como faz o Apollo. Hoje cada instalação é atualizada pelo `compose.yaml`.
- **Contrato, preço e marca comercial.** São decisões suas.
