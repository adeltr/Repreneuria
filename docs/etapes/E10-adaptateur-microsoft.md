# E10 — Adaptateur Microsoft

## Objectif

Faire tourner les mêmes SOPs dans l'écosystème Microsoft. À 100 à 250 salariés, la plupart des cibles sont équipées de Microsoft 365, ce qui rend cette étape importante même si elle vient en dernier : données dans Fabric, workflows dans Power Automate, agents dans Copilot Studio, validation dans Teams.

Le cœur et les SOPs ne changent pas. Cette étape n'ajoute qu'un traducteur et des connecteurs.

## Contexte à lire

- `CLAUDE.md`, règles d'architecture 1 et 6
- `docs/etapes/E6-sops.md` (format SOP)
- `docs/etapes/E7-execution-open-source.md` (comportements à reproduire : niveaux d'autonomie, garde-fous, mesure)

## Prérequis

- E7 terminée. Cette étape peut être avancée si une PME pilote l'exige.
- **Un environnement Microsoft de test** : un tenant avec une capacité Fabric, Power Automate, Copilot Studio et Teams. Sans lui, l'adaptateur peut être écrit mais pas vérifié. À fournir par le porteur du projet avant de commencer.
- Les identifiants de cet environnement passent par des variables d'environnement, jamais par le dépôt.

## Avertissement

Les produits Microsoft évoluent vite et je n'ai pas pu vérifier leurs interfaces actuelles. **La première sous-étape est un essai de faisabilité.** Les sous-étapes suivantes s'adaptent à ce qu'il révèle. Lire la documentation officielle en vigueur avant d'écrire du code ; ne pas se fier à ce document pour les détails d'interface.

## Correspondance visée

| Brique open source (E7) | Équivalent Microsoft | Rôle |
|---|---|---|
| PostgreSQL, ontologie | Fabric : Lakehouse sur OneLake, modèle sémantique | Héberger les données et l'ontologie exportée |
| Graphe LangGraph | Flux Power Automate | Enchaîner les étapes d'une SOP |
| Classe d'agent | Agent Copilot Studio | Exécuter une étape d'agent |
| File de validation | Approbations dans Teams | Valider, corriger, refuser |
| Couche modèles | Azure AI Foundry | Servir les modèles |
| Tables de traces | Historique d'exécution des flux, évaluations Foundry | Tracer et mesurer |

## Sous-étapes

### E10.1 — Essai de faisabilité

Sans écrire l'adaptateur, répondre par l'expérience à ces questions, dans `docs/references/microsoft-faisabilite.md` :

1. Peut-on créer un flux Power Automate par programme (interface de Dataverse, solution importée) à partir d'une définition générée ? Sinon, quel est le chemin le plus automatisable ?
2. Peut-on créer ou configurer un agent Copilot Studio par programme, avec une consigne et une sortie structurée ?
3. Un flux peut-il appeler un agent et récupérer une sortie typée exploitable par l'étape suivante ?
4. Comment une approbation Teams renvoie-t-elle une version corrigée, et pas seulement oui ou non ?
5. Comment écrire les tables de l'ontologie dans un Lakehouse (format Delta) et les relier dans un modèle sémantique ? Fabric propose-t-il un objet « ontologie » utilisable ?
6. Comment récupérer l'historique d'exécution et les coûts pour alimenter la mesure ?
7. Quelles licences faut-il par utilisateur et par capacité, et à quel coût mensuel pour une PME de 150 personnes dont 30 valideurs ?
8. L'entreprise utilise-t-elle Dynamics 365 ou un autre ERP ? Quels connecteurs Power Automate existent pour lui ?

Pour chaque question : ce qui a été testé, le résultat, la référence de documentation. Conclure par une recommandation : adaptateur complet, adaptateur partiel avec étapes manuelles, ou abandon motivé.

**Arrêt obligatoire après E10.1** : présenter la recommandation et le coût de licences au porteur du projet avant de continuer.

### E10.2 — Export de l'ontologie vers Fabric

Dans `adaptateurs/microsoft/fabric.py`.

- Exporter les tables de l'ontologie d'une entreprise au format Delta dans un Lakehouse.
- Un espace de travail Fabric par entreprise : le cloisonnement suit `entreprise_id`.
- Seuls les faits `valide` sont exportés. Les colonnes de provenance sont conservées.
- La pseudonymisation est conservée : la table de correspondance des noms n'est pas exportée.
- Export complet puis export des seules modifications.
- Générer la définition du modèle sémantique : tables, relations, mesures de base (coût par tâche, valeur par capacité).

### E10.3 — Traduction des SOPs en flux

Dans `adaptateurs/microsoft/flux.py`.

- Traduire une SOP `validee` en définition de flux Power Automate, selon le chemin retenu en E10.1.
- Correspondance : déclencheur, étape `agent` (appel de l'agent Copilot Studio), étape `outil` (connecteur), étape `regle` (condition), validation (approbation Teams), escalade (approbation adressée à un autre rôle).
- Reproduire les garde-fous de E7 : outils autorisés, données interdites retirées, niveau d'autonomie vérifié avant toute action extérieure, échéance dépassée qui escalade sans exécuter.
- Ce qui ne peut pas être traduit est listé dans un rapport de traduction ; la SOP n'est pas déployée en silence avec un comportement dégradé.
- Traduire les fiches d'agent en configuration d'agent Copilot Studio.

### E10.4 — Mesure et parité

Dans `adaptateurs/microsoft/mesure.py`.

- Rapatrier l'historique d'exécution, les décisions d'approbation et les coûts dans les tables `execution`, `execution_etape` et `demande_validation` du cœur. Le tableau de bord de E7 fonctionne alors à l'identique pour les deux stacks.
- **Test de parité** : la même SOP, avec les mêmes entrées, exécutée sur les deux stacks. Comparer les étapes parcourues, les validations demandées et les sorties. Documenter les écarts.

## Critères d'acceptation

- [ ] `docs/references/microsoft-faisabilite.md` répond aux 8 questions avec des essais réels.
- [ ] La recommandation de E10.1 a été validée par le porteur du projet.
- [ ] L'ontologie de `negoce` est visible dans un Lakehouse, sans nom réel de personne.
- [ ] Une SOP de `negoce` s'exécute dans Power Automate, avec un agent Copilot Studio et une approbation Teams.
- [ ] Le tableau de bord affiche cette exécution à côté de celles de la stack open source.
- [ ] Le test de parité est documenté.
- [x] Aucun identifiant Microsoft dans le dépôt.
- [x] Aucun import d'un SDK Microsoft hors de `adaptateurs/microsoft/`.

État au 30 décembre 2026 : E10.1 faite sur documentation, sans essai réel, faute d'environnement Microsoft. Arrêt obligatoire : la recommandation (adaptateur partiel) attend la décision du porteur du projet.

## Hors périmètre

- Remplacer le cœur par des services Microsoft : l'ontologie de référence reste dans PostgreSQL.
- Power BI au-delà du modèle sémantique de base.
- Déploiement chez un client réel.

## Git

Branche :

```bash
git checkout -b etape/e10-microsoft
```

Commits :

```bash
git commit -m "docs(microsoft): consigner l'essai de faisabilité Fabric, Power Automate et Copilot Studio" -m "Étape: E10.1"
```

```bash
git commit -m "feat(microsoft): exporter l'ontologie validée vers un Lakehouse Fabric" -m "Étape: E10.2"
```

```bash
git commit -m "feat(microsoft): traduire les SOPs en flux Power Automate et agents Copilot Studio" -m "Étape: E10.3"
```

```bash
git commit -m "feat(microsoft): rapatrier les exécutions et vérifier la parité entre les deux stacks" -m "Étape: E10.4"
```

Pousser :

```bash
git push -u origin etape/e10-microsoft
```

Pull request : `E10 — Adaptateur Microsoft`. Étiquette après fusion : `e10-termine`.
