# Contribuindo com o Mirante

Obrigado pelo interesse! O projeto é feito em português e aceita contribuições de todo tipo: conectores, telas, correções, documentação e relatos de uso.

## Por onde começar

- **Novos conectores** de dados públicos são a contribuição mais valiosa. Veja [docs/conectores.md](docs/conectores.md) — Portal da Transparência, dados.gov.br, DataSUS, ANP e Copernicus estão na fila.
- **Testar a instalação** com Podman/Docker em Linux, macOS e Windows e relatar o que aconteceu.
- **Modelos do Scenario Lab** mais robustos ([docs/cenarios.md](docs/cenarios.md)).

## Ambiente de desenvolvimento

```bash
make install
```

```bash
make dev-backend
```

```bash
make dev-frontend
```

Antes de abrir um pull request:

```bash
make test
```

## Regras do projeto

- **Custo zero e local:** nenhuma dependência pode exigir serviço pago ou nuvem. Fontes com cadastro gratuito são aceitas, mas devem ser opcionais.
- **Licenças:** só dependências com licença compatível com Apache-2.0. Todo conector declara a licença e os termos da fonte.
- **Dados pessoais:** não coletamos nem armazenamos dados de pessoas físicas.
- **Testes sem rede:** chamadas HTTP nos testes são simuladas com `respx`.
- **Estilo:** `ruff` no Python (linha de 110 colunas); TypeScript em modo estrito.
- Textos da interface em português do Brasil.

## Pull requests

1. Faça um fork e crie um branch descritivo (`conector-anp`, `fix-mapa-zoom`).
2. Mantenha o PR focado em uma mudança; explique o que e por quê.
3. Inclua testes para comportamento novo e atualize a documentação.

Ao contribuir, você concorda em licenciar sua contribuição sob a Apache-2.0.
