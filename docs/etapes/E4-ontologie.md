# E4 — Ontologie après rachat

## Objectif

Remplir l'ontologie d'une entreprise de 100 à 250 salariés à partir de quatre sources — documents, exports de systèmes, entretiens par échantillon, questionnaire de répartition du temps — puis permettre à un humain de corriger et de valider chaque fait. C'est le sens de « ontologie automatique mais modifiable ».

## Contexte à lire

- `CLAUDE.md`, règles d'architecture 2, 3 et 5
- `docs/etapes/E1-coeur-commun.md`, section E1.3 (entités et colonnes de provenance)
- `docs/etapes/E2-donnees.md`, section E2.4 (import d'un pilote)
- `docs/references/design-organisationnel.md`, section 8 (adaptation à une entreprise de 100 à 250 salariés)

## Prérequis

E2 terminée. Mettre au point sur `negoce`, puis appliquer au pilote.

## Principe

Aucune source n'écrit directement un fait validé. Chaque source produit des **faits proposés**, avec sa provenance et sa confiance. Une étape de rapprochement fusionne les doublons et signale les contradictions. L'humain tranche.

```
documents ─────┐
systèmes       ├─→ faits proposés ─→ rapprochement ─→ file de revue ─→ faits validés
entretiens     │
questionnaire ─┘
```

## Sous-étapes

### E4.1 — Ingestion des documents

Dans `apres_rachat/ingestion/`.

- Formats lus : PDF, Word, Excel, CSV, texte, courriels. Table `document` : nom, type, empreinte, texte extrait, `entreprise_id`.
- **Pseudonymisation à l'entrée** : les noms de personnes sont remplacés par leur pseudonyme avant tout appel à un modèle. La table de correspondance reste hors de portée des modèles.
- Découpage en passages, avec repérage de la page ou de la ligne pour pouvoir citer la source.
- **Extraction** : le LLM, avec sortie typée, tire de chaque passage des faits de l'ontologie (« le rôle X fait la tâche Y avec l'outil Z »). Les valeurs types de l'extension de secteur (processus, rôles, outils habituels) sont données en contexte pour guider l'extraction.
- Chaque fait proposé cite son passage : `source = document:<id>#<passage>`.
- Mesurer rappel et précision sur `negoce` contre la vérité terrain : ce jeu d'évaluation servira à comparer GLiNER2 et ScaleDown en E8.

### E4.2 — Lecture des exports de systèmes

Dans `apres_rachat/systemes.py`.

- Entrée : les exports chargés en E2 (ERP, CRM, paie).
- Lire la structure de chaque export par script (tables, colonnes, volumes, périodes couvertes) et la faire décrire par le LLM. En tirer des lignes `outil` et `jeu_de_donnees`, avec profondeur d'historique, structure et fraîcheur.
- **Calculer depuis les données** des faits utiles au diagnostic : clients actifs, concentration du chiffre d'affaires, fréquence des commandes, part de revenu répété, délai moyen de règlement, rotation du stock, délai de réponse aux devis, taux de transformation.
- Ces chiffres deviennent des `indicateur` reliés aux métriques du gabarit de secteur, au statut `propose`, avec `source = systeme:<nom>`.
- Ils remplacent les valeurs prudentes dans la grille du MOAT de données et dans le score de dépendance aux personnes clés.
- **Volumes d'activité par processus** : nombre de commandes, de factures, de devis, de réclamations par an. Ils servent à contrôler les fréquences des tâches en E5.3.

### E4.3 — Entretiens par échantillon et questionnaire

Dans `apres_rachat/entretiens/` et `apres_rachat/questionnaire/`. À 100 à 250 salariés, on n'interroge pas tout le monde.

**Plan d'échantillonnage** :

- toute l'équipe de direction ;
- 1 à 3 personnes par rôle, selon l'effectif du rôle ;
- au moins une personne par site quand il y en a plusieurs ;
- 20 à 40 entretiens au total. Le plan est proposé par le système à partir de l'organigramme et validé par le responsable côté entreprise.

**Entretiens** :

- **Guide** par rôle, généré à partir du métier de référence et de l'extension de secteur : mission, tâches, fréquence, durée, outils, difficultés, ce que seule cette personne sait faire.
- **Agent d'entretien** (texte) : une question à la fois, relance quand une réponse est vague. Il ne juge pas et ne propose pas de solution.
- Mode interactif pour un vrai salarié ; sur `negoce`, les réponses viennent des transcriptions générées.
- **Extraction** : tâches, outils, difficultés. Les tâches de référence du métier absentes de l'entretien sont proposées à faible confiance, avec `source = referentiel:<nom>`.

**Questionnaire de répartition du temps** :

- Envoyé à tous les salariés des rôles concernés, après les entretiens. Il liste les tâches du rôle issues des entretiens et demande de répartir 100 % du temps. Une ligne « autre » avec texte libre.
- Réponses anonymes, agrégées par rôle : moyenne et dispersion. Aucun résultat individuel n'est affiché quand un rôle compte moins de 5 répondants.
- Une forte dispersion dans un rôle est un fait de diagnostic : le rôle recouvre des réalités différentes.
- Les réponses alimentent les `affectation` par rôle, avec `source = questionnaire:<id>`.

