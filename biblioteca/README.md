# Biblioteca aberta do Mirante

| Arquivo | Uso |
| --- | --- |
| [ambulatorio.json](ambulatorio.json) | Importe em **Soluções setoriais → Importar extensão do projeto**. Define capacidade por dia, ações de medição e redistribuição, documentos e cadastros. |
| [coleta-soja.json](coleta-soja.json) | Abra **Workflow Studio → Modelos da biblioteca → Importar modelo salvo** ou use `client.save_view(modelo)` no SDK. Cria um pipeline compartilhado com aprovação, conector do IBGE e verificação de lote. Execute pelo Workflow Studio. |
| [clinica.type.json](clinica.type.json) | Um administrador pode criar o tipo global com `client.create_type(modelo)`. |
| [atende.link.json](atende.link.json) | Depois de instalar Clínica, use `client.create_link_type(modelo)` para definir sua relação com Município. |
| [Soluções padrão](../backend/app/seed/solutions.json) | Sete modelos incluídos. Exporte um pela interface ou selecione um objeto da lista para adaptar. |

Leia cada arquivo com `json.loads(Path(caminho).read_text(encoding="utf-8"))`. Confira os exemplos do [SDK Python](../sdk/python/). Use o importador de extensões para soluções setoriais. Aplicativos, painéis e pipelines têm importadores próprios em **Modelos da biblioteca**.

Para contribuir, envie um modelo em JSON pelo GitHub com descrição do problema, unidades, fonte, passos de teste e limitações. Revise os textos livres. Remova credenciais, identificadores pessoais e dados internos antes de compartilhar. A biblioteca aceita definições declarativas. Um [novo conector Python](../docs/conectores.md#como-escrever-um-conector) precisa de revisão e testes no código do servidor.


## Recorte do Atlas municipal

Use [para-sem-hospitais.json](para-sem-hospitais.json) em **Atlas → Atlas municipal → Abrir recorte**. O arquivo guarda a regra, a edição de referência, os códigos e as contagens dos 26 municípios do Pará sem hospital geral ou especializado no filtro do CNES de abril de 2026. Confira o [método](../docs/municipios.md) antes de interpretar o recorte.

## Abrigos temporários

O [exercício de acolhimento civil](abrigos.json) traz um cenário fictício de sete dias. Importe a extensão em um projeto de treinamento em **Núcleo → Soluções setoriais**. Veja o [roteiro e os valores de referência](../docs/acolhimento.md).
