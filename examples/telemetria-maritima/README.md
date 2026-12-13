# Telemetria marítima

Uma boia fictícia mede altura das ondas, vento e temperatura da água a cada dez minutos, das 06h às 18h. O ensaio reproduz o que o receptor sabe durante uma falha e quanto do histórico consegue recuperar. A série sintética é idêntica a cada execução.

## Como testar

Na raiz do repositório, gere um único HTML com Python 3, sem instalar dependências.

```sh
python3 examples/telemetria-maritima/exportar.py > mirante-maritimo.html
```

Abra o HTML no navegador. Ele inclui a fonte, o desenho e os scripts e funciona sem internet.

1. Às 10h50, a boia já coletou 30 pacotes. O receptor conhece 24. A última medição disponível é das 09h50.
2. Clique em **Ver retorno às 11:00**. A fila entrega quatro pacotes antigos, além da leitura atual. Dois foram perdidos. Marque **Só pacotes afetados** para verificar o horário de cada um.
3. Altere **Memória da boia** para seis pacotes. O simulador repete o ensaio desde as 06h com a nova capacidade. O receptor recebe todas as 31 leituras.
4. Exporte o CSV para comparar as execuções. O arquivo inclui todas as coletas até o horário selecionado, mesmo com o filtro da tabela ativo.

A faixa sombreada indica a janela de falha. Os símbolos da fila e das perdas mostram o que ocorreu na origem. A linha une apenas medições consecutivas já recebidas. A fila descarta o pacote mais antigo quando enche e transmite tudo no instante da reconexão. Pacotes sem entrega têm recepção e atraso vazios no CSV.

## Limites e referência

O [PNBOIA do Centro de Hidrografia da Marinha](https://www.marinha.mil.br/chm/dados-do-goos-brasil/pnboia) é uma referência pública para o contexto oceanográfico. As frequências, capacidades e medições deste exemplo são fictícias. O ensaio é independente, sem vínculo institucional. Ele não usa dados do programa nem reproduz a física do enlace, protocolos de equipamentos ou a precisão de instrumentos.

Para verificar o modelo com Node.js 22 ou superior, execute na raiz do repositório

```sh
node --test examples/telemetria-maritima/modelo.test.cjs
```
