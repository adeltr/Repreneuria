# Repreneuria — contexte permanent

Ce fichier est chargé dans chaque session. Il contient ce qui vaut pour toutes les étapes. Le détail d'une étape est dans `docs/etapes/`.

## Le produit

Repreneuria aide un repreneur à racheter une petite PME et à la transformer avec l'IA. Le système fait quatre choses, dans cet ordre :

1. **Avant rachat** : évaluer une cible à partir de ses comptes (MOATs, dépendance au dirigeant, potentiel IA, MOIC estimé).
2. **Après rachat** : modéliser l'organisation (ontologie, design organisationnel, SOPs).
3. **Exécution** : confier les SOPs à des agents orchestrés, avec validation humaine.
4. **Mesure** : comparer la valeur réalisée à la valeur prédite et recalibrer.

Le plan complet est dans `PLAN.md`. Le schéma est dans `docs/architecture.svg`.

## Règles d'architecture (non négociables)

1. **Le cœur ne dépend d'aucune stack d'exécution.** Le code sous `src/repreneuria/coeur/` n'importe ni LangGraph, ni SDK Microsoft. Seuls les dossiers `execution/` et `adaptateurs/` en ont le droit.
2. **Toute ligne de donnée porte un `entreprise_id`.** Il n'y a pas d'authentification avant l'étape E9, mais le cloisonnement par entreprise existe dès E1.
3. **Tout fait de l'ontologie porte sa provenance** : `source`, `confiance` (0 à 1), `statut` (`propose`, `valide`, `rejete`). Un fait extrait par un modèle naît `propose`. Seul un humain le passe à `valide`.
4. **Toute valeur en euros se rattache à une ligne du compte de résultat.** Aucun gain n'est affiché sans ce lien. La méthode est dans `docs/references/modele-de-valeur.md`.
5. **Les modèles sont appelés par une interface compatible OpenAI**, configurée par `LLM_BASE_URL` et `LLM_MODEL`. Aucun nom de modèle en dur dans le code.
6. **Les SOPs sont en YAML neutre** (schéma dans `docs/etapes/E6-sops.md`). Les adaptateurs les traduisent ; ils ne les modifient jamais.
7. **Aucune dépendance sous licence restrictive.** Seules MIT, Apache 2.0 et BSD sont admises. La liste vérifiée est dans `docs/references/outils-et-licences.md`. Multica, Dify, NocoDB et OpenHuman sont exclus.
8. **Aucune API externe hors registre.** Une source ne s'appelle que si elle est inscrite et `admise` dans `donnees/externe/registre.yaml` (voir `docs/references/intelligence-externe.md`). Aucune donnée personnelle ni confidentielle n'est envoyée à une API tierce.
9. **Tout agent a un type** parmi les huit de `docs/references/agents.md`, et un responsable humain.
10. **Aucun secret dans le dépôt.** Les clés vont dans `.env` (ignoré par git) ; `.env.example` liste les noms sans valeur.

## Stack

- Python 3.12, gestion des dépendances avec `uv`
- PostgreSQL 16, SQLAlchemy 2, migrations Alembic
- Pydantic v2 pour tous les schémas
- FastAPI pour l'API, Typer pour la ligne de commande `repreneuria`
- pytest, ruff (lint et format), mypy en mode strict sur `coeur/`

## Arborescence cible

```
src/repreneuria/
  coeur/          ontologie, moteur de valeur, couche modèles
  donnees/        connecteurs réels (INPI, SIRENE, BODACC, ROME, O*NET), registre d'API externes, générateur synthétique
  avant_rachat/   finance, moats, dépendance dirigeant, MOIC, rapport
  apres_rachat/   ingestion, entretiens, remplissage de l'ontologie
  design_orga/    diagnostic, capacités, tâches, structure, scoring
  sops/           schéma YAML, génération, validation
  execution/      moteur open source (LangGraph, PydanticAI), bibliothèque d'agents, validation humaine, mesure
  adaptateurs/    microsoft/ (Fabric, Power Automate, Copilot Studio)
tests/            même arborescence que src/
donnees_test/     jeux de données des 3 PME de test
```

## Langue et nommage

- Documentation, messages de commit et textes affichés : français.
- Code : identifiants en français sans accents (`tache`, `capacite`, `entreprise_id`). Les termes techniques établis restent en anglais (`workflow`, `prompt`, `token`).
- Sigles conservés tels quels : MOIC, EBITDA, MOAT, SOP.

## Les trois PME de test

| Code | Profil | Rôle dans les tests |
|---|---|---|
| `negoce` | Négoce de consommables et pièces détachées | Cas de référence, passe en premier dans tout le pipeline |
| `maintenance` | Maintenance réglementaire sous contrat | Faible part automatisable : le scoring doit sortir bas |
| `courtage` | Cabinet de courtage en assurances | Forte part automatisable : le scoring doit sortir haut |

Les comptes viennent de vraies entreprises (données publiques). Les données internes sont synthétiques.

## Travailler sur une étape

1. Lire `docs/etapes/E<n>-*.md` en entier, puis les références qu'il cite.
2. Suivre `docs/GIT.md` pour la branche et les commits.
3. Ne pas dépasser le périmètre de l'étape. Ce qui est noté « hors périmètre » appartient à une autre étape.
4. Une étape est finie quand ses critères d'acceptation passent, pas avant.
5. Si un outil externe ne fonctionne pas comme annoncé, appliquer la solution de repli écrite dans la fiche et le noter dans `docs/references/outils-et-licences.md`.
