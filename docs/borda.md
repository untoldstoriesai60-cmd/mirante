# Borda e sincronização

Uma instalação do Mirante pode operar sem internet, por exemplo num posto de comando, num navio ou numa base, e acertar as contas com a central quando o enlace volta. Também é possível levar dados e atualizações por pendrive em pacotes assinados. A tela fica em **Infra → Borda e sincronização** (`/infra/borda`). O cenário guiado fica em **Defesa → Posto de comando na borda** (`/defesa/posto`).

O modelo segue o que a Palantir publica sobre operação desconectada:
- o Apollo entrega e atualiza o software em ambientes sem conexão ([documentação](https://www.palantir.com/docs/apollo/core/introduction), [blog](https://blog.palantir.com/palantir-apollo-powering-saas-where-no-saas-has-gone-before-7be3e565c379));
- o Edge AI manda só metadados quando a banda é pouca ([whitepaper](https://www.palantir.com/assets/xrfr7uokpv1b/SobaEwwQdZKESeUTytnNP/82aa2096b43f063f32f421717a5f50aa/Whitepaper_-_Palantir_Edge_AI.pdf));
- o PFCS Forward mantém um subconjunto da ontologia no posto avançado ([blog](https://blog.palantir.com/introducing-pfcs-forward-d8755d34c429)).

O Mirante não reproduz o Apollo inteiro. Não há orquestração de contêineres, nem frota de nós, nem canais de lançamento.

## Como funciona

**Papéis.** Uma instalação é **central** ou **borda**. A central registra cada borda com:
- um token, mostrado uma única vez;
- as **habilitações** (marcações que a borda pode receber);
- o **escopo**: tipos de objeto e uma área (oeste, sul, leste, norte).

**O que desce para a borda.** Só objetos dentro do escopo e com marcações que a borda tem. O que a borda não pode ver não sai da central. Se um objeto ganha uma marcação que a borda não tem, a central manda apagá-lo da borda na próxima sincronização.

**O que sobe para a central.** Duas coisas:
- mudanças em entidades, relações e eventos;
- em modo só de acréscimo, sem sobrescrever nada: o registro das ações, as execuções da IA e as propostas da IA.

A central recusa mudanças da borda fora do escopo ou acima da habilitação dela. Exemplos: mudar um objeto secreto, mexer num abrigo de outra região, marcar um objeto com uma marcação que a borda não tem. O resultado da sincronização mostra quantas mudanças foram recusadas.

**Fila e relógio.** Cada mudança vira um registro com um relógio lógico híbrido (horário mais contador mais nó). Sem conexão, os registros ficam na fila. Ao reconectar, a borda envia a fila e recebe o que mudou na central desde a última vez.

**Conflitos.** A comparação é por campo. Se o mesmo campo mudou nos dois lados desde a última versão comum, fica valendo a mudança com o relógio mais recente, e o conflito é registrado com os três valores (anterior, local e remoto). Uma pessoa decide:
- **Manter:** confirma o valor que ficou.
- **Trocar:** grava o outro valor como mudança nova, que se propaga.
- **Somar:** para números, aplica as duas mudanças. Exemplo: 96 famílias antes, 168 no posto e 126 na central dão 96 + 72 + 30 = 198.

Uma decisão tomada num lado encerra o mesmo conflito no outro.

**Banda baixa.** Com a opção ligada, a sincronização manda primeiro só os metadados: nome, tipo, posição, marcações e campos de situação como ocupação e capacidade. O restante vai quando a banda permitir. As respostas da central vão comprimidas.

## Pacotes assinados

Cada instalação tem uma chave Ed25519, criada no primeiro uso e guardada em `MIRANTE_CHAVES_DIR` (padrão `./data/chaves`). Um pacote `.mirpkg` é um zip com:
- `manifesto.json`: tipo, origem, destino, versão e o hash de cada arquivo;
- `assinatura.json`: assinatura do manifesto;
- `conteudo/`: os arquivos.

Na importação, o Mirante recusa o pacote se:
- a chave não está na lista de chaves confiáveis, ou foi revogada;
- a assinatura não confere, ou um arquivo foi alterado;
- o destino é outra instalação;
- o pacote já foi importado;
- algum caminho tenta sair da pasta do pacote.

**Pacote de dados.** Leva a fila da borda para a central, ou as mudanças da central para uma borda, sem rede. O resultado é o mesmo da sincronização, conflitos incluídos.

**Pacote de atualização.** O administrador da central assina um artefato com versão e notas. Na borda, o pacote importado fica em `MIRANTE_ATUALIZACOES_DIR/<versão>`. **Instalar** executa:
1. `MIRANTE_COMANDO_ATUALIZACAO`, recebendo a pasta como último argumento;
2. uma verificação de saúde em `MIRANTE_SAUDE_URL`;
3. se a verificação falhar, `MIRANTE_COMANDO_REVERSAO`.

O Mirante não decide como trocar a versão. O comando é seu: por exemplo, carregar uma imagem com `podman load` e reiniciar o serviço.

## Configurar uma borda real

1. Na central: **Infra → Borda e sincronização → Configuração do nó**, com papel **central**.
2. Em **Registrar nova borda**, informe o identificador, as habilitações, os tipos e a área. Copie o token e a chave pública da central.
3. Na borda, com papel **borda**, informe o endereço da central, o token e a chave pública da central. A primeira sincronização faz a carga inicial.
4. Opcional: copie a chave pública da borda para **Chaves → Confiar em outra chave** na central, para aceitar pacotes dela por pendrive.

## O cenário do posto de comando

Em **Defesa → Posto de comando na borda**, um administrador monta uma enchente simulada em Canoas (RS):
- 4 abrigos;
- 3 trechos viários;
- um cadastro de famílias com a marcação `DADOS_PESSOAIS`.

O posto `posto-canoas` roda como uma segunda instalação, com outro banco, dentro do mesmo servidor. Ele recebe habilitação DEFESA e a área de Canoas. Por isso o cadastro de famílias não desce.

O roteiro:
1. **Cortar a conexão.**
2. **IA local propõe.** Com modelo local instalado, o agente "Planejador de abrigos" propõe. Sem modelo, uma regra explícita faz a proposta e fica registrada como execução sem modelo. A proposta: mover 72 famílias do Ginásio da Ulbra (98%) para o Centro do Sesi.
3. **Aprovar.** A ação roda no posto e entra na fila.
4. **Enquanto isso, na central,** chegam 30 famílias de ônibus ao mesmo Sesi.
5. **Reconectar.**
6. **Sincronizar.** As ações, a proposta e a execução da IA chegam à central, e aparece um conflito na ocupação do Sesi.
7. **Resolver com Somar.** Os dois lados ficam com 198.
8. **Levar por pendrive:** a fila vai num pacote assinado e é importada na central.

**Recomeçar** apaga o cenário.

## Limites

- A sincronização foi testada entre dois bancos SQLite no mesmo processo e pelas rotas HTTP com o token da borda. Duas máquinas reais, ligadas por rede de verdade, não foram testadas. PostgreSQL também não.
- O relógio híbrido tolera relógios desacertados, mas a regra "mais recente vence" depende deles. Os conflitos ficam registrados justamente para revisão humana.
- Relações não têm detecção de conflito por campo: vale a última mudança.
- A instalação da atualização com um comando real e reversão em contêiner não foi testada. Os testes usam comandos simples que funcionam e que falham.
- Não há gerenciamento de frota, canais de lançamento nem distribuição de modelos de IA para as bordas. O modelo local é instalado à parte, com o Ollama.
- O cenário do posto usa dados fictícios.
