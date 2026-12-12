# Centro de operações e uso no setor público

O Mirante está em alfa. Use dados públicos, agregados ou fictícios. A demonstração do Pará é um exercício. Não há relação institucional, credenciamento ou contrato implícito com os órgãos citados.

## Ensaio de passagem de turno em Belém

1. Abra **Núcleo → Soluções setoriais → Saúde**. Em um projeto de demonstração, cadastre uma unidade fictícia com capacidade 110 e demanda 125.
2. Em **Núcleo → Centro de operações** (`/nucleo/operacoes`), selecione o mesmo projeto. A unidade entra no total em déficit. Unidades pausadas com demanda positiva também entram. As outras contagens são casos novos ou em análise, revisões de monitores em aberto e execuções de fluxos pendentes.
3. Crie um informe manual com a finalidade “Organizar o próximo plantão”, escolha a validade e publique. Os quatro totais ficam registrados como estavam na criação. A tela consulta a situação atual a cada 15 segundos. Cada comentário precisa da versão corrente do informe. Se alguém publicar antes, releia a versão nova e tente de novo.
4. Com autenticação habilitada, inclua dois analistas e um leitor no projeto. Use **Restrito** e os nomes de usuário dos destinatários. Teste com cada conta. A nota reservada só aparece para o autor e administradores. O controle de acesso é aplicado pela API.
5. Com Ollama configurado, marque **Gerar minuta com IA**. O modelo recebe uma instrução fixa e as quatro contagens, sem nomes, textos livres, ferramentas ou possibilidade de publicar. Um segundo analista autorizado ou administrador precisa justificar a aprovação ou recusa. Uma minuta recusada permanece disponível para os revisores autorizados até o vencimento. No modo individual não existe segundo revisor. Use informes manuais nesse modo.
6. Em **Integridade e retenção**, exporte os recibos e guarde-os em local protegido. A administração pode eliminar o conteúdo de informes vencidos. A tela pede confirmação. A operação afeta todos os vencidos válidos desse projeto.

![Demonstração do centro com dados fictícios de Belém](../site/assets/img/mirante-centro.png)

## Limites de acesso, privacidade e integridade

| Controle | Alcance nesta versão | Pendência antes de uso institucional |
| --- | --- | --- |
| Autorização | Projeto, informe, lista de leitores e nota privada. Os papéis globais e do projeto continuam valendo. | Definir políticas para outros tipos de objeto, campos, anexos e exportações. A ontologia e os indicadores são globais. |
| Classificação | Informes visíveis ao projeto ou restritos a usuários selecionados, autor e administradores. | Regras de sigilo, criptografia com gestão de chaves, autenticação forte e revisão de acessos. |
| Integridade | Verificação do conteúdo, encadeamento por informe e exportação de recibos. | Guarda independente e imutável, rotação de chaves, alertas e auditoria de leituras. A trilha geral não tem assinatura. |
| LGPD | Finalidade obrigatória, validade de 1 a 365 dias e eliminação manual de conteúdo expirado. | Avaliar base legal, minimização, atendimento ao titular, retenção de cópias e incidentes com o responsável pelo tratamento. |
| Colaboração | Comentários versionados, atualização periódica e detecção de conflitos. | Edição simultânea do mesmo texto e notificações imediatas. |
| Supervisão da IA | Revisão independente das minutas do Centro. A conta de automação não participa da sala. | Estender políticas a outros fluxos e validar modelos com a organização. |

O conteúdo da nota reservada é armazenado em texto no banco. A restrição vale na API. Quem tem acesso direto ao banco ou a uma cópia pode ler os dados. Use contas pessoais, nomes de usuário únicos e estáveis, remova vínculos antigos e bloqueie a reutilização de identificadores. O modo sem login trata todos como o mesmo administrador. Nunca o exponha em rede compartilhada.

**Antes do primeiro informe**, configure `MIRANTE_BULLETIN_KEY` com um segredo aleatório de pelo menos 32 bytes, por exemplo gerado com `openssl rand -hex 32`. Mantenha a chave fora do repositório e das cópias do banco. Sem a chave, SHA-256 permite conferir corrupção acidental. Com ela, HMAC-SHA256 permite detectar alterações feitas sem o segredo. Perder, adicionar ou trocar a chave depois da criação impede validar informes antigos. Não há migração automática entre chaves. Guarde o segredo separadamente para recuperação.

A API oculta registros com falhas e informa a contagem à administração. A expiração impede novas leituras pela API. A eliminação remove do registro o texto, a finalidade, a lista de leitores e os comentários. Ficam identificadores, datas, versões, ações, usuários e resumos criptográficos. Há dados pessoais nesses metadados. A eliminação não alcança cópias, arquivos de transações ou exportações anteriores.

Para conferir uma restauração, compare dois arquivos de recibos do mesmo projeto. Cada ID anterior deve existir, marcado como válido, com o mesmo selo na posição da versão anterior. A exclusão de uma cadeia inteira ou a volta a uma versão antiga só é perceptível por comparação com uma referência externa confiável. Um operador com acesso ao segredo e à base pode recalcular selos. Não use isso como assinatura digital individual.

