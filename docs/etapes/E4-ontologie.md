# E4 — Ontologie après rachat

## Objectif

Remplir l'ontologie d'une entreprise rachetée à partir de trois sources — documents, base de gestion, entretiens — puis permettre à un humain de corriger et de valider chaque fait. C'est le sens de « ontologie automatique mais modifiable ».

## Contexte à lire

- `CLAUDE.md`, règles d'architecture 2, 3 et 5
- `docs/etapes/E1-coeur-commun.md`, section E1.1 (entités et colonnes de provenance)
- `docs/references/outils-et-licences.md` (GLiNER2, ScaleDown, Auto-Ontology)
- `docs/references/design-organisationnel.md`, section 8 (adaptation à une petite PME)

## Prérequis

E2 terminée. Travailler d'abord sur `negoce` seul.

## Principe

Aucune source n'écrit directement un fait validé. Chaque source produit des **faits proposés**, avec sa provenance et sa confiance. Une étape de rapprochement fusionne les doublons et signale les contradictions. L'humain tranche.

```
documents ──┐
base        ├─→ faits proposés ─→ rapprochement ─→ file de revue ─→ faits validés
entretiens ─┘
```

## Sous-étapes

### E4.1 — Ingestion des documents

Dans `apres_rachat/ingestion/`.

- Formats lus : PDF, Word, Excel, CSV, texte, courriels. Table `document` : nom, type, empreinte, texte extrait, `entreprise_id`.
- **Pseudonymisation à l'entrée** : les noms de personnes sont remplacés par leur pseudonyme avant tout appel à un modèle. La table de correspondance reste hors de portée des modèles.
- Découpage en passages, avec repérage de la page ou de la ligne pour pouvoir citer la source.
- **Extraction en deux temps** :
  1. GLiNER2 repère les mentions : rôles, outils, tâches, clients, fournisseurs, indicateurs.
  2. Le LLM, avec sortie typée, relie les mentions en faits de l'ontologie (« le rôle X fait la tâche Y avec l'outil Z »).
- Chaque fait proposé cite son passage : `source = document:<id>#<passage>`.

**Essai GLiNER2 et ScaleDown** : mesurer rappel et précision des mentions sur 5 documents de `negoce` contre la vérité terrain. Si GLiNER2 fait moins bien que le LLM seul, ou ne gère pas le français, basculer sur l'extraction par LLM et le noter.

### E4.2 — Lecture de la base de gestion

Dans `apres_rachat/base_gestion.py`.

- Entrée : la base SQLite d'exemple de la PME de test (plus tard : un export ou une connexion au logiciel de gestion réel).
- Auto-Ontology lit le schéma et propose entités et relations. On en tire des lignes `outil` et `jeu_de_donnees`, avec leur profondeur d'historique, leur structure et leur fraîcheur.
- Calculer depuis les données elles-mêmes des faits utiles au diagnostic : nombre de clients actifs, concentration du chiffre d'affaires, fréquence des commandes, part de revenu répété.
- Ces chiffres mettent à jour la grille du MOAT de données et le score de dépendance au dirigeant avec des valeurs réelles à la place des valeurs prudentes.

**Essai Auto-Ontology** : l'installer et le lancer sur la base d'exemple. S'il ne tourne pas hors de l'environnement NVIDIA ou n'apporte rien sur une petite base, lire le schéma par script et le faire décrire par le LLM.

### E4.3 — Entretiens

Dans `apres_rachat/entretiens/`.

- **Guide d'entretien** par rôle, généré à partir du métier de référence : mission, tâches, fréquence, durée, outils, difficultés, ce que seule cette personne sait faire, répartition du temps sur 100 %.
- **Agent d'entretien** (texte) : pose une question à la fois, relance quand une réponse est vague, vérifie à la fin que la répartition du temps fait 100 %. Il ne juge pas et ne propose pas de solution.
- Sur les PME de test, les réponses viennent des transcriptions générées en E2. Prévoir aussi un mode interactif en ligne de commande pour un vrai salarié.
- **Extraction** : chaque transcription donne des tâches, des affectations avec part de temps, des outils et des difficultés. Les tâches de référence du métier absentes de l'entretien sont proposées à faible confiance, avec `source = referentiel:<nom>`.
- La voix (transcription audio) est hors périmètre.

