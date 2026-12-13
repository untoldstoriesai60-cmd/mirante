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
| `viewer` | Consultar painéis, mapas, grafo e séries, fazer buscas e usar o Assistente |
| `analyst` | Tudo de viewer + executar coletas, editar entidades e relações, rodar cenários e agentes, SQL analítico |
| `admin` | Tudo de analyst + editar a ontologia, gerenciar agentes, ver a auditoria, sincronizar o grafo AGE |

Os papéis vêm do claim `realm_access.roles` do token. A política também está disponível em `GET /api/governance/policies`.

## Projetos de triagem

Em **Governança → Projetos de triagem**, um administrador global cadastra o nome de usuário do Keycloak e define a função no projeto. O administrador acessa todos os projetos e pode revogar o acesso dos membros. No modo local existe apenas a identidade de administrador `local`. Para usar permissões entre pessoas, ative a autenticação.

- Um membro leitor pode pesquisar, visualizar, exportar e resumir os casos do projeto.
- Um membro analista com papel global de analista também pode iniciar coletas, assumir casos e comentar. O responsável e o administrador podem finalizar um caso atribuído. Um analista pode finalizar um caso livre e assume a responsabilidade pela decisão.
- A API valida a associação a cada pedido de caso, exportação ou consulta contextual ao Assistente. Cada mudança informa a versão lida pelo analista. Em conflito, a API responde com HTTP 409 e exige a revisão dos dados atualizados.

Os projetos delimitam os casos e seus históricos. O catálogo de entidades, os dados públicos, as coletas, os indicadores e a análise SQL são compartilhados. O resumo usa o caso selecionado e suas últimas cinco ações. Se o Ollama estiver configurado em outra máquina, os dados do contexto são enviados a esse servidor.

## Painéis, pipelines e decisões

Qualquer membro pode guardar painéis e recortes pessoais e ver os compartilhados. Criar um painel ou recorte compartilhado ou um pipeline exige permissão de escrita no projeto. O autor ou um administrador com acesso de escrita pode editar uma configuração compartilhada. Painéis e recortes pessoais só aparecem para o autor. O GeoJSON de eventos omite vínculos com casos, inclusive para administradores.

Com a autenticação ativa, quem inicia uma execução não pode aprová-la ou recusá-la. A revisão requer outro analista do projeto ou administrador. O usuário de automação não pode decidir. No modo individual o usuário local faz a confirmação manual. Toda decisão exige justificativa. O histórico da execução mantém a sequência de blocos original e as decisões, mesmo após a exclusão do pipeline.

Importar exige papel global de analista ou administrador. **Todo analista pode pré-visualizar as fontes cadastradas no servidor e todo usuário com acesso aos indicadores pode ler as séries publicadas.** Cadastre apenas dados públicos ou agregados sem informações pessoais. Prefira uma visão com poucas colunas e uma conta com acesso de leitura restrito. Guarde as credenciais fora do repositório. Veja [como cadastrar as fontes](operacoes.md).

## Monitores, aplicativos e documentos

- Cadastros, consultas monitoradas e revisões são acessíveis a membros do projeto e administradores. A criação de um monitor a partir de um recorte pessoal compartilha os filtros com esses membros. Alterações em cadastros e decisões sobre alertas exigem permissão de escrita. As versões anteriores podem conter coordenadas e nomes registrados quando a leitura foi feita.
- Aplicativos pessoais guardam a configuração para o autor. Compartilhar exige acesso de escrita ao projeto. Os blocos disponíveis são definidos no código. Salvar um aplicativo não amplia permissões de leitura ou escrita sobre os registros.
- O PDF é lido localmente pelo navegador. A consulta opcional ao modelo exige papel global de analista ou administrador. A API recebe a pergunta e até seis trechos selecionados, verifica uma citação e devolve a resposta sem gravar o conteúdo no banco. O registro de auditoria contém metadados da chamada. Confira o destino e a política de retenção do Ollama e de eventuais proxies antes de enviar informação sensível.
- No modo local sem autenticação, todos os usuários da mesma instância operam como administrador local. Ative o login antes do uso compartilhado.

## Soluções e gêmeos digitais

- A ontologia é global. Apenas administradores podem mudar tipos, campos, ações habilitadas e definições de relação. Analistas podem cadastrar entidades e vínculos.
- A leitura de unidades, registros, modelos instalados e lotes de saúde exige acesso ao projeto ou administração. O leitor pode calcular cenários sem gravá-los. Instalar modelos setoriais, confirmar medições, transferir demanda, importar lotes ou guardar cenários exige escrita no projeto.
- A prévia de ação é oferecida pela interface. Clientes autorizados da API podem confirmar com `commit=true` e as versões atuais. Não há integração de escrita com sistemas hospitalares.
- Para compartilhar, revise as definições exportadas. Textos, parâmetros, códigos de entidades e nomes de indicadores podem conter informações internas. Instalar uma extensão não executa scripts. Pipelines importados ficam compartilhados no projeto e aguardam execução manual.
- Mantenha apenas agregados municipais sem identificação pessoal, inclusive nas justificativas e nomes das fontes. Os controles de formato não substituem revisão de privacidade, regras de retenção e análise de risco de reidentificação.

## Plano de ação

Cada ação pertence a um projeto. Autores escolhem um responsável entre os analistas do projeto ou a própria conta com escrita. A referência é consultada no servidor e os membros do projeto podem ler o resultado. Não inclua dados pessoais ou segredos nas justificativas. A exportação de histórico pode conter nomes de usuário e informações internas. A exportação de resultados inclui apenas agregados e datas. Veja as [regras de revisão e os formatos](municipios.md#formatos-e-permissões).

## Centro de operações

Consulte o [guia de acesso, privacidade, retenção e recuperação](governo.md). Configure `MIRANTE_BULLETIN_KEY` antes de criar o primeiro informe. Sem a chave, a cadeia usa SHA-256 sem autenticação. O controle por atributo abrange a nota reservada e a lista de leitores do informe. Informes vencidos saem de circulação na API e aguardam eliminação manual pela administração.

## Dados pessoais e edições

Marcações, habilitações, finalidade com base legal, registro de acessos, relatório do titular e retenção estão em [LGPD e segurança da informação](lgpd.md). A edição da instalação (`MIRANTE_EDICAO`) desliga produtos e módulos no servidor e define as finalidades aceitas. Veja [Governo e empresas](comercial.md).

## Auditoria

Todo `POST`, `PUT`, `PATCH` e `DELETE`, e toda resposta `401`/`403`, é registrado em `audit_log` (usuário, método, caminho, status, duração). A aplicação omite os parâmetros de consulta em novos registros. Verifique também os logs do servidor HTTP e de proxies, que podem conservar URLs completas. Consulte em **Governança** ou `GET /api/governance/audit` (admin).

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
