# Quadro operacional

O quadro operacional (**Defesa → Quadro operacional**, `/defesa/cop`) mostra no globo 3D aeronaves, embarcações, unidades, satélites, eventos ambientais, áreas e rotas, em tempo real ou em qualquer instante passado.

O quadro serve à consciência situacional, à defesa civil, à logística, ao monitoramento ambiental e de fronteira e a busca e salvamento. Ele não designa alvos, não associa efetores e não comanda sensores ou armamento.

O módulo faz parte das edições `completa` e `defesa` e só pode ser ligado em instalações do segmento governo. Veja [Governo e empresas](comercial.md).

## Tela

- **Barra de ferramentas:** Selecionar, Área, Rota, Medir, Seguir, 2D ou 3D, Plantão, Capturar e Atualizar.
- **Painel esquerdo:**
  - **Camadas:** liga e desliga as camadas.
  - **Buscar:** encontra trilhas e áreas por indicativo, nome, MMSI, ICAO24 ou nome da área.
  - **Histograma:** mostra a quantidade de observações no tempo.
  - **Fontes:** estado de cada conector.
- **Painel direito:**
  - **Seleção:** ficha do objeto escolhido.
  - **Alertas:** fila de alertas.
  - **Rotas:** planejamento e aprovação.
  - **Coleta:** pedidos de observação por satélite.
- **Linha do tempo:** fica na base da tela. Escolha um instante, toque o histórico em velocidades de 1× a 1 h/s ou volte para **Ao vivo**. Instantes futuros mostram a previsão das órbitas.

### Atalhos

| Tecla | Ação |
| --- | --- |
| S | Selecionar |
| D | Desenhar área |
| R | Desenhar rota |
| M | Medir distância |
| Enter | Concluir desenho |
| Backspace | Desfazer o último ponto |
| F | Seguir o objeto selecionado |
| L | Voltar ao vivo |
| Espaço | Tocar ou pausar o histórico |
| Esc | Cancelar a ferramenta |

### Camadas

| Grupo | Camadas |
| --- | --- |
| Trilhas | Aeronaves; Embarcações; Unidades, veículos e sensores; Rastros |
| Espaço | Satélites; Traço da órbita; Faixa imageada ou horizonte |
| Eventos | Focos de calor (INPE); Alertas de desmatamento (DETER); Sismos; Eventos naturais |
| Áreas | Áreas, geocercas e exclusões; Terras indígenas; Unidades de conservação; Rotas planejadas; Divisas estaduais |

## Fontes

| Conector | O que traz | Configuração |
| --- | --- | --- |
| `opensky_estados` | Aeronaves com transponder (OpenSky Network) | Opcional: `MIRANTE_OPENSKY_CLIENT_ID` e `MIRANTE_OPENSKY_CLIENT_SECRET` para cotas maiores |
| `aisstream` | Embarcações com AIS | `MIRANTE_AISSTREAM_KEY` |
| `celestrak_satelites` | Elementos orbitais (OMM) dos satélites de interesse para o Brasil | Parâmetro `nomes` para buscar por nome, por exemplo `SENTINEL-1,CBERS` |
| `deter` | Alertas de desmatamento do INPE | — |
| `inpe_queimadas` | Focos de calor do INPE | — |
| `camadas_referencia` | Terras indígenas e unidades de conservação | — |

Configurações principais:

- `MIRANTE_COP_REFRESH_SECONDS`: intervalo das coletas ao vivo, em segundos. Zero desliga.
- `MIRANTE_COP_LIVE_CONNECTORS`: conectores coletados ao vivo. O padrão é `["opensky_estados"]`.
- `MIRANTE_COP_KEEP_DAYS`: dias de histórico de posições. O padrão é 7.

### Enviar observações próprias

Sensores, rádios e rastreadores de viaturas podem enviar posições direto. Use `POST /api/cop/observacoes` com até 5.000 itens por requisição. É preciso ter o papel de analista.

