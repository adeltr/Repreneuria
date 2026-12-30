# E5 — Design organisationnel

## Objectif

À partir de l'ontologie validée, produire le dossier de design de l'entreprise : diagnostic, carte des capacités, estimation des tâches, structure cible, et scoring qui dit où placer les agents et combien de valeur cela crée.

## Contexte à lire

- `CLAUDE.md`
- **`docs/references/design-organisationnel.md` en entier** : c'est la méthode de cette étape. Chaque sous-étape ci-dessous en applique une section.
- `docs/references/modele-de-valeur.md`, sections 1 à 3, 5 et 9
- `docs/references/agents.md`, sections 1, 3 et 5 (types d'agents, type par service, leviers de valeur)
- `docs/etapes/E1-coeur-commun.md`, sections E1.3 et E1.4 (entités `capacite`, `tache`, `decision` ; conversion en leviers)
- `docs/references/reprise-valuecreation.md`, section 5 (des tâches aux leviers du moteur)

## Prérequis

E4 terminée et l'ontologie de `negoce` revue. Mettre au point sur `negoce`, puis appliquer au pilote.

## Règles communes aux cinq sous-étapes

- **Le LLM propose, le code calcule, l'humain valide.** Toute mesure chiffrée (étendue de contrôle, coût, valeur) est calculée par du code testé. Le LLM sert à classer, rapprocher et rédiger.
- Chaque sous-étape écrit ses résultats en base au statut `propose` et produit un livrable Markdown dans `dossiers/<entreprise>/`.
- Chaque livrable se termine par une section « À valider » : les choix que l'humain doit confirmer avant la sous-étape suivante.
- Une sous-étape ne démarre que si les faits de la précédente sont validés. La commande refuse sinon, sauf option `--brouillon`.
- Le dossier complet tient en moins de 30 pages, avec une synthèse de 2 pages pour la direction.
- Les sous-étapes s'enchaînent dans l'ordre : la structure vient après les capacités et les tâches, jamais avant.

## Sous-étapes

### E5.1 — Diagnostic

Méthode : section 3 de la référence. Code dans `design_orga/diagnostic.py`.

- Calculer les 5 mesures : étendue de contrôle par encadrant, niveaux hiérarchiques, part des tâches à personne unique, taux de formalisation des processus, nombre de ressaisies.
- Isoler les tâches du dirigeant et des personnes clés : leur part de leur temps, et lesquelles eux seuls savent faire.
- Analyser la structure par unité : étendue de contrôle de chaque encadrant, nombre de niveaux entre la direction et le terrain, unités en doublon entre sites.
- Exploiter la dispersion du questionnaire : un rôle dont les réponses divergent fortement est signalé.
- Faire noter par le LLM les 5 dimensions de la grille, de 1 à 5, **uniquement à partir des faits et mesures fournis**. Chaque note cite ses faits.
- Produire au plus 7 constats, classés par impact.
- Livrable : `diagnostic.md`.

Commande : `repreneuria design diagnostic <entreprise>`.

### E5.2 — Capacités

Méthode : section 4 de la référence. Code dans `design_orga/capacites.py`.

- Partir des 9 domaines de niveau 1 de la référence et des capacités types de l'extension de secteur. Le LLM propose les capacités de niveau 2 à partir des processus de l'ontologie et du PCF d'APQC, puis rattache chaque processus à une capacité.
- Chaque capacité est formulée par ce qu'elle produit. Un test rejette les libellés qui sont des noms de service ou d'outil.
- Classer chaque capacité : différenciante, nécessaire ou support. Une capacité différenciante doit être reliée à un MOAT noté au moins 2 en E3. Contrôle : entre 3 et 6 capacités différenciantes ; sinon signaler.
- Noter la maturité sur les 5 dimensions. Les notes « personnes », « processus », « technologie » et « données » s'appuient sur des mesures de l'ontologie (personne unique, procédure écrite, type d'outil, jeux de données). La maturité de la capacité est la plus basse des 5.
- Fixer la maturité cible selon la classe et calculer les écarts.
- Livrable : `capacites.md` avec la carte (tableau par domaine), le classement, les notes et les écarts triés.

Commande : `repreneuria design capacites <entreprise>`.

### E5.3 — Estimation des tâches

Méthode : section 5 de la référence. Code dans `design_orga/taches.py`.

- Compléter les tâches de l'ontologie avec les tâches de référence manquantes du métier (statut `propose`, faible confiance).
- Vérifier et compléter les attributs de chaque tâche : fréquence, durée, entrées, règles, nature, tolérance à l'erreur, données disponibles. Le LLM propose les attributs manquants à partir des descriptions.
- Rattacher chaque tâche à un processus, une capacité et un compte.
- Contrôles : temps à 100 % par rôle ; coûts égaux aux comptes à 2 % près ; cohérence entre fréquence × durée et part de temps déclarée, avec signalement au-delà de 25 % d'écart ; cohérence entre les fréquences et les volumes d'activité lus dans les systèmes (E4.2).
- Chaque estimation porte son niveau de confiance et son origine : `questionnaire`, `entretien`, `systeme`, `document`, `referentiel` ou `estime`.
- Livrable : `taches.md`, tableau par coût annuel décroissant, avec la part de la masse salariale couverte par des estimations d'origine `questionnaire`, `entretien` ou `systeme`.

Commande : `repreneuria design taches <entreprise>`.

### E5.4 — Design structurel

Méthode : section 6 de la référence. Code dans `design_orga/structure.py`.

- **Critères de design** : le LLM en propose 4 à 6 à partir du diagnostic et des capacités différenciantes. L'humain les valide avant la suite.
- **Options** : générer 2 ou 3 structures cibles en regroupant les capacités, sans partir de l'organigramme actuel. Chaque option décrit ses unités, ses rôles et le placement des agents.
- **Notation** : chaque option est notée contre chaque critère, avec une justification. Une option est recommandée.
- **Rôles cibles** : pour chaque rôle, mission, tâches conservées, tâches confiées à un agent, tâches nouvelles. La supervision d'agents est une tâche avec un temps estimé.
- **Droits de décision** : tableau RAPID pour les 10 à 15 décisions principales. Écrire les lignes `decision`.
- **Contrôles codés** (règles de la section 6 de la référence) :
  - aucun agent sans rôle humain responsable ;
  - aucune capacité différenciante avec un agent comme décideur ;
  - toute tâche confiée à un agent a un chemin d'escalade vers un rôle nommé ;
  - la charge de validation d'une personne ne dépasse pas le seuil configuré ;
  - la charge de chaque rôle après transformation est recalculée en équivalents temps plein. Un rôle dont la charge baisse de plus de 40 % est signalé : il est à redéfinir.
- **Plan de transition** par rôle : ce qui change, dans quel ordre, quelle formation, quel effectif concerné.
- **Volet social** : le plan liste les changements qui relèvent de l'information ou de la consultation du comité social et économique. Il ne tranche rien : c'est une liste à remettre au conseil de l'entreprise.
- Livrable : `structure-cible.md`.

Cette sous-étape utilise les modes de E5.5. Les deux se calculent ensemble : lancer d'abord la notation d'automatisabilité de E5.5, puis le design, puis la valeur finale.

Commande : `repreneuria design structure <entreprise>`.

### E5.5 — Scoring : où placer les agents, combien de valeur

Méthode : section 7 de la référence et modèle de valeur. Code dans `design_orga/scoring.py`.

- **Automatisabilité** : le LLM propose les 6 notes de chaque tâche à partir de ses attributs, avec une justification d'une phrase par note. Les notes sont au statut `propose` ; la revue se fait dans l'interface de E4, triée par coût annuel décroissant.
- **Mode recommandé** par tâche, avec les plafonds (part physique, capacité différenciante).
- **Voie de capture** : proposée par le LLM, **toujours confirmée par l'humain**. Sans confirmation, la valeur de la tâche reste nulle.
- **Valeur** : appeler le modèle de valeur. Sortir la valeur nette par tâche, par processus, par capacité et par rôle, en 3 scénarios.
- **Type d'agent et service** : pour chaque tâche en mode augmenté ou automatisé, proposer le type d'agent parmi les huit et le service concerné, d'après `docs/references/agents.md`, sections 1 et 3.
- **Leviers autres que le temps** : pour chaque SOP candidate, chiffrer les leviers applicables (section 9 du modèle de valeur). Les leviers de chiffre d'affaires restent en « potentiel non compté ».
- **Priorité** : classer les tâches, puis les regrouper en SOPs candidates. Une SOP candidate est un enchaînement de tâches d'un même processus.
- **Leviers** : chaque SOP candidate devient un ou plusieurs leviers du moteur de scénarios (`coeur/valeur/vers_leviers.py`), au statut `hypothese`. Un levier passe à `valide` quand sa voie de capture est confirmée.
- **MOIC recalculé par le moteur de scénarios** avec les leviers validés, et comparaison ligne à ligne avec l'estimation de E3. Expliquer l'écart : profil de secteur trop optimiste, voies de capture absentes, tâches non prévues.
- Livrable : `scoring.md` avec le tableau priorisé, une vue par service (quels agents, sur quelles tâches, pour quelle valeur), la liste des SOPs candidates pour E6, les totaux décomposés en cinq lignes et l'écart avec E3.

Commande : `repreneuria design scoring <entreprise>`.

## Critères d'acceptation

- [x] `repreneuria design tout negoce --brouillon` enchaîne les 5 sous-étapes et produit les 5 livrables.
- [x] Sans `--brouillon`, une sous-étape refuse de démarrer si la précédente a des faits non validés.
- [x] Les défauts volontaires de `donnees_test/negoce/defauts.md` apparaissent dans les constats du diagnostic.
- [x] La carte compte entre 3 et 6 capacités différenciantes, chacune reliée à un MOAT.
- [x] Les mesures du diagnostic et les contrôles du design structurel sont testés sur un jeu écrit à la main.
- [x] Aucune valeur en euros n'apparaît pour une tâche sans voie de capture confirmée.
- [x] `scoring.md` contient l'écart entre le MOIC de E3 et le MOIC recalculé, avec son explication.
- [x] Le dossier de `negoce` est commité dans `donnees_test/negoce/rapports/design/`.
- [x] Chaque SOP candidate a ses leviers ; le MOIC recalculé vient du moteur de scénarios.
- [x] Le plan de transition contient la liste des points à soumettre au conseil pour le comité social et économique.
- [x] Le dossier complet fait moins de 30 pages.

Mesuré sur `negoce`, avec Qwen3-4B et une relecture humaine **simulée** (`relire-essai`). Pour refaire le dossier :

```bash
LLM_BASE_URL=factice://donnees_test/negoce/reponses_modele.json uv run repreneuria ontologie remplir negoce
```

```bash
uv run repreneuria ontologie relire-essai negoce
```

Puis, avec `LLM_BASE_URL=factice://donnees_test/negoce/reponses_design.json`, dans cet ordre : `design relire-essai`, `design capacites`, `design relire-essai`, `design taches`, `design relire-essai`, `design tout`.

Écarts assumés avec la fiche :

- **Le modèle ne donne aucun chiffre.** Il range les tâches dans des catégories ; les notes d'automatisabilité, de maturité et de diagnostic sont calculées.
- **Le type d'agent et le service viennent de règles** (verbe de la tâche, nom du processus) : le petit modèle s'y trompait trop souvent.
- **Critères et options de structure sont calculés**, pas proposés par le modèle.
- **Les tâches de référence d'un métier ne sont pas ajoutées** : le référentiel chargé est en anglais, et ROME n'est pas encore vérifié (E2).

Ce que vaut Qwen3-4B face à la vérité terrain de `negoce`, avant relecture : 57 % des processus rattachés à la bonne capacité, 27 à 71 % des catégories justes selon l'attribut, et le même mode recommandé dans 43 % des cas. **Un modèle de cette taille ne suffit pas pour noter les tâches** : refaire l'essai avec un modèle plus grand avant un pilote.

## Hors périmètre

- Écriture des SOPs (E6).
- Le pilote 2 et son extension de secteur : jalon J4.
- Rémunération, contrats de travail, obligations sociales : le plan de transition les signale comme points à traiter avec un conseil.

## Git

Branche :

```bash
git checkout -b etape/e5-design-orga
```

Commits :

```bash
git commit -m "feat(design-orga): produire le diagnostic en cinq dimensions avec ses mesures" -m "Étape: E5.1"
```

```bash
git commit -m "feat(design-orga): construire la carte des capacités, leur classement et leur maturité" -m "Étape: E5.2"
```

```bash
git commit -m "feat(design-orga): estimer le temps et le coût de chaque tâche" -m "Étape: E5.3"
```

```bash
git commit -m "feat(design-orga): concevoir la structure cible, les rôles et les droits de décision" -m "Étape: E5.4"
```

```bash
git commit -m "feat(design-orga): noter l'automatisabilité et chiffrer la valeur par tâche" -m "Étape: E5.5"
```

```bash
git commit -m "data(design-orga): ajouter le dossier de design de l'entreprise de test" -m "Étape: E5"
```

Pousser :

```bash
git push -u origin etape/e5-design-orga
```

Pull request : `E5 — Design organisationnel`. Étiquette après fusion : `e5-termine`.
