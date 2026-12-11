# Atalhos do Mirante. `make help` lista os alvos.
COMPOSE ?= $(shell command -v podman >/dev/null 2>&1 && echo "podman compose" || echo "docker compose")
PY ?= backend/.venv/bin/python

.PHONY: help up up-ai up-auth down logs install dev-backend dev-frontend test test-backend test-frontend test-ui lint

help: ## Lista os alvos disponíveis
	@grep -E "^[a-z-]+:.*##" $(MAKEFILE_LIST) | awk -F ":.*## " "{printf \"  %-15s %s\\n\", \$$1, \$$2}"

up: ## Sobe a plataforma básica (contêineres)
	$(COMPOSE) up -d --build

up-ai: ## Sobe a plataforma com IA local (Ollama + Qwen)
	$(COMPOSE) --profile ai up -d --build

up-auth: ## Sobe com IA e login Keycloak
	MIRANTE_AUTH_ENABLED=true $(COMPOSE) --profile ai --profile auth up -d --build

down: ## Para todos os contêineres (os dados ficam nos volumes)
	$(COMPOSE) --profile ai --profile auth down

logs: ## Acompanha os logs da aplicação
	$(COMPOSE) logs -f app

install: ## Instala dependências de desenvolvimento (backend/.venv e frontend/node_modules)
	cd backend && python3 -m venv .venv && .venv/bin/pip install -c constraints.txt -e ".[dev]"
	cd frontend && npm ci

dev-backend: ## API em modo desenvolvimento em :8000
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend: ## Interface em modo desenvolvimento em :3000
	cd frontend && npm run dev

lint: ## ruff no backend
	cd backend && .venv/bin/ruff check app tests

test-backend: lint ## Testes do backend
	cd backend && .venv/bin/pytest -q

test-frontend: ## Checagem de tipos e build do frontend
	cd frontend && npm run build

test-ui: test-frontend ## Fluxos no Chromium com banco temporário (requer Playwright)
	$(PY) backend/tests/ui_smoke.py

test: test-backend test-frontend ## Todos os testes
