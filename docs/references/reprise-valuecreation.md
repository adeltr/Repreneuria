# Référence — reprise de Valuecreation en Python

Le dépôt `adeltr/Valuecreation` (dossier `value-cockpit/`, version `a926582`) contient déjà le cœur d'un outil de création de valeur pour le private equity, en TypeScript, avec 47 tests qui passent. Repreneuria en reprend la conception et la logique, **portées en Python**. Ce document dit quoi reprendre, où le mettre, et comment il s'articule avec le reste.

## 1. Pourquoi porter plutôt que réutiliser tel quel

Tout Repreneuria est en Python : un seul langage, une seule chaîne de tests, et un accès direct aux bibliothèques d'agents et de modèles. Le cœur de `value-cockpit` est court (environ 700 lignes hors tests). Le porter coûte peu ; ses tests servent de spécification.

`Valuecreation` reste la source d'origine. Une fois le port terminé et vérifié, c'est la version Python de Repreneuria qui évolue.

## 2. Ce qui est repris

| Brique de `value-cockpit` | Fichiers d'origine | Module Python cible | Étape |
|---|---|---|---|
| Vocabulaire du socle | `src/ontology/base.ts` | `coeur/vocabulaire/socle.py` | E1.1 |
| Extensions par secteur | `src/ontology/sectors/saas.ts`, `aero.ts` | `coeur/vocabulaire/secteurs/` | E1.1 |
| Registre du vocabulaire actif | `src/ontology/registry.ts` | `coeur/vocabulaire/registre.py` | E1.1 |
| Contexte JSON-LD (alignement FIBO) | `src/ontology/context.jsonld` | `coeur/vocabulaire/contexte.jsonld` | E1.1 |
| Types du domaine | `src/domain/types.ts`, `schemas.ts` | `coeur/domaine/` (modèles Pydantic) | E1.1 |
| Évaluation de formules | `src/engine/formula.ts` | `coeur/moteur/formule.py` | E1.2 |
| Tri topologique | `src/engine/graph.ts` | `coeur/moteur/graphe.py` | E1.2 |
| Résolveur | `src/engine/resolver.ts` | `coeur/moteur/resolveur.py` | E1.2 |
| Scénarios | `src/engine/scenario.ts` | `coeur/moteur/scenario.py` | E1.2 |
| Gabarits de secteur | `src/templates/saas.ts`, `aero.ts` | `coeur/gabarits/` | E1.2 |
| Contrat du copilote | `src/copilot/proposal.ts`, `ingest.ts` | `coeur/copilote/` | E1.5 |
| Catalogue d'analyses | `src/catalog/`, `scripts/build-catalog.ts`, `data/analysis-library/` | `coeur/catalogue/` | E1.5 |

Non repris : le serveur mandataire Express (`src/server/`), remplacé par la couche modèles de Repreneuria, et la configuration Vite et React.

## 3. Les quatre invariants, repris tels quels

Ils s'appliquent à tout Repreneuria, pas seulement au cœur.

1. **Aucun chiffre produit par un LLM dans un livrable.** Un résultat de scénario porte `calcule_par = "moteur"`, seule valeur admise. Une proposition du copilote n'a aucun champ de résultat chiffré.
2. **Aucun score de confiance sans base.** Une confiance est invalide sans `base_confiance` non vide.
3. **Le vocabulaire contraint la génération.** Toute catégorie de levier, de cause ou tout code de métrique hors du vocabulaire actif est rejeté. Ajouter un terme, c'est l'ajouter au socle ou à une extension, avec son identifiant dans le contexte JSON-LD, dans le même commit.
4. **Validation par l'analyste avant simulation.** Ce que propose le copilote naît au statut `hypothese`. Un scénario n'accepte que des leviers `valide`. Le moteur lève une erreur explicite sinon.

Conventions reprises : moteur pur (ni entrée-sortie, ni date, ni aléatoire) ; le moteur n'importe jamais le vocabulaire ni le copilote ; montants non arrondis, arrondi seulement à l'affichage ; tests écrits avant le code.

## 4. Le modèle en quatre couches

```
C0  Contexte et thèse      secteur, modèle d'affaires → choisit le gabarit
C1  Pont de valeur         MOIC entre l'entrée et la sortie
C2  Métriques financières  chiffre d'affaires, coûts, BFR, investissements, flux
C3  Métriques opérationnelles du secteur
```

La causalité remonte : C3 → C2 → C1. Repreneuria ajoute une couche en dessous :

```
C4  Organisation           rôles, tâches, capacités, SOPs, agents
```

C'est le lien entre les deux projets : **ce que font les agents (C4) déplace des métriques opérationnelles et financières (C3, C2), ce qui déplace le MOIC (C1).**

### Pont de valeur en deux points