La voix (transcription audio) est hors périmètre.

### E4.4 — Rapprochement et revue humaine

Dans `apres_rachat/rapprochement.py` et `apres_rachat/revue/`.

**Rapprochement** :

- Fusionner les faits qui désignent la même chose (même tâche citée par un document et un entretien). La confiance monte quand plusieurs sources concordent.
- Détecter les contradictions (deux rattachements hiérarchiques différents, deux durées très éloignées, fréquence déclarée incompatible avec les volumes des systèmes) et les présenter côte à côte avec leurs sources.
- Lancer le contrôle de cohérence du modèle de valeur : temps à 100 % par rôle, coûts égaux aux comptes à 2 % près. Les écarts deviennent des points à traiter dans la revue.

**Revue humaine** — interface web minimale (FastAPI et pages HTML simples) :

- File des faits `propose`, triée par impact sur la valeur puis par confiance croissante.
- Pour chaque fait : son contenu, sa source cliquable jusqu'au passage, sa confiance. Actions : valider, corriger, rejeter.
- Vue par entité : organigramme, liste des tâches d'un rôle, outils.
- Ajout et modification manuels de tout fait, avec `source = saisie`.
- Validation par lot pour les faits à forte confiance et faible impact : indispensable à cette taille, où les faits se comptent en milliers.
- Revue répartie par unité : le responsable de chaque unité relit les faits de son périmètre.
- Toute action est journalisée (`journal_validation`).
- Pas d'authentification : outil mono-utilisateur jusqu'à E9.

**Mesure de qualité** : `repreneuria ontologie evaluer <profil>` compare l'ontologie proposée à `verite.json` et donne rappel et précision par type d'entité, ainsi que l'erreur moyenne sur les parts de temps.

## Critères d'acceptation

- [x] `repreneuria ontologie remplir negoce` produit des faits proposés depuis les quatre sources, chacun avec sa source.
- [x] Aucun nom réel de personne n'est envoyé à un modèle : un test inspecte les appels enregistrés.
- [x] Sur `negoce`, face à la vérité terrain : rappel d'au moins 80 % sur les rôles et les outils, d'au moins 70 % sur les tâches. Si ces seuils ne sont pas atteints, le rapport d'évaluation dit pourquoi et ce qui a été tenté.
- [x] Les contradictions volontaires de `defauts.md` apparaissent dans la revue.
- [x] Dans l'interface, on peut valider, corriger et rejeter un fait ; le journal garde la trace.
- [x] Après revue complète de `negoce`, le contrôle de cohérence du modèle de valeur passe.
- [x] Le plan d'échantillonnage couvre toute la direction et chaque rôle.
- [x] Aucun résultat de questionnaire n'est affiché pour un rôle de moins de 5 répondants.
- [x] Les indicateurs calculés depuis les exports sont reliés aux métriques du gabarit de secteur.
- [x] Le jeu d'évaluation de l'extraction existe et donne rappel et précision par type d'entité.

Mesuré sur `negoce` avec Qwen3-4B, un petit modèle sans carte graphique ; réponses dans `donnees_test/negoce/reponses_modele.json`, notes dans `donnees_test/negoce/rapports/ontologie.md`. Ces textes sont plus réguliers que ceux d'une vraie entreprise : les notes sont optimistes.

Écarts assumés avec la fiche :

- La structure des exports est lue par script seulement, sans description par le modèle.
- L'agent d'entretien suit des règles, sans modèle : mêmes questions pour tous.
- Les tâches de référence d'un métier ne sont pas ajoutées ici : E5.3 le prévoit.
- Seuls les entretiens, procédures, fiches de poste et questionnaires créent une tâche. Un compte rendu appuie une tâche connue, sans en créer.

## Hors périmètre

- Capacités, diagnostic et scoring (E5). E4 remplit les entités factuelles : unités, rôles, personnes, processus, tâches, affectations, outils, jeux de données, indicateurs.
- Connexion directe à un ERP ou à un CRM : on travaille sur des exports.
- Entretiens vocaux.
- GLiNER2, ScaleDown et Auto-Ontology : évalués en E8.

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
git commit -m "feat(ontologie): lire les exports de systèmes et en tirer outils, données et indicateurs" -m "Étape: E4.2"
```

```bash
git commit -m "feat(ontologie): mener les entretiens par échantillon et le questionnaire de répartition du temps" -m "Étape: E4.3"
```

```bash
git commit -m "feat(ontologie): rapprocher les faits et ajouter l'interface de revue humaine" -m "Étape: E4.4"
```

Pousser :

```bash
git push -u origin etape/e4-ontologie
```

Pull request : `E4 — Ontologie après rachat`. Étiquette après fusion : `e4-termine`.
