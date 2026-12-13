# Monitor ambiental

Abra **Atlas → Monitor ambiental** em `/atlas/monitor-ambiental`. O navegador consulta as fontes públicas quando a tela abre e a cada 60 segundos enquanto a aba está visível. Não é preciso cadastrar chaves. Se a instalação usar `MIRANTE_LOCAL_MAPS=true`, o monitor começa desconectado. **Atualizar** solicita uma rodada e **Conectar** inicia as consultas periódicas. **Pausar** interrompe o agendamento. Trocar uma estação solicita os dados correspondentes mesmo com o agendamento pausado, depois da primeira consulta.

## O que o monitor recebe

| Painel | Fonte | Leitura |
| --- | --- | --- |
| Boias fundeadas | [API pública REMObs](https://api-boias.remobs.com.br/public/moored/stations) usada pelo [mapa do PNBOIA](https://pnboia-brasil.github.io/pnboia-mapa/) | Estações com estado `FUNDEADA`, local e horário do último dado publicado. O catálogo inclui estações fora do Brasil. O acesso aos valores oceanográficos dessas boias exige credenciais e fica fora desta integração. |
| Tempo no Brasil | [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/json/current.py?help), rede BR__ASOS | Última observação de temperatura, vento e ponto de orvalho de Campinas, Florianópolis ou Vitória. O horário vem de `utc_valid`. Os dados da estação podem levar uma hora ou mais para mudar. |
| Nível do mar | [NOAA CO-OPS](https://api.tidesandcurrents.noaa.gov/api/prod/) | Observação e previsão astronômica em San Juan (Porto Rico), Virginia Key ou Key West (Flórida), no mesmo referencial local MLLW. Os produtos têm intervalos de seis minutos, com atraso variável de publicação. |

O monitor não combina estações geograficamente diferentes. A hora do painel é a de Brasília. Os CSVs preservam os instantes em UTC. O dispositivo precisa estar com o relógio correto.

## Conferir um atraso

1. Na lista de boias, ajuste o limite em minutos e marque **Somente atrasos e lacunas**. Um horário ausente, inválido ou futuro aparece como **Sem horário**.
2. Escolha **Conferir**, registre uma nota e use **CSV da rede** para guardar a situação de todas as boias. O limite é uma regra de revisão local. Uma demora pode ocorrer na publicação e não comprova falha do equipamento.
3. Uma leitura com novo horário exige nova conferência se estiver fora do limite. O **Histórico desta sessão** preserva as últimas 300 mudanças, inclusive notas e falhas de consulta. Exporte antes de sair da tela. Os registros ficam na memória da aba e não são enviados às fontes nem compartilhados entre operadores.

## Conferir o nível do mar

Escolha a estação e a janela de 6, 12 ou 24 horas. Mova o ponteiro no gráfico ou use as setas no controle de horário para inspecionar as leituras. A janela termina na observação mais recente. Consulte a idade ao lado do horário antes de interpretar o gráfico.

A diferença em centímetros é `100 × (medido em m − previsto em m)`. O cálculo usa o mesmo instante UTC nas duas séries. A linha não atravessa lacunas maiores que seis minutos e o monitor não preenche dados ausentes com zeros. A série exportada inclui a [classificação e os indicadores de qualidade da NOAA](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html). Os valores preliminares estão sujeitos a revisão.

Os limites de atraso da maré e da estação meteorológica são de 18 e 90 minutos, respectivamente. Em caso de falha, uma mensagem identifica a fonte e o painel conserva a última resposta válida da mesma estação. O monitor é informativo e não emite avisos oficiais.

## Gerar o HTML independente

Com as dependências do frontend instaladas e Node.js 22.13 ou posterior, execute na raiz do repositório

```sh
node frontend/standalone/monitor.mjs /tmp/mirante-monitor-ambiental.html
node --experimental-strip-types --test frontend/tests/coastal.test.mjs
```

O arquivo reúne a interface, os scripts e as fontes tipográficas. As leituras exigem internet. A versão independente inicia as consultas ao abrir no navegador. As requisições vão diretamente aos provedores, sem cookies, token do Mirante ou cabeçalho de referência. Os provedores recebem o endereço IP do cliente. A instalação do Mirante e o arquivo independente compartilham o mesmo componente.

O comando `make test-ui` valida o modo local e a recuperação de falhas com respostas controladas no Chromium. Os dados de teste ficam fora do produto.
