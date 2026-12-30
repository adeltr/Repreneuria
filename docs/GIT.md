# Conventions git

À suivre pour chaque étape et chaque sous-étape. Les commandes exactes de chaque étape sont rappelées en bas de sa fiche.

## Branches

- `main` : toujours dans un état qui passe les tests.
- Une branche par étape : `etape/e<n>-<nom-court>`. Exemple : `etape/e3-avant-rachat`.
- Une sous-étape volumineuse peut avoir sa branche : `etape/e5-2-capacites`.
- Correctif hors étape : `correctif/<sujet>`.

Dans une session Claude Code en ligne, la branche est imposée par la session (`claude/...`). Dans ce cas, on garde la branche de la session et on applique le reste des conventions.

## Commits

Un commit par sous-étape terminée et testée. Jamais de commit qui casse les tests.

Format :

```
<type>(<domaine>): <ce qui change, à l'infinitif, en français>

<pourquoi, en une à trois lignes, si ce n'est pas évident>

Étape: E<n>.<m>
```

| Type | Usage |
|---|---|
| `feat` | Nouvelle fonctionnalité |
| `fix` | Correction d'un défaut |
| `test` | Ajout ou correction de tests seuls |
| `docs` | Documentation seule |
| `refactor` | Changement de code sans changement de comportement |
| `chore` | Outillage, dépendances, configuration |
| `data` | Ajout ou mise à jour de jeux de données de test |

Domaines : `socle`, `coeur`, `donnees`, `avant-rachat`, `ontologie`, `design-orga`, `sops`, `execution`, `outils`, `echelle`, `microsoft`.

Exemple :

```
feat(coeur): rattacher chaque tâche à une ligne du compte de résultat

Sans ce lien, un gain de temps ne peut pas être converti en EBITDA.

Étape: E1.4
```

## Séquence à exécuter pour chaque sous-étape

Créer la branche, une seule fois par étape :

```bash
git checkout -b etape/e<n>-<nom-court>
```

Vérifier avant de committer :

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src/repreneuria/coeur && uv run pytest
```

Ajouter les fichiers de la sous-étape, par chemin, jamais `git add .` :

```bash
git add src/repreneuria/<domaine> tests/<domaine>
```

Committer avec le message de la fiche :

```bash
git commit -m "<type>(<domaine>): <sujet>" -m "Étape: E<n>.<m>"
```

Pousser :

```bash
git push -u origin etape/e<n>-<nom-court>
```

## Fin d'étape

1. Tous les critères d'acceptation de la fiche passent.
2. Mettre à jour le tableau d'avancement ci-dessous dans un commit `docs(<domaine>): marquer E<n> comme terminée`.
3. Ouvrir une pull request vers `main`, titre : `E<n> — <titre de l'étape>`. Le corps reprend les critères d'acceptation sous forme de cases cochées.
4. Après fusion, poser une étiquette :

```bash
git tag -a e<n>-termine -m "E<n> terminée"
```

```bash
git push origin e<n>-termine
```

## Ce qui ne doit jamais être commité

- `.env`, clés, jetons, mots de passe.
- Données réelles d'une PME pilote, d'une entreprise rachetée ou d'un salarié : elles restent dans `pilotes/`, ignoré par git. Seules les données publiques et synthétiques de `donnees_test/` sont admises.
- Rapports de screening d'entreprises réelles.
- Fichiers de plus de 5 Mo : les comptes bruts téléchargés restent hors dépôt, dans `cache/` (ignoré par git).
- Poids de modèles.

## Récapitulatif par étape

| Étape | Branche | Titre de la pull request | Étiquette |
|---|---|---|---|
| E0 | `etape/e0-socle` | E0 — Socle du dépôt | `e0-termine` |
| E1 | `etape/e1-coeur-commun` | E1 — Cœur commun | `e1-termine` |
| E2 | `etape/e2-donnees` | E2 — Données réelles, entreprise de test et pilote | `e2-termine` |
| E3 | `etape/e3-avant-rachat` | E3 — Module avant rachat | `e3-termine` |
| E4 | `etape/e4-ontologie` | E4 — Ontologie après rachat | `e4-termine` |
| E5 | `etape/e5-design-orga` | E5 — Design organisationnel | `e5-termine` |
| E6 | `etape/e6-sops` | E6 — SOPs | `e6-termine` |
| E7 | `etape/e7-execution` | E7 — Exécution open source | `e7-termine` |
| E8 | `etape/e8-outils` | E8 — Outils complémentaires | `e8-termine` |
| E9 | `etape/e9-echelle` | E9 — Passage à l'échelle | `e9-termine` |
| E10 | En pause, décision du 30 décembre 2026 : étude de faisabilité faite sur documentation, aucun essai Microsoft pour l'instant |

## Avancement

| Étape | État |
|---|---|
| E0 | Terminée |
| E1 | Terminée |
| E2 | En cours : E2.3 et E2.4 terminées ; restent des sources (ROME, APQC, adresses, marchés publics, offres d'emploi, conjoncture) |
| E3 | Terminée |
| E4 | Terminée sur `negoce` ; reste à appliquer à un pilote |
| E5 | Terminée sur `negoce`, relecture humaine simulée ; reste à appliquer à un pilote |
| E6 | Terminée sur `negoce` : trois SOPs en brouillon |
| E7 | Terminée sur `negoce`, dossiers et valideur simulés ; reste à appliquer à un pilote |
| E8 | Terminée : GLiNER2 intégré en option pour masquer les noms, les autres écartés |
| E9 | Terminée, essayée en local ; restent un audit externe et l'avis d'un juriste avant un premier client |
| E10 | En pause, décision du 30 décembre 2026 : étude de faisabilité faite sur documentation, aucun essai Microsoft pour l'instant |
