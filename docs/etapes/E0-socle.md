# E0 — Socle du dépôt

## Objectif

Mettre en place l'outillage pour que toutes les étapes suivantes partent d'un dépôt qui s'installe, se teste et se vérifie en une commande. Aucune logique métier dans cette étape.

## Contexte à lire

- `CLAUDE.md` (stack, arborescence, règles)
- `docs/GIT.md`

## Sous-étapes

### E0.1 — Projet Python

- `pyproject.toml` géré par `uv`, Python 3.12, paquet `repreneuria` sous `src/`.
- Dépendances : `pydantic`, `sqlalchemy`, `alembic`, `pg8000` (BSD ; `psycopg` est sous LGPL, exclu par la règle 12), `fastapi`, `uvicorn`, `typer`, `httpx`, `pyyaml`.
- Dépendances de développement : `pytest`, `pytest-cov`, `ruff`, `mypy`.
- Créer l'arborescence de `CLAUDE.md` avec un `__init__.py` par dossier.
- Commande `repreneuria --version` fonctionnelle (Typer).
- `.gitignore` : `.env`, `.venv/`, `cache/`, `pilotes/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`.
- `.env.example` : `DATABASE_URL`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, sans valeur réelle.

### E0.2 — Base de données

- `docker-compose.yml` avec PostgreSQL 16, un volume nommé, un port local.
- Alembic initialisé, migrations dans `migrations/`. Une migration vide de départ.
- `src/repreneuria/coeur/bdd.py` : création du moteur et de la session à partir de `DATABASE_URL`.
- Commande `repreneuria bdd migrer` qui applique les migrations.
- Les tests utilisent une base PostgreSQL de test, pas SQLite : le comportement doit être le même qu'en production.

### E0.3 — Qualité et intégration continue

- Configuration `ruff` (lint et format) et `mypy` strict sur `src/repreneuria/coeur`.
- Un test de fumée : la commande `--version` répond, la base est joignable.
- `.github/workflows/ci.yml` : sur chaque push et pull request, installer avec `uv`, démarrer PostgreSQL comme service, lancer `ruff check`, `ruff format --check`, `mypy`, `pytest`.
- `Makefile` ou section du `README.md` avec les 4 commandes utiles : installer, démarrer la base, migrer, tester.

## Critères d'acceptation

- [ ] `uv sync` installe le projet sans erreur sur une machine vierge.
- [ ] `docker compose up -d` puis `uv run repreneuria bdd migrer` réussit.
- [ ] `uv run ruff check . && uv run ruff format --check . && uv run mypy src/repreneuria/coeur && uv run pytest` passe.
- [ ] L'intégration continue passe sur la branche.
- [ ] Aucun secret dans le dépôt ; `.env` et `pilotes/` sont ignorés.

## Hors périmètre

- Tout modèle de données métier (E1).
- Toute interface web.

## Git

Branche :

```bash
git checkout -b etape/e0-socle
```

Commits, un par sous-étape :

```bash
git commit -m "chore(socle): initialiser le projet Python et la ligne de commande" -m "Étape: E0.1"
```

```bash
git commit -m "chore(socle): ajouter PostgreSQL et les migrations Alembic" -m "Étape: E0.2"
```

```bash
git commit -m "chore(socle): configurer le lint, les types et l'intégration continue" -m "Étape: E0.3"
```

Pousser :

```bash
git push -u origin etape/e0-socle
```

Pull request : `E0 — Socle du dépôt`. Étiquette après fusion : `e0-termine`.
