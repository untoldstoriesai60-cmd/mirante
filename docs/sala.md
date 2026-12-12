# Mirante Defesa · Sala de situação

[Experimentar a sala](https://mirante-gilt.vercel.app/defesa/sala/) · [Caderno ilustrado em PDF](../site/assets/docs/mirante-defesa.pdf) · [Ver demonstração legendada](https://mirante-gilt.vercel.app/assets/video/sala-cedro.mp4) · [Plano de exemplo](exemplos/plano-cedro.json) · [Estudo das interfaces](pesquisa-defesa.md)

**Exercício de mesa para defesa civil.** Uma cheia fictícia afeta o Vale do Cedro. Cinco abrigos precisam dividir uma reserva de vagas e kits de higiene. Duas contagens de pessoas ficam ausentes. A equipe precisa explicar o que sabia em cada horário e entregar um boletim que outra pessoa possa conferir.

![Sala com cinco abrigos, duas faltas de vagas e uma contagem pendente às 18h](../site/assets/img/mirante-sala.png)

## Exercício por turnos

[Comece pelo primeiro informe](https://mirante-gilt.vercel.app/defesa/sala/?turnos=1) para jogar sem conhecer os próximos acontecimentos. No HTML offline, use **Por turnos** com o plano vazio. Na instalação, use o mesmo botão ou acrescente `?turnos=1` à rota da sala. Peça que um colega receba o boletim antes de ler o roteiro abaixo.

1. Escolha um abrigo e confira a ficha. A equipe pode aplicar reforços, retirá-los ou reservar tudo para depois. Selecione **Boletim** para discutir lacunas.
2. Use **Fechar turno** e **Confirmar e avançar**. As decisões anteriores passam a ser somente para leitura. Ao longo do exercício, os cálculos continuam carregando os saldos e as vagas dos turnos anteriores.
3. No nono horário, use **Concluir exercício**. Baixe o plano antes de experimentar alternativas no modo livre. **Sair dos turnos** também libera a edição e mantém as decisões.

O modo por turnos organiza uma atividade em sala. O arquivo local já contém o cenário inteiro. O JSON preserva as decisões, sem guardar a posição do exercício ou certificar o que o participante viu. Ao reabrir o JSON, o modo é livre.

## Roteiro para duas equipes no modo livre

1. **Reconstrução.** Abra **Defesa → Sala de situação** (`/defesa/sala`). Na demonstração pública, a mesma sala funciona sem login. Volte ao início da linha do tempo e use **Reproduzir**. Acompanhe os nove horários, das 06h do primeiro dia às 06h do terceiro. Em notebooks, use **Telão** para acompanhar o grupo. Saia com Esc ou **Sair do telão**.
2. **Conferência.** Pare em **D1 · 18h**. Selecione a Escola Lagoa no mapa ou na lista. A contagem anterior foi de 47 pessoas, mas a atual está ausente. O almoxarifado continua informando as saídas de kits. Com quatro contagens, há uma falta conhecida de 27 vagas. A quinta unidade pode ter uma falta adicional.
3. **Decisão.** Selecione o Ginásio Central e abra **Origem e cálculo**. Para 142 pedidos de vaga, a capacidade inicial é 120. Para 35 pedidos de kit, há 20 kits disponíveis. Em **Meu plano**, escolha dois módulos e dois lotes, selecione “Procura por vagas” e use **Incluir no plano**. O reforço efetivo nesse horário é de 20 vagas e 20 kits. A falta conhecida na rede passa de 27 para 7 vagas e de 18 para 3 kits. Os cinco kits restantes no ginásio seguem para o turno seguinte.
4. **Comparação.** Alterne entre **Referência** e **Meu plano** no mesmo horário. Em **Plano**, veja o impacto nas 48 horas. Reabra uma decisão para alterá-la ou retire-a para liberar a reserva. **Desfazer** recupera até 50 alterações nesta sessão.
5. **Passagem de turno.** Às 12h do primeiro dia, use **Boletim → Baixar boletim**. Repita às 18h. O primeiro arquivo exclui a decisão das 18h. O segundo apresenta o reforço e a lacuna da Escola Lagoa. Abra um informe para retornar ao local correspondente.
6. **Revisão.** Entregue o boletim à segunda equipe. Peça que explique a situação sem receber o plano completo. Entregue então o JSON do plano para repetir o exercício. Em **Plano → Baixar revisão das 48 h**, confira o efeito de um atraso e escolha o que debater.

## Como conferir um boletim recebido

Abra o JSON em **Abrir plano**, entre em **Boletim** e use **Conferir boletim TXT** no modo livre. A sala lê localmente até 16 KiB, confere a edição e identifica o horário e o tipo de boletim. A tela passa ao horário do documento. O comparador aceita quebras de linha do Windows e do Unix e uma quebra final opcional. Uma diferença de redação também aparece como divergência.

- **Plano** compara as decisões até o horário do arquivo e seus efeitos, sem avaliar os próximos turnos.
- **Referência** compara somente o cenário sem reforços, mesmo com um plano aberto.
- **Divergência** mostra a primeira linha diferente e o conteúdo esperado. No exemplo das 18h, troque `saldo 5.` por `saldo 4.` na linha do Ginásio Central. A sala identifica a linha 7. A comparação não altera as decisões.

O resultado atesta apenas que aquele texto é compatível com o cálculo local. Não autentica o autor, não assina o documento e não distingue uma edição manual do texto de um plano aberto por engano.

## Como interpretar os números

| Indicador | Sem reforço | Plano de exemplo | Reforços 6 h depois |
| --- | ---: | ---: | ---: |
| Pico conhecido de vagas em falta | 61 | 41 | 41 |
| Pedidos de kit sem atendimento nas 48 h | 74 | 54 | 62 |
| Kits em estoque no encerramento | 13 | 13 | 21 |
| Horários com falta de kits | 6 | 6 | 6 |

O mesmo reforço, atrasado, deixa oito pedidos adicionais sem atendimento e oito kits adicionais nos estoques finais. O pico de falta de vagas permanece em 41 nos dois planos, embora a falta às 18h mude. Por isso, compare os horários e os abrigos individualmente.

- **Vagas.** Cada contagem expressa a procura total naquele instante. A falta em um abrigo é o maior valor entre zero e a procura menos a capacidade. A soma considera somente os abrigos com contagem nesse horário. Uma vaga sobrando em outro local não compensa essa falta. Não há identificação individual, fluxo de deslocamento ou soma de pessoas entre horários.
- **Kits.** O estoque inicial, a entrega prevista e os lotes de reforço formam o disponível. Distribui-se o menor valor entre disponível e pedidos. Apenas o estoque excedente passa ao próximo horário. Um pedido sem atendimento expira. A simulação não acompanha retornos.
- **Reserva.** São cinco módulos de dez vagas e oito lotes de dez kits. O módulo permanece no abrigo a partir da decisão. Cada unidade tem um limite de módulos. A reserva livre desconta o plano inteiro, inclusive decisões futuras. Editar uma decisão substitui a anterior daquele local e horário. O modelo não considera tempo de montagem nem transporte entre abrigos.
- **Atraso.** O navegador move todos os reforços seis horas para a frente e recalcula as nove posições. Um reforço que passaria do fim da janela fica fora do cálculo. As entregas regulares não mudam. Esta comparação é uma análise de sensibilidade.
- **Cobertura.** Faltam a Escola Lagoa em D1 às 18h e o Centro Horizonte em D2 às 12h. Asteriscos marcam cobertura parcial. ND no CSV indica dado ausente. No modo livre, a linha do tempo exibe o roteiro completo, inclusive acontecimentos posteriores ao horário selecionado. O boletim respeita o corte temporal.
- **Mapa.** As posições são esquemáticas, sem coordenadas geográficas. O nível simulado do rio controla apenas a largura da faixa ilustrada. A procura e os estoques vêm de séries fixas. Não há previsão hidrológica, cálculo de área atingida, alerta oficial ou despacho. Use exclusivamente para capacitação.

## Arquivos e uso offline

Em **Baixar sala offline**, salve o HTML portátil. Abra-o com JavaScript habilitado e sem precisar de um servidor. **Baixar plano** salva as decisões separadamente. O HTML sempre abre o cenário original. O JSON da [oficina de kits](defesa.md) pertence a outro exercício.

| Arquivo | Escopo e uso |
| --- | --- |
| `mirante.abrigo/v1` | Edição por SHA-256 e decisões ordenadas por instante e abrigo. Aceita até 16 KiB e 45 entradas, uma por abrigo e horário. Campos extras, valores inválidos, reservas insuficientes e edições diferentes são rejeitados. |
| CSV | 45 linhas. Contagens, estoque, entradas do plano, distribuição, faltas e valores de referência. Importar com separador ponto e vírgula. |
| Boletim TXT | Situação do turno, contagens ausentes, saldo de kits e decisões aplicadas até o corte. Respeita a escolha entre referência e plano. |
| Revisão TXT | Análise das 48 horas, com o histórico de reforços, as lacunas e o cenário de atraso. |

## Instalação com projetos

Em **Registrar no projeto**, o servidor confere as decisões com o [cenário instalado](../backend/app/seed/cedro.json) e refaz o cálculo. Um plano vazio não gera registro. Planos idênticos no mesmo projeto são rejeitados. O resumo SHA-256 identifica o conteúdo, sem comprovar autoria. Os arquivos de intercâmbio não levam a identidade dos usuários.

Abra **Planos e turnos** (`/defesa/turnos`). Confira o cálculo, marque as lacunas como lidas e escolha uma conclusão. Um pedido para rever capacidade, kits ou contagens exige um novo plano. **Reabrir como cópia** permite iniciar a revisão mantendo o anterior. Depois de aceito, o plano pode ter o recebimento confirmado. Atualize os registros para ver mudanças de outros usuários.

- Com autenticação, a pessoa que elaborou o plano não pode revisá-lo. A conta que revisou não pode confirmar o recebimento. O autor pode receber o plano após revisão por outra conta.
- Sem autenticação, as confirmações são individuais. Não demonstram separação de funções. A leitura e a gravação respeitam o projeto. Contas somente de leitura podem simular e baixar arquivos. A conta de automação não participa.
- As rotas em `/api/projects/{project_id}/shelter-plans` servem a edição (`/scenario`), o histórico, o registro, os detalhes, a revisão (`/{id}/review`) e o recebimento (`/{id}/receive`). Operações concorrentes usam a versão do registro. Reabra o plano em caso de conflito.

## Manutenção

O cenário e o motor do navegador alimentam o HTML e a instalação. Depois de editar os arquivos em `frontend/src/defesa` ou a edição do cenário, regenere a página. Atualize o plano de exemplo e verifique também os números e os materiais de treinamento. Uma edição nova produz outra identificação. Guarde os HTMLs anteriores para reproduzir exercícios antigos.

```sh
python3 tools/sala.py
make test-backend
make test-ui
```

O teste de interface compara o cálculo do navegador com o do servidor para as cinco unidades nos nove horários. A API testa a conservação do estoque, a cobertura, o isolamento entre projetos, as permissões, a concorrência por versão e o recebimento.
