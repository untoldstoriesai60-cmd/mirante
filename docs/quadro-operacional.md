# Quadro operacional

O quadro operacional (**Defesa → Quadro operacional**, `/defesa/cop`) mostra no globo 3D aeronaves, embarcações, unidades, satélites, eventos ambientais, áreas e rotas, em tempo real ou em qualquer instante passado.

O quadro serve à consciência situacional, à defesa civil, à logística, ao monitoramento ambiental e de fronteira e a busca e salvamento. Ele não designa alvos, não associa efetores e não comanda sensores ou armamento.

O módulo faz parte das edições `completa` e `defesa` e só pode ser ligado em instalações do segmento governo. Veja [Governo e empresas](comercial.md).

## Tela

- **Barra de ferramentas:** Selecionar, Área, Rota, Medir, Seguir, Capturar e Atualizar.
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

Satélites públicos não aceitam pedidos, então o Mirante planeja com o que vai passar. Na ficha de uma área de interesse, escolha a pergunta:

- desmatamento;
- fogo;
- alagamento;
- embarcações;
- mudança.

O **plano** lista as passagens dos próximos dias que servem para a pergunta:

- **Passagens úteis:** satélite, sensor, horário e se é dia ou noite. Uma passagem óptica à noite só conta para fogo, pelas bandas térmicas.
- **Primeira passagem útil** de cada tipo de sensor e a revisita média.
- **Evidências que já existem na área:** focos, alertas DETER e trilhas.
- **Catálogos para baixar as imagens.**

Clique no alvo de uma passagem para levar o globo àquele instante, com o satélite e a faixa imageada.

Registre o pedido. Ele segue os estados planejado, atendido e encerrado, ou cancelado. **Conferir** busca as cenas no catálogo STAC do INPE, que reúne Sentinel-1 e 2, CBERS-4 e 4A, Amazonia-1 e Landsat:

- Uma cena óptica só conta como útil se a nuvem ficar abaixo do limite do pedido.
- Uma cena de radar sempre conta como útil.
- O servidor confere os pedidos abertos a cada 3 horas (`MIRANTE_OBSERVATION_CHECK_MINUTES`).
- Imagens obtidas por outro meio entram como **entrega manual**.

## Exercício

**Iniciar exercício** cria trilhas, áreas e alertas simulados com o prefixo `[EXERCÍCIO]`. O quadro mostra uma faixa de aviso enquanto houver dados simulados na tela. **Encerrar exercício** apaga as trilhas, os alertas e as áreas simulados.

## Limites

- Não há designação de alvo, associação de efetores, comando de sensores ou armamento.
- Os pedidos de observação não programam satélites. Mostram o que vai passar e o que já foi imageado.
- Nuvens limitam os sensores ópticos. O radar do Sentinel-1 é a alternativa.
- A busca de satélites por nome no CelesTrak foi testada só com respostas simuladas.
- A precisão das posições depende de cada fonte. AIS e transponder podem ser desligados ou falsificados.
