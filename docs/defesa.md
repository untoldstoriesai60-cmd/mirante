# Mirante Defesa · Oficina humanitária

A oficina de sete dias continua em `/defesa`. Para simular as primeiras 48 horas de uma cheia em cinco abrigos, use a [Sala de situação](sala.md) em `/defesa/sala`. Os arquivos dos exercícios têm formatos distintos.

A oficina simula sete dias de distribuição de kits de higiene em um abrigo fictício. O objetivo é explicar por que pode faltar material em um dia mesmo quando há sobra ao fim da semana. Use apenas contagens fictícias. Este exercício de capacitação civil não foi validado para decisões em emergências.

## Oficina de 15 minutos

1. Abra a [versão pública](https://mirante-gilt.vercel.app/defesa/) ou **Defesa → Oficina humanitária** na instalação local. Use **Restaurar exemplo**.
2. Com 90 kits iniciais, percorra a linha do tempo até o terceiro dia. Restam 20 kits no começo do dia, a demanda é 45 e a entrega extra só chega no dia 4. Peça à turma que estime a falta antes de olhar a tabela.
3. Mude **Dia da entrega extra** de 4 para 3. Mantenha a quantidade em 40. Compare os totais com os resultados abaixo.
4. Use **Baixar CSV** para conferir os sete fechamentos em uma planilha. **Salvar premissas** gera o JSON que outra pessoa pode abrir no mesmo simulador. Peça que ela refaça a conta do dia 3.
5. Discuta o que muda se as pessoas que ficaram sem kit retornarem no dia seguinte. Essa hipótese fica fora do modelo.

| Cenário | Falta na semana | Saldo ao fim do dia 7 |
| --- | ---: | ---: |
| Sem entrega extra | 40 | 0 |
| 40 kits extras no dia 4 | 25 | 25 |
| 40 kits extras no dia 3 | 0 | 0 |

Todas as entregas chegam antes da distribuição do respectivo dia. O saldo anterior e as entradas formam o disponível. A quantidade distribuída é o menor valor entre demanda e disponível. O excedente passa para o dia seguinte. Cada falta conta apenas no dia em que ocorreu. Uma sobra posterior não apaga faltas anteriores. A linha do tempo destaca um dia, e os totais continuam representando a semana inteira.

## Trabalho offline

Na página pública, use **Baixar versão offline** e abra o HTML salvo em um navegador com JavaScript. O arquivo contém a oficina com o exemplo original. Salve também as premissas para continuar um exercício alterado. Os cálculos, a abertura do JSON e a exportação funcionam sem conexão. Os links para outros recursos exigem acesso aos respectivos sites.

O arquivo `mirante.kits/v1` usa apenas seis campos. `opening` e `extra` são quantidades, `day` indica o dia da entrega extra de 1 a 7 e `demand` e `receipts` contêm sete quantidades cada. `format` identifica a versão. As quantidades são inteiros de 0 a 100.000. A interface admite um arquivo de até 8 KiB. Não há campo para nomes, endereços ou dados de pessoas atendidas.

## Registro e revisão no projeto

Na instalação local, escolha um projeto de treinamento em `/defesa`. Use **Abrir JSON** e confira as quantidades. Só **Registrar rodada no projeto** grava as premissas, o resultado recalculado pelo servidor, o autor e o horário. O histórico fica em `/defesa/rodadas`. A conferência de uma rodada usa as seguintes regras.

- É preciso acesso de leitura ao projeto para consultar o histórico e permissão de escrita para registrar ou revisar. A conta de automação não participa.
- Com autenticação ativa, outra conta com permissão de escrita deve revisar. Sem login, a tela identifica uma conferência individual. Não há como provar revisão independente nesse modo.
- Abra os detalhes, baixe as premissas, refaça o exercício e escolha uma conclusão. Confira antes de confirmar. Uma única conclusão é aceita por rodada. Para corrigir premissas, registre uma nova versão do exercício com as quantidades corrigidas.
- O SHA-256 identifica as premissas normalizadas e evita duplicação no mesmo projeto. O resumo não autentica a autoria de um arquivo recebido. As contas de autor e revisor são visíveis a quem pode consultar o histórico.

O HTML público e a aplicação usam o mesmo componente, `frontend/src/defesa/oficina.js`. Após editá-lo, execute `python3 tools/oficina.py` para atualizar `site/defesa/index.html`. Rode `make test-backend` e `make test-ui` para conferir os arquivos, a API e o fluxo no navegador.

Para trabalhar com vagas de abrigo, use o [exercício de capacidade no Núcleo](acolhimento.md). O modelo de vagas tem premissas próprias.
