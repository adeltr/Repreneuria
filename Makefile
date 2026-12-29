.PHONY: installer base migrer tester verifier

installer: ## Installe le projet et ses dépendances
	uv sync

base: ## Démarre PostgreSQL et attend qu'il réponde
	docker compose up -d --wait

migrer: ## Applique les migrations à DATABASE_URL
	uv run repreneuria bdd migrer

tester:
	uv run pytest

verifier: ## Lint, format, types et tests, comme en intégration continue
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src/repreneuria/coeur
	uv run pytest