## Fontes e login

- **Compras.gov.br** tem um [conector público por UF](conectores.md#comprasgovbr) para a quantidade de unidades ativas. Pregões, contratos e empenhos do PNCP têm conectores próprios.
- **DATASUS** está representado pelos [recortes agregados do CNES](solucoes.md#fontes-e-reprodução). Não há consultas a pacientes ou sincronização clínica.
- **SEI e SIAFI** ainda não têm cliente nativo. Um operador autorizado pode preparar um CSV de agregados públicos, usar [Importar série](operacoes.md) e conferir a prévia. Por exemplo, use uma coluna de data, uma de UF e outra de quantidade de processos concluídos no mês ou de total financeiro já publicado. Remova todas as demais colunas antes do envio. O resultado é um indicador global. Não envie processos, documentos individuais, credenciais ou dados sigilosos.
- **gov.br** exige autorização do órgão e configuração fora do Mirante. Com o login ativo, configure no Keycloak o provedor homologado, as URLs de retorno, os papéis e o mapeamento de identidades. Informe o alias em `MIRANTE_KEYCLOAK_IDP_HINT`, por exemplo `govbr`. O navegador usa o alias na entrada pelo Keycloak. A aplicação continua recebendo tokens do Keycloak. O alias sozinho não cria a integração. Veja o [roteiro de integração do Login Único](https://acesso.gov.br/roteiro-tecnico/).

## Demonstração individual offline

Em uma máquina conectada, prepare a imagem para a arquitetura do computador de destino. Execute na raiz do repositório.

```sh
docker build -t mirante:offline .
docker save -o mirante-offline.tar mirante:offline
sha256sum mirante-offline.tar
```

Transfira a imagem e `compose.offline.yaml`. Compare o SHA-256 com o valor guardado separadamente. No computador desconectado, com Docker e Compose já disponíveis, execute os comandos a seguir.

```sh
docker load -i mirante-offline.tar
docker compose -f compose.offline.yaml up -d --wait
```

Abra `http://127.0.0.1:3000`. Para parar sem excluir os dados, use `docker compose -f compose.offline.yaml down`. Não rode simultaneamente com a instalação padrão na mesma porta. O serviço da aplicação usa uma rede interna, SQLite em volume persistente e mapas com limites locais. Um segundo processo da mesma imagem encaminha a porta local ao endereço fixo da aplicação. Esse processo também tem uma interface de rede normal para publicar a porta. Não recebe as variáveis de ambiente da aplicação nem monta o banco. Para isolamento físico, mantenha o computador desconectado.

Essa instalação permite inspecionar dados incluídos, importar arquivos locais, simular cenários e publicar informes manuais. Deixe as coletas desativadas. O perfil não inclui serviços de login, IA ou Node-RED. Links externos, imagens de ruas e atualização de dados via internet ficam fora do exercício. Em instalações convencionais, `MIRANTE_LOCAL_MAPS=true` desativa a busca de imagens de ruas no mapa 2D e no globo.

## Ensaio de recuperação

Para SQLite, o módulo usa a API de cópia online, incluindo transações confirmadas no WAL. Valida integridade, chaves estrangeiras e tabelas básicas. O destino deve ser um arquivo novo em um sistema de arquivos com suporte a links físicos. Execute a partir de `backend/` com Python 3.11 ou mais recente.

```sh
python -m app.recovery backup /dados/local.db /copias/turno.db
python -m app.recovery restore /copias/turno.db /dados/ensaio.db --sha256 "$SHA256_GUARDADO"
```

O primeiro comando imprime o SHA-256. Guarde-o separadamente e forneça-o como `SHA256_GUARDADO` ao restaurar. Na instalação offline também é possível executar o módulo dentro do contêiner e retirar a cópia com o Compose.

```sh
docker compose -f compose.offline.yaml exec -T app python -m app.recovery backup /home/mirante/local.db /tmp/turno.db
docker compose -f compose.offline.yaml cp app:/tmp/turno.db ./turno.db
```

Retire o arquivo antes de remover o contêiner. Proteja a cópia, defina prazos de retenção e teste a recuperação em instalação isolada com a mesma configuração de chave. Confira os recibos e os indicadores antes de considerar um corte para outro banco.

Para PostgreSQL, use as ferramentas nativas contra o banco autorizado e um **banco novo de ensaio**, com as extensões necessárias. Os exemplos usam a configuração local do cliente PostgreSQL.

```sh
pg_dump -Fc -d mirante -f turno.dump
createdb mirante_ensaio
pg_restore --exit-on-error --no-owner -d mirante_ensaio turno.dump
```

Restauração de backup não garante alta disponibilidade. Para produção ainda são necessários réplica em outro domínio de falha, cópias externas protegidas, política de recuperação pontual, failover testado, monitoramento, metas de perda aceitável e tempo de recuperação. Dados do Keycloak, configurações, chaves, fluxos e modelos locais têm ciclos de cópia próprios.