```
FONDS_PROPRES_ENTREE = EBITDA_ENTREE × MULTIPLE_ENTREE − DETTE_NETTE_ENTREE
EBITDA_SORTIE        = f(métriques, DUREE)            fourni par le gabarit du secteur
DETTE_NETTE_SORTIE   = DETTE_NETTE_ENTREE − FLUX_ANNUEL × DUREE
FONDS_PROPRES_SORTIE = EBITDA_SORTIE × MULTIPLE_SORTIE − DETTE_NETTE_SORTIE
MOIC                 = FONDS_PROPRES_SORTIE / FONDS_PROPRES_ENTREE
```

Le multiple de sortie est une hypothèse posée par l'analyste, jamais un levier proposé par le copilote.

Les codes de métriques d'origine sont en anglais (`REVENUE`, `EBITDA_ENTRY`, `DSO`, `MOIC`…). **On les garde en anglais** : ce sont des identifiants alignés sur FIBO, et les changer casserait la correspondance avec `Valuecreation`. Les libellés affichés sont en français.

## 5. Articulation avec le modèle de valeur des tâches

Repreneuria chiffre la valeur tâche par tâche (`docs/references/modele-de-valeur.md`). Le moteur de scénarios raisonne en leviers sur des métriques. Les deux se raccordent ainsi :

| Modèle de valeur des tâches | Devient, dans le moteur de scénarios |
|---|---|
| Valeur nette d'un groupe de tâches (une SOP candidate) | Un **levier** sur une métrique d'entrée |
| Tâche, coût, part libérée, voie de capture | La `base_confiance` du levier : le calcul détaillé qui le fonde |
| Voie de capture confirmée par un humain | Passage du levier de `hypothese` à `valide` |
| Scénarios bas, central, haut | Trois scénarios avec des deltas différents |
| Leviers de trésorerie (délais clients, stock) | Leviers sur `DSO` et `DIO` |
| Leviers de chiffre d'affaires non comptés | Leviers laissés en `hypothese`, donc exclus de toute simulation |

Correspondance des leviers d'agents avec les catégories du socle :

| Levier d'agents | Catégorie de levier | Métrique visée |
|---|---|---|
| Temps de traitement, sous-traitance évitée | `COST_OPS` | `OPEX` |
| Achats mieux négociés ou mieux suivis | `COST_PROCUREMENT` | `COGS` |
| Encaissement plus rapide | `WC_DSO` | `DSO` |
| Stock ajusté | `WC_DIO` | `DIO` |
| Paiement des fournisseurs à l'échéance | `WC_DPO` | `DPO` |
| Délai de réponse, couverture complète | `VOLUME` | `REVENUE` |

Conséquence : il n'y a **qu'un seul calcul de MOIC**, celui du moteur de scénarios. Le modèle de valeur des tâches produit des leviers ; il ne calcule pas de MOIC lui-même.

Limite reprise de `Valuecreation` : deux leviers sur la même métrique s'additionnent, sans interaction entre eux. Tout rapport le mentionne.

## 6. S'adapter à n'importe quelle entreprise : socle et extensions

Le **vocabulaire actif** d'une analyse est l'union du socle et de l'extension du secteur de l'entreprise. Repreneuria étend ce principe à l'organisation.

Une extension de secteur fournit :

| Élément | Origine |
|---|---|
| Métriques opérationnelles, avec unité | `Valuecreation` |
| Formules de liaison vers les métriques financières (le gabarit) | `Valuecreation` |
| Catégories de leviers propres au secteur | `Valuecreation` |
| Catégories de causes propres au secteur | `Valuecreation` |
| Processus types (codes APQC) et capacités types | Ajout Repreneuria |
| Rôles types (codes ROME et O\*NET) | Ajout Repreneuria |
| Outils et sources de données habituels du secteur | Ajout Repreneuria |
| Sources externes utiles au secteur | Ajout Repreneuria |

Elle déclare aussi ce qui **reste qualitatif** : un risque réglementaire ou géopolitique devient une catégorie de cause, pas une formule.

### Ajouter un secteur

1. Créer `coeur/vocabulaire/secteurs/<secteur>.py` et `coeur/gabarits/<secteur>.py`.
2. Ajouter les identifiants au contexte JSON-LD.
3. Écrire les tests miroirs : registre, gabarit, et un test de bout en bout « levier → MOIC ».
4. Ne toucher à aucun fichier du moteur. **Si l'ajout d'un secteur oblige à modifier le moteur, c'est un défaut de conception à signaler.**

Secteurs au départ : `saas` et `aero`, repris de `Valuecreation`, et `distribution`, écrit pour l'entreprise de test. Le secteur de chaque PME pilote s'ajoute par cette procédure.

## 7. Vérification du port

- Chaque fichier de test de `value-cockpit` a son équivalent `pytest`, avec les mêmes cas et les mêmes valeurs attendues.
- Les 47 tests d'origine passent tous en Python.
- Les cas de bout en bout d'origine donnent le même MOIC à 1e-9 près.
- `mathjs` est remplacé par un évaluateur maison fondé sur le module `ast` de Python, limité aux nombres, aux identifiants de métriques et aux opérateurs `+ - * / ^` et parenthèses. Aucun appel de fonction, aucun attribut, aucun `eval`.
