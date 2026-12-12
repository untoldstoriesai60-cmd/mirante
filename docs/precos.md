# Pesquisa de preços e Laboratório de IA

[Experimentar em Campinas](https://mirante-gilt.vercel.app/precos/?qtd=200) · [Perguntas para download](exemplos/perguntas-precos.json) · [Pesquisa de produto](nucleo-brasil.md)

Uma equipe quer estimar o custo de 200 pacotes de papel A4 de 500 folhas. A primeira pergunta é se as observações representam compras distintas e comparáveis. O Mirante mostra como cada escolha afeta a conta e guarda o conjunto usado na revisão. Este é um recurso exploratório em alfa. A aplicação não aprova compras, não identifica fraudes e não emite parecer de conformidade.

## Reproduzir em cinco minutos

1. Na [demonstração](https://mirante-gilt.vercel.app/precos/?qtd=200), escolha papel CATMAT 461889, **EMBALAGEM (EMB) · 500 FL**, Campinas e 200. Abra as linhas na tabela e clique em **Baixar recorte**. O site executa a simulação no navegador sobre dados públicos pré-calculados. A IA fica na instalação do Mirante.
2. Abra **Núcleo → Pesquisa de preços** (`/nucleo/precos`), escolha o projeto e use **Abrir recorte**. O arquivo `mirante.precos/v1` de até 8 KB indica edição, apresentação, município e quantidade. A instalação confere a identificação e refaz as contas com a sua própria edição. Também é possível selecionar os mesmos campos manualmente e clicar em **Aplicar**.
3. Em **Incluídas**, abra o item `11472521`. Confira órgão, data do resultado, preço, volume e identificadores. A busca e os botões laterais mudam apenas o que está visível. Uma exclusão justificada muda a conta. Experimente retirar esse item e reincluí-lo. Ao mudar apresentação, município ou faixa de volumes, as exclusões manuais são reiniciadas.
4. Escreva a justificativa da amostra e clique em **Salvar memória**. A memória reúne cópia do lote normalizado, filtros, justificativas, cálculo e identificação SHA-256. Em **Memórias**, reabra a análise ou crie uma ação com prazo e responsável para conferir as condições. A revisão é realizada por uma pessoa.
5. Escolha **Consultar assistente**. Pergunte “Qual é o total de processos distintos na pesquisa?” e depois “Qual o custo total da quantidade planejada?”. Confira a categoria escolhida e siga os links de volta aos itens no Núcleo.

![Núcleo com as compras de Campinas e as condições de um item](../site/assets/img/mirante-precos.png)

## Por que o resultado muda

De janeiro a setembro de 2026, a edição de São Paulo traz 121 linhas de papel. Nos filtros acima, o recorte de Campinas mantém quatro linhas em três compras. A cidade corresponde à unidade compradora cadastrada. Pode incluir unidades de outras esferas de governo. O local de entrega e a identidade da prefeitura exigem confirmação própria.

| Compra em Campinas | Preços unitários das linhas incluídas | Valor usado por compra |
| --- | --- | --- |
| 26/05/2026 | R$ 17,60 e R$ 17,60 | R$ 17,60 |
| 08/04/2026 | R$ 19,85 | R$ 19,85 |
| 10/08/2026 | R$ 26,00 | R$ 26,00 |

A mediana das quatro linhas seria R$ 18,725. Com um voto por compra a mediana é **R$ 19,85**. Para 200 pacotes, a simulação dá **R$ 3.970,00**. A diferença de R$ 225,00 entre os critérios é efeito do método. Ela não representa economia obtida.

A tela mostra o que acontece ao retirar uma compra por vez, mantendo as demais. O menor resultado possível vem da remoção do maior preço e o maior resultado vem da remoção do menor. Esse intervalo descreve sensibilidade a uma retirada, sem estimar probabilidade. Em Campinas, cada retirada deixa duas compras e suspende a referência. Em SP, incluindo Campinas, há 97 linhas em 88 compras. A mediana permanece em R$ 19,96 em todas as retiradas individuais. Em Paulínia não há linha elegível nesse recorte. Isso não permite afirmar que o município deixou de comprar papel.

## Fonte e método

O [módulo de pesquisa de preços do Compras.gov.br](https://www.gov.br/compras/pt-br/sistemas/conheca-o-compras/pesquisa-de-precos) disponibiliza dados de materiais. O Mirante usa [a API de dados abertos](https://dadosabertos.compras.gov.br/v3/api-docs) e registra o endereço de cada página. [Veja a consulta de papel](https://dadosabertos.compras.gov.br/modulo-pesquisa-preco/1_consultarMaterial?pagina=1&tamanhoPagina=500&tipo=codigoItemCatalogo&codigo=461889&estado=SP&dataCompraInicio=2026-01-01&dataCompraFim=2026-09-30).

| CATMAT | Material | Linhas capturadas em SP em 12/12/2026 |
| --- | --- | ---: |
| 461889 | Papel branco A4, 75 g/m² | 121 |
| 267778 | Paracetamol 500 mg | 25 |
| 269603 | Bisacodil 5 mg | 40 |
| 269943 | Álcool etílico em gel a 70% | 60 |

- **Entrada.** Escolha CATMAT, UF e até 366 dias pela data de compra em **Consulta online**. Limite de 1.500 resultados por lote, em até três páginas de 500. O sistema rejeita paginação incoerente, respostas com chaves de linha repetidas ou descrições distintas e lotes acima do limite. Encurte a janela e documente a escolha. A fonte pode sofrer retificações.
- **Consistência.** O normalizador guarda somente os campos necessários e omite nome e identificador do fornecedor. Uma chave `idCompraItem` com vários resultados fica fora por ambiguidade. Em seguida vêm apresentação incompleta, falta de resultado até o corte, preço ou quantidade não positivos, outra apresentação, outro município, volume e exclusão manual. A primeira causa aplicável é contabilizada uma vez. No exemplo estadual de papel saem 2 linhas ambíguas, 11 com apresentação incompleta, 4 por resultado e 7 por outra apresentação.
- **Equivalência.** A descrição do CATMAT e a apresentação cadastrada delimitam a comparação. A embalagem leva nome, sigla, capacidade e medida quando disponíveis. Folha, pacote de 100 e pacote de 500 não são convertidos. Revise especificação, escala, frete, parcelamento, local, prazo, data e outras condições comerciais. A faixa de quantidade se aplica a cada linha. Medicamentos são exemplos de material, sem indicação clínica.
- **Cálculo.** `mediana-por-compra/v1` calcula a mediana dos preços unitários de cada compra e depois a mediana das compras, sem ponderar por volume. Valores nominais em reais. Os preços de entrada admitem até oito casas decimais. O total usa a precisão da mediana e arredonda ao centavo, com meio centavo para cima. Só há simulação e salvamento a partir de três compras distintas. É uma convenção conservadora deste projeto.
- **Revisão.** A partir de quatro compras usamos quartis inclusivos. Valores fora de `[Q1 − 1,5 × (Q3 − Q1), Q3 + 1,5 × (Q3 − Q1)]` recebem aviso. Permanecem na conta até exclusão humana justificada. A [IN SEGES/ME nº 65/2021, arts. 1º, 3º, 4º e 6º](https://www.gov.br/compras/pt-br/acesso-a-informacao/legislacao/instrucoes-normativas/instrucao-normativa-seges-me-no-65-de-7-de-julho-de-2021) trata de âmbito, documentação, condições e métodos. Verifique a regulamentação aplicável ao órgão e ao processo.

## Repetir a conferência fora da instalação

**Baixar CSV** inclui todas as linhas, tratamento, justificativas e identificadores. Importe as colunas de identificação como texto para que uma planilha preserve os 22 dígitos de `id_compra_item`. Para outra pessoa repetir a conta, use **Exportar JSON** na memória salva. Esse arquivo completo é diferente do pequeno recorte de filtros da página pública. Verifique se as notas podem ser compartilhadas.

O [verificador independente](../tools/conferir_precos.py) usa só Python 3 e funciona sem rede. Copie o SHA-256 da memória exibido no Núcleo por um canal confiável e passe-o como segundo argumento.

```sh
python3 tools/conferir_precos.py mirante-memoria-6.json "$SHA256_DA_MEMORIA"
```

O script confere os identificadores do conteúdo e do lote e recalcula a mediana e o total a partir das linhas aceitas. A autoria e o horário de salvamento ficam fora do resumo criptográfico do conteúdo. O SHA-256 permite detectar divergências contra uma cópia confiável. A comprovação de autoria, a correção do cadastro original e a adequação das exclusões exigem revisão separada.

## Comparar assistentes em português

Em **IA → Laboratório de IA** (`/ia/laboratorio`), selecione a memória e **Testes e versões**. Há dois conjuntos iniciais, além de perguntas próprias. Para reproduzir o teste extra, baixe [este JSON](https://raw.githubusercontent.com/untoldstoriesai60-cmd/mirante/main/docs/exemplos/perguntas-precos.json), use **Abrir perguntas**, confira cada resposta esperada e clique em **Executar e guardar**. Troque o modo e repita. A comparação exige a mesma memória, perguntas na mesma ordem e mesmo gabarito. Clique em cada resultado para ver o texto e as referências.

![Comparação do assistente básico com o híbrido](../site/assets/img/mirante-laboratorio.png)

| Modo | Como escolhe a consulta |
| --- | --- |
| Regras PT-BR | Procura termos conhecidos. Funciona sem modelo e sem internet com os lotes locais. |
| Ollama · básico | Solicita uma categoria em JSON a um modelo configurado pelo operador. |
| Híbrido · regras + Ollama | Resolve termos como “total de processos” com regras locais. Usa o modelo com exemplos para as perguntas restantes. |

Os três modos verificam limites antes da consulta, inclusive algarismos, alegações de fraude e pedidos explícitos de comparação entre cidades. Essa triagem por padrões pode recusar perguntas válidas ou deixar passar formulações ambíguas. O modelo só escolhe entre preço mediano, extremos, total, exclusões, alertas, cobertura e fora de escopo. Saída inválida conta como falha, mesmo quando a resposta esperada é uma recusa. Não há ação de escrita do modelo. O servidor monta a resposta com dados salvos e exibe até 12 referências por resposta. Confira a categoria e a unidade antes de usar um número.

O modelo recebe as instruções e o texto da pergunta. Revise o endereço do Ollama e evite informações pessoais. Se configurado para um servidor externo, o texto segue para ele. As perguntas avulsas não entram no histórico de execuções. **Baixar perguntas** exporta somente perguntas e gabarito. **Exportar execução** inclui resultados, referências e metadados do projeto. A importação de perguntas aceita de 1 a 8 casos em JSON de até 32 KB e só preenche o formulário.

Para usar um modelo pequeno no perfil Compose, com acesso à internet no primeiro download, execute na raiz do repositório.

```sh
OLLAMA_MODEL=qwen2.5:1.5b docker compose --profile ai up -d --build
```

No backend sem Compose use `MIRANTE_OLLAMA_MODEL` e `MIRANTE_OLLAMA_URL`. O padrão permanece `qwen2.5:7b`. A impressão digital da configuração identifica instruções, regras e versão lógica. O nome do modelo é registrado separadamente. Para repetir um ensaio rigoroso guarde também o resumo dos pesos, o ambiente de execução e o commit.

### Ensaio local de 12/12/2026

Ollama 0.40.22 em CPU, Qwen2.5 1.5B Q4_K_M, temperatura zero. Pesos identificados no Ollama por `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. As perguntas foram elaboradas durante o desenvolvimento. O acerto indica que a categoria coincidiu com o gabarito.

| Bateria de oito perguntas | Regras PT-BR | Básico | Híbrido |
| --- | ---: | ---: | ---: |
| Outras formulações, usadas para ajustar os termos | 8 | 6 | 8 |
| [Perguntas adicionais](exemplos/perguntas-precos.json), primeira passagem | 4 | 7 | 8 |
| Perguntas adicionais após a regra de comparação geográfica | 4 | 8 | 8 |

Na primeira linha, o básico confundiu a contagem de processos com custo e recusou “referência unitária”. O híbrido resolveu duas expressões por terminologia, uma por limite de escopo e cinco com o modelo. Na segunda linha, o básico tratou uma comparação municipal como custo. Após a mudança, duas perguntas foram barradas e seis foram enviadas ao modelo em ambos os modos. A terceira linha é uma regressão sobre perguntas já vistas. Esses números não estimam a qualidade em produção. Falta testar perguntas inéditas de equipes de compras, inclusive pedidos ambíguos e erros de unidade.

### Testar a busca do Assistente

Em **IA → Avaliações** (`/ia/avaliacoes`), escolha até cinco perguntas e indique a série e a entidade esperadas. **Executar testes** faz uma conferência temporária. **Executar e salvar no projeto** preserva resultados, data, evidências e posições. Compare execuções do mesmo conjunto observando se a própria observação mais recente mudou. Essa avaliação é de recuperação de evidências e funciona sem Ollama.

## Operação e acesso

Com autenticação habilitada, o projeto delimita o acesso. Leitores podem consultar o histórico, simular e fazer perguntas por regras. A coleta, o salvamento, as baterias e o uso do modelo exigem escrita no projeto. O usuário de automação não pode usar as rotas de pesquisa. Em modo local sem autenticação, mantenha o serviço restrito à máquina de teste. Os estudos e as execuções são novos registros, sem edição por essas rotas. Defina retenção e acesso às cópias exportadas antes de qualquer piloto.

A API tem o prefixo `/api/projects/{project_id}/research`. Veja `/docs` na instalação. `POST /lots` captura um lote, `POST /preview` calcula, `POST /studies` refaz o cálculo para salvar e `POST /studies/{id}/ask` e `/test` consultam uma memória. `POST /retrieval` guarda uma avaliação de indicadores. `GET /history/{kind}` aceita `lot`, `study`, `trial` ou `retrieval`, em páginas de até 50, com `before` para as anteriores. Acrescente `/{id}` para os detalhes.

Para atualizar deliberadamente a edição pública, instale o ambiente de desenvolvimento e execute na raiz. O primeiro comando acessa dados oficiais e substitui a amostra de referência. O segundo gera o site a partir da amostra local. Ao trocar a edição, revise os números, os testes, o guia e as capturas. O SHA-256 de cada resposta HTTP e o do lote normalizado têm escopos diferentes. Os corpos HTTP brutos não são publicados.

```sh
backend/.venv/bin/python tools/precos.py
backend/.venv/bin/python tools/mostruario_precos.py
make test-backend
make test-ui
```
