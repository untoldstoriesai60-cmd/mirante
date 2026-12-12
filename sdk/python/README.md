# Mirante SDK para Python

Cliente síncrono para Python 3.11 ou mais recente. Na raiz do repositório, instale com `python -m pip install ./sdk/python`. O exemplo usa o projeto 1 da instalação local em Docker. Com autenticação ativa, forneça um token de acesso do usuário em `MIRANTE_TOKEN` e use HTTPS fora da máquina local.

## Consultar e simular sem gravar

```python
import os
from mirante import Mirante

with Mirante("http://localhost:3000", 1, os.getenv("MIRANTE_TOKEN")) as client:
    print([item["manifest"]["name"] for item in client.solutions()])
    base = client.sector_data("saude")
    print(base["title"], len(base["rows"]))
    for unit in client.twins("saude"):
        scenario = client.simulate(unit, days=14, growth=2, addition=35, start=6)
        print(unit["name"], scenario["baseline"], scenario["peak"])
```

## Gravar um modelo e uma unidade de teste

Este exemplo instala uma extensão para o projeto, cria uma unidade fictícia e um aplicativo pessoal. Execute uma vez em um projeto de desenvolvimento. Use a raiz do repositório como diretório atual.

```python
import json
import os
from pathlib import Path
from mirante import Mirante

template = json.loads(Path("biblioteca/ambulatorio.json").read_text(encoding="utf-8"))
with Mirante("http://localhost:3000", 1, os.getenv("MIRANTE_TOKEN")) as client:
    client.install(client.validate(template))
    unit = client.create_twin(
        sector="ambulatorio", name="Exemplo fictício", uf="PA",
        capacity=40, demand=48, note="Teste de planejamento"
    )
    print(client.create_app("ambulatorio"))
    preview = client.action(unit, "measure", "Nova escala", capacity=48, demand=48)
    print(preview["before"], preview["after"])
    print(client.records(unit))
```

`action` e `import_health` fazem prévia por padrão. Repita a chamada com `commit=True` para gravar após revisão. Para `transfer`, informe `target`, `target_version` e `amount`. Uma simulação só entra no histórico com `save=True` e `name` preenchido. `save_view` aceita definições de aplicativos, painéis e pipelines. Pipelines são sempre compartilhados com o projeto e são salvos sem execução.

`create_type` e `create_link_type` exigem administrador e afetam o catálogo global. Confira a [biblioteca](../../biblioteca/) antes de usá-los. O SDK propaga erros como `httpx.HTTPStatusError`. Em HTTP 409, recarregue a unidade, revise a mudança e faça nova prévia. A API interativa fica em `/docs`.

[Modelos, fontes e limites](../../docs/solucoes.md)