```json
[
  {"id": "viatura-12", "kind": "veiculo", "t": "2026-12-13T14:05:00Z", "lat": -1.45, "lon": -48.49,
   "speed": 42, "heading": 90, "label": "Viatura 12 · Defesa Civil", "markings": ["RESERVADO"]}
]
```

- `kind` aceita `aeronave`, `embarcacao`, `unidade`, `veiculo` ou `sensor`.
- `static` e `live` guardam campos extras.
- `entity_id` liga a trilha a um objeto da ontologia.
- Você só pode aplicar marcações que já possui.

## Alertas

Alguns alertas nascem quando chega uma posição. Outros saem de verificações periódicas do servidor.

| Alerta | Quando |
| --- | --- |
| Transponder | A aeronave transmite o código 7500, 7600 ou 7700 |
| Entrada em área e Saída de área | A trilha cruza uma geocerca |
| Lacuna AIS | A embarcação fica sem posição AIS por mais de 60 minutos |
| Permanência | A trilha fica numa área com a regra de permanência por mais tempo que o limite |
| Encontro no mar | Duas embarcações lentas ficam a menos de 500 m por 30 minutos, longe de portos conhecidos |
| Ambiental | Um foco de calor ou alerta DETER cai dentro de uma área cadastrada no quadro |

Cada alerta começa como novo e passa para em análise. Ele termina como resolvido ou descartado, e para isso exige uma nota.

## Rotas

Desenhe uma rota com **R**, escolha o modo (aéreo, marítimo, fluvial ou terrestre) e salve. O fluxo é este:

1. **Rascunho:** quem cria edita a rota.
2. **Em revisão:** outra pessoa analisa.
3. **Aprovada:** quem aprova não pode ser quem criou ou editou por último. Se a rota cruza uma área de exclusão, a aprovação exige uma nota de pelo menos 10 caracteres com a autorização.
4. **Executando**, depois **Concluída** ou **Suspensa**.

Ao aprovar, o Mirante calcula a distância, o rumo, o tempo e a chegada de cada trecho, além das áreas cruzadas.

## Pedidos de observação por satélite

O Mirante estima passagens com dados orbitais. A previsão não garante uma aquisição. Na ficha de uma área de interesse, escolha a pergunta:

- desmatamento;
- fogo;
- alagamento;
- embarcações;
- mudança.

O **plano** lista as passagens dos próximos dias que servem para a pergunta:

- **Passagens estimadas:** satélite, sensor, horário e se é dia ou noite. Uma passagem óptica à noite só conta para fogo, pelas bandas térmicas.
- **Primeira passagem útil** de cada tipo de sensor e a revisita média.
- **Evidências que já existem na área:** focos, alertas DETER e trilhas.
- **Catálogos para baixar as imagens.**

Clique no alvo de uma passagem para levar o globo àquele instante, com o satélite e a faixa imageada.

### Comparar o acervo

Escolha a **cobertura mínima** da área (padrão de 90%) e o máximo de **nuvens** (60%). A data opcional limita a pesquisa do acervo, sem mudar a janela futura do plano. **Buscar cenas** consulta os 15 dias que terminam na data indicada em UTC. Sem data, a busca termina no momento atual.

O catálogo STAC do INPE reúne Sentinel-1 e 2, CBERS-4 e 4A, Amazônia-1 e Landsat. O Mirante consulta até dez páginas de 100 itens e avisa se o resultado ficou parcial. Cada combinação de coleção e identificador aparece uma vez.