### E4.4 — Rapprochement et revue humaine

Dans `apres_rachat/rapprochement.py` et `apres_rachat/revue/`.

**Rapprochement** :

- Fusionner les faits qui désignent la même chose (même tâche citée par un document et un entretien). La confiance monte quand plusieurs sources concordent.
- Détecter les contradictions (deux rattachements hiérarchiques différents, deux durées très éloignées) et les présenter côte à côte avec leurs sources.
- Lancer le contrôle de cohérence du moteur de valeur : temps à 100 % par personne, coûts égaux aux comptes à 2 % près. Les écarts deviennent des points à traiter dans la revue.

**Revue humaine** — interface web minimale (FastAPI et pages HTML simples) :

- File des faits `propose`, triée par impact sur la valeur puis par confiance croissante.
- Pour chaque fait : son contenu, sa source cliquable jusqu'au passage, sa confiance. Actions : valider, corriger, rejeter.
- Vue par entité : organigramme, liste des tâches d'un rôle, outils.
- Ajout et modification manuels de tout fait, avec `source = saisie`.
- Validation par lot pour les faits à forte confiance et faible impact.
- Toute action est journalisée (`journal_validation`).
- Pas d'authentification : outil mono-utilisateur jusqu'à E9.

**Mesure de qualité** : `repreneuria ontologie evaluer <profil>` compare l'ontologie proposée à `verite.json` et donne rappel et précision par type d'entité, ainsi que l'erreur moyenne sur les parts de temps.

## Critères d'acceptation

- [ ] `repreneuria ontologie remplir negoce` produit des faits proposés depuis les trois sources, chacun avec sa source.
- [ ] Aucun nom réel de personne n'est envoyé à un modèle : un test inspecte les appels enregistrés.
- [ ] Sur `negoce`, face à la vérité terrain : rappel d'au moins 80 % sur les rôles et les outils, d'au moins 70 % sur les tâches. Si ces seuils ne sont pas atteints, le rapport d'évaluation dit pourquoi et ce qui a été tenté.
- [ ] Les contradictions volontaires de `defauts.md` apparaissent dans la revue.
- [ ] Dans l'interface, on peut valider, corriger et rejeter un fait ; le journal garde la trace.
- [ ] Après revue complète de `negoce`, le contrôle de cohérence du moteur de valeur passe.
- [ ] Les résultats des trois essais d'outils sont inscrits dans `docs/references/outils-et-licences.md`.

## Hors périmètre

- Capacités, diagnostic et scoring (E5). E4 remplit les entités factuelles : unités, rôles, personnes, processus, tâches, affectations, outils, jeux de données, indicateurs.
- Connexion à un vrai logiciel comptable ou de gestion.
- Entretiens vocaux.
- Les profils `maintenance` et `courtage` : ils passent au jalon J4.

## Git

Branche :

```bash
git checkout -b etape/e4-ontologie
```

Commits :

```bash
git commit -m "feat(ontologie): ingérer les documents et en extraire des faits proposés" -m "Étape: E4.1"
```

```bash
git commit -m "feat(ontologie): lire la base de gestion et en tirer outils et jeux de données" -m "Étape: E4.2"
```

```bash
git commit -m "feat(ontologie): mener les entretiens et en extraire tâches et affectations" -m "Étape: E4.3"
```

```bash
git commit -m "feat(ontologie): rapprocher les faits et ajouter l'interface de revue humaine" -m "Étape: E4.4"
```

```bash
git commit -m "docs(ontologie): consigner les résultats des essais GLiNER2, ScaleDown et Auto-Ontology" -m "Étape: E4"
```

Pousser :

```bash
git push -u origin etape/e4-ontologie
```

Pull request : `E4 — Ontologie après rachat`. Étiquette après fusion : `e4-termine`.
