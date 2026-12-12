# Segurança e governança

O Mirante foi pensado para rodar **no seu computador**. Os padrões refletem isso; se for expor a plataforma numa rede, leia a seção final.

## Modos de autenticação

| Modo | Como ativar | Comportamento |
| --- | --- | --- |
| Local (padrão) | `MIRANTE_AUTH_ENABLED=false` | Usuário único com papel `admin`; nenhuma tela de login |
| Keycloak | `MIRANTE_AUTH_ENABLED=true` + perfil `auth` | Login OIDC (PKCE) no navegador; a API valida o JWT (RS256) pelas chaves públicas do realm |
| Automação | cabeçalho `X-Mirante-Token` | Usado pelo Node-RED; autentica como `automacao` com papel `analyst` |

## Papéis (RBAC)

| Papel | Pode |
| --- | --- |
| `viewer` | Ler dashboards, mapas, grafo, busca e analytics; usar o Copilot |
| `analyst` | Tudo de viewer + executar coletas, editar entidades e relações, rodar cenários e agentes, SQL analítico |
| `admin` | Tudo de analyst + editar a ontologia, gerenciar agentes, ver a auditoria, sincronizar o grafo AGE |

Os papéis vêm do claim `realm_access.roles` do token. A política também está disponível em `GET /api/governance/policies`.

## Projetos de triagem

Em **Governance → Projetos de triagem**, um administrador global cadastra o nome de usuário do Keycloak e define a função no projeto. O administrador acessa todos os projetos e pode revogar o acesso dos membros. No modo local existe apenas a identidade de administrador `local`. Para usar permissões entre pessoas, ative a autenticação.

- Um membro leitor pode pesquisar, visualizar, exportar e resumir os casos do projeto.
- Um membro analista com papel global de analista também pode iniciar coletas, assumir casos e comentar. O responsável e o administrador podem finalizar um caso atribuído. Um analista pode finalizar um caso livre e assume a responsabilidade pela decisão.
- A API valida a associação a cada pedido de caso, exportação ou consulta contextual ao Copilot. Cada mudança informa a versão lida pelo analista. Em conflito, a API responde com HTTP 409 e exige a revisão dos dados atualizados.

Os projetos delimitam os casos e seus históricos. O catálogo de entidades, os dados públicos, as coletas, os indicadores e a análise SQL são compartilhados. O resumo usa o caso selecionado e suas últimas cinco ações. Se o Ollama estiver configurado em outra máquina, os dados do contexto são enviados a esse servidor.

## Painéis, pipelines e decisões

Qualquer membro pode guardar painéis e recortes pessoais e ver os compartilhados. Criar um painel ou recorte compartilhado ou um pipeline exige permissão de escrita no projeto. O autor ou um administrador com acesso de escrita pode editar uma configuração compartilhada. Painéis e recortes pessoais só aparecem para o autor. O GeoJSON de eventos omite vínculos com casos, inclusive para administradores.

Com a autenticação ativa, quem inicia uma execução não pode aprová-la ou recusá-la. A revisão requer outro analista do projeto ou administrador. O usuário de automação não pode decidir. No modo individual o usuário local faz a confirmação manual. Toda decisão exige justificativa. O histórico da execução mantém a sequência de blocos original e as decisões, mesmo após a exclusão do pipeline.

Importar exige papel global de analista ou administrador. **Todo analista pode pré-visualizar as fontes cadastradas no servidor e todo usuário com acesso aos indicadores pode ler as séries publicadas.** Cadastre apenas dados públicos ou agregados sem informações pessoais. Prefira uma visão com poucas colunas e uma conta com acesso de leitura restrito. Guarde as credenciais fora do repositório. Veja [como cadastrar as fontes](operacoes.md).

## Auditoria

Todo `POST`, `PUT`, `PATCH` e `DELETE`, e toda resposta `401`/`403`, é registrado em `audit_log` (usuário, método, caminho, status, duração). Consulte em **Governance** ou `GET /api/governance/audit` (admin).

## Proteções embutidas

- **SQL analítico:** roda num DuckDB em memória, isolado do Postgres, com acesso externo desligado (`enable_external_access=false`); só `SELECT`/`WITH`, sem `COPY`, `ATTACH`, `INSTALL`, leitura de arquivos etc.
- **Cypher:** consultas com `CREATE`, `MERGE`, `SET`, `DELETE`, `REMOVE` ou `DROP` são rejeitadas.
- **Agentes de IA:** só podem chamar as ferramentas habilitadas para eles; todas as ferramentas são de leitura ou simulação.
- **Portas:** o `compose.yaml` publica tudo apenas em `127.0.0.1`.
- **Contêiner da aplicação:** roda como usuário não-root.

## Antes de expor numa rede

1. Ative o Keycloak (`MIRANTE_AUTH_ENABLED=true`) e troque **todas** as senhas: `POSTGRES_PASSWORD`, `KEYCLOAK_ADMIN_PASSWORD` e as dos usuários de demonstração do realm.
2. Gere um token de automação forte: `openssl rand -hex 24` → `MIRANTE_AUTOMATION_TOKEN`.
3. O Node-RED vem **sem autenticação** no editor. Configure `adminAuth` no `settings.js` dele ou não publique a porta 1880.
4. Coloque um proxy reverso com HTTPS (Caddy, Traefik, nginx) na frente e ajuste `MIRANTE_CORS_ORIGINS`, `KC_HOSTNAME` e `MIRANTE_KEYCLOAK_PUBLIC_URL`.
5. Troque o Keycloak de `start-dev` para `start` com banco próprio.

## Relatando vulnerabilidades

Não abra issue pública para falhas de segurança. Use o recurso **Security → Report a vulnerability** do GitHub neste repositório.