- **Ver no globo** destaca a interseção entre a cena e a área. No celular, use **Voltar às cenas** para retomar a lista com os mesmos filtros. A cobertura usa a área da interseção dividida pela área total, em projeção equivalente EPSG:6933. Um bloco parcial pode complementar outro.
- **Medir nuvens** está disponível para analistas em imagens Sentinel-2 L2A com máscara SCL no INPE. O servidor baixa a máscara sob demanda, verifica o SHA-256 quando disponível e processa o recorte em memória. O download está limitado a 16 MiB e há até duas medições simultâneas por processo.
- A medição conta nuvens e cirros (classes 8, 9 e 10) entre os pixels com dados no recorte. A classe 0 fica fora da conta. A sombra (3) aparece à parte. O percentual de área com dados estima a fração do polígono com pixels classificados. Uma pequena diferença em relação à cobertura geométrica é normal.
- Após medir, **Ver no globo** exibe uma prévia da classificação. A medição usa a grade original de 20 m. A classe água inclui rios e lagos permanentes e não permite concluir, por si só, que houve inundação.
- **Para revisão** indica que a cena passou pela triagem. Um bloco com máscara disponível aguarda a medição. Nas demais cenas ópticas, a triagem usa o percentual do bloco quando disponível. Sem geometria ou informação de nuvem, a qualidade fica pendente. O radar dispensa o critério de nuvem e ainda requer cobertura suficiente e interpretação humana.

### Conferir duas imagens

Em **Seleção**, escolha a pergunta ambiental e use **Buscar cenas → Comparar imagens**. A opção aparece para analistas quando há capturas Sentinel-2 L2A com classificação e cobertura da área. O painel mantém a pesquisa e o enquadramento ao alternar entre Seleção e Coleta. Trocar de área abre uma nova consulta. Recarregar a página descarta a pesquisa avulsa.

1. Escolha uma data. **Cor natural** mostra a prévia do produto TCI do INPE. **Classes SCL** mostra a classificação da superfície. As duas prévias usam os limites da área. O norte fica acima. Partes transparentes indicam o exterior da área ou falta de dados.
2. Em **Cortina**, arraste o separador verde ou use as setas esquerda e direita com o separador em foco. A roda ou os botões de zoom ampliam as duas vistas. Arraste para mover as imagens juntas. A ampliação preserva o nível de detalhe da prévia.
3. Use **Fixar referência** e escolha outra data na lista ou na linha do tempo. Compare cores ou classes. Se faltar o TCI, a comparação continua com as classes disponíveis. **Soltar referência** volta à comparação de uma captura com sua classificação.
4. **Ver no mapa** mostra a cena atual sobre a cidade e ajusta o relógio ao instante da captura. **Ao vivo** retoma o relógio do mapa. A aquisição permanece identificada como **Arquivo**. Consulte a hora da busca e os identificadores em **Fonte e integridade**.
5. A linha branca de **Medir** é uma régua. Clique nos pontos e mova o ponteiro para ler a distância acumulada e o rumo do último trecho. **Esc** limpa a medição.

A cor natural usa bandas com resolução original de 10 m. O servidor solicita intervalos de bytes do GeoTIFF oficial do INPE, com limite de 48 blocos de 256 KiB por leitura. A prévia de 512 × 512 é reprojetada e recortada para visualização. A medição de nuvens continua a usar os pixels originais da classificação a 20 m. Esses produtos não permitem reconhecer veículos individuais.

### Passagem de plantão

Escreva a conclusão e a verificação pendente, confira o destino e use **Guardar ficha**. Com uma referência e outra cena selecionada, as duas são guardadas. O servidor consulta as fontes novamente e compara a revisão da área, o SHA-256 da máscara original e, quando houver, o SHA-256 da prévia em cor. Divergências exigem nova medição.

Uma área vinculada a um projeto só admite fichas nesse projeto. Para uma área avulsa, escolha sua conta ou um projeto onde tenha permissão de edição. A ficha preserva a pergunta, a geometria, os critérios, os identificadores de catálogo, as datas, as medições e as prévias. O acesso depende do projeto ou da conta e das marcações da área atual e da ficha. Com autenticação desligada, todas as sessões usam a conta local.

**Plantão** mostra as 50 fichas mais recentes disponíveis para a conta. O link de uma ficha exige o mesmo acesso. Reabrir usa a cópia guardada, inclusive se o catálogo mudar. Se a área for editada, a ficha avisa e conserva a versão de origem. Analistas autorizados podem acrescentar notas com autor e hora. Em caso de edição concorrente, use **Atualizar fichas** antes de reenviar. Essas fichas são independentes dos pedidos de coleta e das ocorrências de usinas.

