# Cenários e premissas dos modelos

Veja também o [exercício de continuidade logística no RS](continuidade-logistica.md), com histórico por usuário e consulta local opcional.

Os três simuladores são **didáticos e transparentes**: servem para explorar sensibilidades e fazer perguntas do tipo "e se…?", não para produzir previsões oficiais. Todas as premissas estão em `backend/app/services/scenarios.py` e são devolvidas na resposta da API (`premissas`), para que cada resultado seja reprodutível.

Em **Cenários salvos**, use **Abrir cenário** para ver os parâmetros e o resultado armazenado sem executar novamente. A opção **Voltar ao simulador** abre o formulário para uma nova execução. Os cenários são globais na instância do Mirante.

## 1. Macro — choques de juros, câmbio, commodities e fiscal

**Entradas:** variação da Selic (p.p.), câmbio (%), commodities (%), impulso fiscal (p.p. do PIB), horizonte (meses), número de simulações e semente.

A simulação usa os últimos valores coletados do Banco Central e do Banco Mundial. A seção **Origem das premissas** identifica a data da observação ou marca **Valor de exemplo**. O campo `referencias` guarda a série e a data. A data é nula para exemplos. Resultados antigos podem não ter essa informação.

**Elasticidades (efeito em 12 meses):**

| Choque | IPCA (p.p.) | PIB (p.p.) |
| --- | --- | --- |
| +1 p.p. Selic | −0,30 | −0,30 |
| +10% câmbio | +0,80 | +0,20 |
| +10% commodities | +0,30 | +0,25 |
| +1 p.p. PIB de impulso fiscal | +0,20 | +0,40 |

Os efeitos não são instantâneos: cada canal entra com uma curva `1 − e^(−(m − defasagem)/τ)` (a Selic leva 6 meses para começar a afetar o IPCA e 3 meses para o PIB). Isso produz a trajetória central mês a mês.

**Incerteza:** em cada simulação de Monte Carlo, todas as elasticidades são multiplicadas por um fator `N(1; 0,3)` (mínimo 0,1). O resultado mostra as bandas p10, p50 e p90 do IPCA e do PIB.

**Limitações:** não há expectativas, regra de política monetária, nem interação entre choques além da soma linear. As elasticidades são ordens de grandeza próximas às discutidas na literatura brasileira, escolhidas para fins ilustrativos. Contribuições com modelos estimados (VAR, DSGE simplificado) são bem-vindas.

## 2. Logística — interrupção de nós

**Entrada:** lista de entidades a remover (portos, corredores, UFs).

**Método:** o grafo de relações vira um `networkx.Graph`. Para cada UF, calcula-se o porto mais próximo em número de saltos antes e depois da remoção. A saída lista as UFs afetadas, o novo porto de acesso, o aumento de saltos, as UFs que ficaram **isoladas** de qualquer porto e o número de componentes conexos.

**Limitações:** distância em saltos, não em quilômetros, custo ou capacidade. Os corredores do seed são uma simplificação da malha real.

## 3. Queimadas — estresse do risco

**Entradas:** multiplicador da intensidade de focos, limiar de score (padrão 30), número de simulações e semente.

Sem eventos nos raios e nas janelas de análise e sem dados meteorológicos para a UF, o ativo recebe `score: null` e o nível **sem dados**. Se nenhum ativo analisado tiver focos próximos, o cenário de queimadas retorna um aviso, uma distribuição vazia e quantidades nulas. Confira a cobertura antes de interpretar os resultados. A presença de algumas observações ainda pode indicar uma cobertura parcial.

**Score de risco de um ativo** (0–100, `services/risk.py`):

| Componente | Máximo | Regra |
| --- | --- | --- |
| Queimadas | 40 | `6·log2(1 + n) + FRP/250` para focos num raio de 50 km nos últimos 7 dias |
| Sismos | 25 | `Σ (M − 3,5) · 5 · (1 − d/500 km)` para sismos nos últimos 30 dias |
| Eventos naturais | 20 | 7 pontos por evento EONET num raio de 300 km |
| Clima | 15 | 5 pontos para cada: chuva > 10 mm, vento > 50 km/h, temperatura > 38 °C, umidade < 20% |

Níveis: baixo < 20 ≤ moderado < 45 ≤ alto < 70 ≤ crítico.

**Método:** só o componente de queimadas é estressado. Em cada simulação, o multiplicador efetivo é `multiplicador · lognormal(0; 0,25)`; conta-se quantos ativos ultrapassam o limiar. O resultado mostra a distribuição dessa contagem e a probabilidade de cada ativo ficar acima do limiar.

**Limitações:** focos de calor não são incêndios confirmados; proximidade não é exposição real. Use como triagem, não como avaliação de risco operacional.
