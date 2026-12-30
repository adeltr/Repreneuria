# Repreneuria — contexte permanent

Ce fichier est chargé dans chaque session. Il contient ce qui vaut pour toutes les étapes. Le détail d'une étape est dans `docs/etapes/`.

## Le produit

Repreneuria accompagne le rachat d'une PME de 100 à 250 salariés et sa transformation par l'IA. Le système fait quatre choses, dans cet ordre :

1. **Avant rachat** : évaluer une cible à partir de ses comptes et de l'intelligence externe (MOATs, dépendance aux personnes clés, potentiel IA, MOIC estimé).
2. **Après rachat** : modéliser l'organisation (ontologie, design organisationnel, SOPs).
3. **Exécution** : confier les SOPs à des agents orchestrés, avec validation humaine.
4. **Mesure** : comparer la valeur réalisée à la valeur prédite et recalibrer.

Le plan complet est dans `PLAN.md`. Le schéma est dans `docs/architecture.svg`.

Le cœur est repris de `adeltr/Valuecreation`, porté en Python : voir `docs/references/reprise-valuecreation.md`.

## Les quatre invariants

Toute violation est un échec de tâche, même si les tests passent.

1. **Aucun chiffre produit par un LLM dans un livrable.** Les chiffres viennent du moteur ou du code. Le LLM propose, classe et rédige.
2. **Aucun score de confiance sans base.** Une confiance sans justification non vide est invalide.
3. **Le vocabulaire contraint la génération.** Tout terme hors du vocabulaire actif (socle plus extension du secteur) est rejeté.
4. **Validation humaine avant simulation.** Ce que propose un modèle naît `hypothese` ou `propose`. Seul un humain le valide. Le moteur refuse un levier non validé.

## Règles d'architecture

1. **Le cœur ne dépend d'aucune stack d'exécution.** Le code sous `src/repreneuria/coeur/` n'importe ni LangGraph, ni SDK Microsoft. Seuls `execution/` et `adaptateurs/` en ont le droit.
2. **Le moteur est pur.** `coeur/moteur/` n'a ni entrée-sortie, ni date, ni aléatoire, et n'importe ni le vocabulaire, ni le copilote, ni la base.
3. **Un secteur s'ajoute par extension.** Ajouter un secteur ne modifie aucun fichier de `coeur/moteur/`.
4. **Toute ligne de donnée porte un `entreprise_id`.** Une table nouvelle pose sa règle de sécurité au niveau des lignes dans sa migration ; une page nouvelle a sa ligne dans `echelle/acces/droits.py`.
5. **Tout fait de l'ontologie porte sa provenance** : `source`, `confiance`, `statut`.
6. **Un seul calcul de MOIC** : celui du moteur de scénarios. Le modèle de valeur des tâches produit des leviers.
7. **Toute valeur en euros se rattache à une ligne des comptes.** La méthode est dans `docs/references/modele-de-valeur.md`.
8. **Les modèles sont appelés par une interface compatible OpenAI**, configurée par `LLM_BASE_URL` et `LLM_MODEL`. Aucun nom de modèle en dur.
9. **Les SOPs sont en YAML neutre.** Les adaptateurs les traduisent ; ils ne les modifient jamais.
10. **Tout agent a un type** parmi les huit de `docs/references/agents.md`, et un responsable humain.
11. **Aucune API externe hors registre.** Une source ne s'appelle que si elle est `admise` dans `donnees/externe/registre.yaml`. Une source à licence non commerciale a le statut `academique` et ne s'ouvre qu'avec `PROJET_ACADEMIQUE=oui`. Aucune donnée personnelle ni confidentielle n'est envoyée à une API tierce.
12. **Aucune dépendance sous licence restrictive.** Seules MIT, Apache 2.0 et BSD sont admises. Voir `docs/references/outils-et-licences.md`.
13. **Aucun secret et aucune donnée réelle d'un pilote dans le dépôt.** Les clés vont dans `.env` ; les données de pilote dans `pilotes/`. Les deux sont ignorés par git.

## Stack

- Python 3.12, gestion des dépendances avec `uv`
- PostgreSQL 16, SQLAlchemy 2, migrations Alembic
- Pydantic v2 pour tous les schémas
- FastAPI pour l'API, Typer pour la ligne de commande `repreneuria`
- LangGraph pour l'exécution, dans `execution/` seulement ; les agents passent par `coeur/modeles`
- pytest, ruff (lint et format), mypy en mode strict sur `coeur/`

Les outils complémentaires (GLiNER2, Auto-Ontology, TimesFM, LangWatch…) n'entrent qu'en E8, après comparaison avec la solution de base.

## Arborescence cible

```
src/repreneuria/
  coeur/
    vocabulaire/    socle, extensions par secteur, registre, contexte JSON-LD
    domaine/        modèles Pydantic : métrique, levier, cause, scénario
    moteur/         formules, graphe, résolveur, scénarios
    gabarits/       formules de liaison par secteur
    organisation/   ontologie de l'organisation : rôles, tâches, capacités
    valeur/         valeur des tâches, conversion en leviers
    modeles/        client LLM
    copilote/       contrat des propositions du LLM
    catalogue/      catalogue d'analyses par secteur
  donnees/          connecteurs réels, registre d'API externes, générateur synthétique, import de pilote
  avant_rachat/     finance, intelligence externe, moats, dépendance, rapport
  apres_rachat/     ingestion, systèmes, entretiens, questionnaire, revue
  design_orga/      diagnostic, capacités, tâches, structure, scoring
  sops/             schéma YAML, génération, validation, fiches d'agent
  execution/        moteur LangGraph, bibliothèque d'agents, validation humaine, mesure
  echelle/          connexion, droits, cloisonnement par client, suppression
  adaptateurs/      microsoft/ (Fabric, Power Automate, Copilot Studio)
tests/              même arborescence que src/
donnees_test/       l'entreprise de test synthétique
pilotes/            données réelles des PME pilotes — ignoré par git
```

## Langue et nommage

- Documentation, messages de commit et textes affichés : français.
- Code : identifiants en français sans accents (`tache`, `capacite`, `entreprise_id`). Les termes techniques établis restent en anglais (`workflow`, `prompt`, `token`).
- Les **codes de métriques et de catégories** repris de `Valuecreation` restent en anglais (`REVENUE`, `EBITDA_ENTRY`, `DSO`, `COST_OPS`) : ce sont des identifiants alignés sur FIBO.
- Sigles conservés : MOIC, EBITDA, MOAT, SOP, BFR.

## Entreprises de travail

| Code | Nature | Rôle |
|---|---|---|
| `negoce` | Synthétique : distribution entre professionnels, environ 120 salariés. Comptes d'une vraie entreprise, anonymisés ; données internes générées | Tests automatisés et mise au point de chaque étape |
| `pilote_1`, `pilote_2` | PME réelles de 100 à 250 salariés | Valider l'utilité. Données dans `pilotes/`, jamais dans le dépôt |

Le synthétique valide la mécanique. Seul un pilote valide l'utilité.

## Travailler sur une étape

1. Lire `docs/etapes/E<n>-*.md` en entier, puis les références qu'il cite.
2. Suivre `docs/GIT.md` pour la branche et les commits.
3. Ne pas dépasser le périmètre de l'étape.
4. Une étape est finie quand ses critères d'acceptation passent, pas avant.
5. Ne pas ajouter un outil complémentaire hors de E8.