### Vídeo no dispositivo

Em **Plantão → Vídeo local**, **Usar câmera local** solicita permissão ao navegador em HTTPS ou localhost. A câmera fornece somente vídeo. **Encerrar**, sair da aba ou fechar o painel interrompe o fluxo. **Abrir arquivo** reproduz uma gravação compatível com o navegador. Durante a revisão de trânsito, **Marcar veículo** registra manualmente o instante. Clique na marcação para rever o quadro ou desfaça a última. A câmera e o arquivo permanecem no dispositivo. A troca de fonte ou a saída da aba limpa as marcações e encerra a sessão. O vídeo e a contagem ficam separados do mapa e das fichas.

### Exemplo histórico do Guaíba

Use um polígono retangular entre as longitudes −51,30 e −51,10 e as latitudes −30,10 e −29,90. Escolha **Áreas alagadas e cheias**, termine a busca em **15/05/2024** e compare os blocos de 08/05. No catálogo consultado em 13/12/2026, o bloco 22JDM cobria toda a área e tinha 72,34% de nuvens no bloco e 4,71% no recorte. O bloco 22JDN cobria apenas 8,82%. Reprocessamentos do catálogo podem mudar esses valores.

Fontes e atribuição. [INPE, Brazil Data Cube](https://data.inpe.br/bdc/stac-spatiotemporal-asset-catalog/), [classificação Sentinel-2 SCL](https://custom-scripts.sentinel-hub.com/custom-scripts/sentinel-2/scene-classification/) e [termos Copernicus](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). Contains modified Copernicus Sentinel data 2024.

### Acompanhar o pedido

Registre o pedido e abra a aba **Coleta**. O servidor confere os pedidos planejados a cada 3 horas por padrão. **Conferir catálogo** antecipa a consulta. A janela começa no planejamento mais recente. O servidor verifica publicações tardias por até 48 horas depois do fim da janela, mantendo o intervalo original das aquisições. **Replanejar** inicia nova janela e preserva as entregas anteriores. Imagens de outra origem entram como entrega manual.

Nas entregas do pedido, o Mirante guarda o resultado de **Medir nuvens** e registra a análise no histórico. No acervo avulso, use **Guardar ficha** para preservar uma medição além da pesquisa aberta. A chegada de uma cena não muda mais o estado do pedido. O analista revisa as evidências, escreve uma conclusão e usa **Marcar atendido**. Para cancelar também é preciso justificar. Pedidos antigos mantêm o estado anterior.

### Privacidade das consultas

A busca e a conferência de pedidos enviam a geometria da área para o catálogo configurado em `MIRANTE_STAC_URL`. Para trabalhar sem essa transmissão, defina `MIRANTE_STAC_URL=` (vazio). Para usar um índice interno, indique a URL de um serviço compatível com as coleções e a paginação POST do INPE. A medição SCL fica disponível apenas na configuração do catálogo oficial. Use `MIRANTE_LOCAL_MAPS=true` para evitar as miniaturas externas do painel e os mapas externos. Essa opção isolada não bloqueia consultas STAC. Defina `MIRANTE_OBSERVATION_CHECK_MINUTES=0` para desativar somente a conferência periódica.

## Exercício

**Iniciar exercício** cria trilhas, áreas e alertas simulados com o prefixo `[EXERCÍCIO]`. O quadro mostra uma faixa de aviso enquanto houver dados simulados na tela. **Encerrar exercício** apaga as trilhas, os alertas e as áreas simulados.

## Limites

- Não há designação de alvo, associação de efetores, comando de sensores ou armamento.
- Os pedidos de observação não programam satélites. Mostram o que vai passar e o que já foi imageado.
- Nuvens limitam os sensores ópticos. O radar do Sentinel-1 é a alternativa.
- A busca de satélites por nome no CelesTrak foi testada só com respostas simuladas.
- A precisão das posições depende de cada fonte. AIS e transponder podem ser desligados ou falsificados.
