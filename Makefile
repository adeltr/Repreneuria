.PHONY: installer base migrer tester verifier local

installer: ## Installe le projet et ses dépendances
	uv sync

base: ## Démarre PostgreSQL et attend qu'il réponde
	docker compose up -d --wait

migrer: ## Applique les migrations à DATABASE_URL
	uv run repreneuria bdd migrer

local: ## Ouvre l'application sur ce poste : make local COURRIEL=vous@exemple.fr
	./deploiement/local.sh "$(COURRIEL)"

tester:
	uv run pytest

verifier: ## Lint, format, types et tests, comme en intégration continue
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src/repreneuria/coeur
	uv run pytest
