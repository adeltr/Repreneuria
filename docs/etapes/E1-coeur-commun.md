# E1 — Cœur commun

## Objectif

Construire le cœur dont tout le reste dépend, en reprenant en Python le moteur et le vocabulaire de `Valuecreation`, puis en y ajoutant l'ontologie de l'organisation et le modèle de valeur des tâches. À la fin, une entreprise saisie à la main donne un gain par tâche, des leviers, et un MOIC calculé par le moteur de scénarios.

## Contexte à lire

- `CLAUDE.md`, règles d'architecture
- **`docs/references/reprise-valuecreation.md` en entier** : quoi porter, où, les quatre invariants, l'articulation avec le modèle de valeur
- `docs/references/modele-de-valeur.md` en entier
- `docs/references/design-organisationnel.md`, sections 4 et 5 (capacités, attributs d'une tâche)

## Prérequis

- E0 terminée.
- Une copie locale en lecture de `adeltr/Valuecreation`, version `a926582`, hors du dépôt Repreneuria. Elle sert de référence pour le port. Ne pas copier ses fichiers TypeScript ni `node_modules` dans Repreneuria.

## Sous-étapes

### E1.1 — Vocabulaire en couches et registre

Port de `src/ontology/` et `src/domain/`. Cible : `coeur/vocabulaire/` et `coeur/domaine/`.

- `socle.py` : types de nœuds, unités, types de delta, catégories de leviers et de causes du socle, codes et unités des métriques du socle. Mêmes valeurs que `base.ts`.
- `secteurs/saas.py` et `secteurs/aero.py` : reprises de l'origine.
- `secteurs/distribution.py` : nouvelle extension pour l'entreprise de test (négoce et distribution entre professionnels). Métriques opérationnelles proposées : taux de service, rotation du stock, taux de transformation des devis, panier moyen, part de commandes répétées. À relire par le porteur du projet.
- `registre.py` : `vocabulaire_actif(secteur)` renvoie l'union du socle et de l'extension, avec les fonctions de contrôle d'appartenance.
- `contexte.jsonld` : un identifiant par terme, aligné sur FIBO quand le concept existe.
- `coeur/domaine/` : modèles Pydantic de `Entreprise`, `Metrique`, `Noeud`, `Arete`, `CauseRacine`, `Levier`, `Scenario`, `LevierDeScenario`, `Hypothese`, `ResultatDeScenario`. `ResultatDeScenario.calcule_par` n'admet que la valeur `"moteur"`. `Levier.base_confiance` est obligatoire et non vide.
- **Extension du contrat d'un secteur** à l'organisation (section 6 de la référence) : processus types, capacités types, rôles types, outils habituels, sources externes utiles.
- Porter `registry.test.ts`, `base.test.ts`, `context.test.ts`, `schemas.test.ts`.

### E1.2 — Moteur déterministe et gabarits

Port de `src/engine/` et `src/templates/`. Cible : `coeur/moteur/` et `coeur/gabarits/`.

- `formule.py` : évaluateur fondé sur le module `ast`, limité aux nombres, identifiants, `+ - * / ^` et parenthèses. Le `^` des formules d'origine est la puissance. Résultat non fini : erreur. `dependances(formule)` renvoie les codes référencés.
- `graphe.py` : tri topologique ; un cycle lève une erreur qui donne le chemin.
- `resolveur.py` : évalue les métriques dans l'ordre ; une dépendance manquante nomme la métrique et son demandeur.
- `scenario.py` : hypothèses de l'analyste sur des entrées seulement ; leviers `valide` seulement ; delta absolu ou relatif ; puis résolution. Mêmes erreurs explicites que l'origine.
- `gabarits/saas.py`, `aero.py` : mêmes formules que l'origine. `gabarits/distribution.py` : nouveau, avec le pont de valeur en deux points.
- Le moteur n'importe ni le vocabulaire, ni le copilote, ni la base.
- Porter tous les tests de `engine/` et de `templates/`, dont les cas de bout en bout.

### E1.3 — Ontologie de l'organisation

La couche C4. Cible : `coeur/organisation/`. Le modèle est le même pour toutes les entreprises ; le secteur n'apporte que des valeurs types.

**Colonnes communes à toutes les tables** :

| Colonne | Rôle |
|---|---|
| `id` | Clé (UUID) |
| `entreprise_id` | Cloisonnement, indexé |
| `source` | `saisie`, `document:<id>`, `entretien:<id>`, `questionnaire:<id>`, `systeme:<nom>`, `referentiel:<nom>`, `modele:<nom>` |
| `confiance` | 0 à 1 ; 1 pour une saisie humaine |
| `statut` | `propose`, `valide`, `rejete` |
| `cree_le`, `modifie_le` | Horodatage |

**Entités** :

| Entité | Champs propres | Liens |
|---|---|---|
| `entreprise` | nom, siren, code_naf, secteur, effectif | — |
| `unite` | nom, niveau | unité parente |
| `role` | intitule, mission, code_rome, code_onet, effectif | unité, rôle supérieur |
| `personne` | pseudonyme, cout_charge_an, heures_an, est_personne_cle | rôle |
| `capacite` | nom, niveau (1 à 3), classe, maturités actuelle et cible sur 5 dimensions | capacité parente, moat |
| `processus` | nom, code_apqc, est_ecrit | capacité |
| `tache` | libelle, frequence_an, duree_min, entrees, regles, nature, tolerance_erreur, donnees_disponibles | processus, rôle, compte |
| `affectation` | part_temps, effectif_concerne | rôle ou personne, tâche |
| `outil` | nom, type, a_une_api | — |
| `jeu_de_donnees` | nom, profondeur_annees, structure, fraicheur, droits | outil |
| `indicateur` | nom, unite, valeur, periode | capacité ou processus, métrique |
| `compte` | numero_pcg, libelle, montant, exercice | — |
| `moat` | type, note (0 à 3), justification | — |
| `decision` | libelle | rôles R, A, P, I, D (RAPID) |

- **Affectation par rôle** : dans une entreprise de 100 à 250 salariés, on ne décrit pas chaque personne. Une affectation porte sur un rôle et son effectif. L'affectation par personne reste possible pour la direction et les personnes clés.
- `personne` ne stocke jamais de nom réel : un pseudonyme stable par entreprise. La table de correspondance vit hors de l'ontologie et n'est jamais exposée aux modèles.
- `indicateur` peut pointer vers une `Metrique` du moteur : c'est le lien entre C4 et C3.
- Dépôt générique : toute requête filtre par `entreprise_id`. Un test vérifie qu'on ne lit pas une autre entreprise.
- `valider(fait)` et `rejeter(fait)` changent le statut et écrivent dans `journal_validation`.
- Migration Alembic.

### E1.4 — Modèle de valeur des tâches et production de leviers

Implémenter `docs/references/modele-de-valeur.md`, sections 1 à 3 et 9, dans `coeur/valeur/`.

- `parametres.yaml` : tous les poids, seuils et taux, avec bornes basse, centrale et haute. Aucun chiffre en dur.
- `cout.py` : coût annuel par tâche à partir des affectations, par rôle ou par personne.
- `controle.py` : rapprochement entre coûts des tâches et montant des comptes ; erreur explicite au-delà de 2 % d'écart, avec la liste des comptes en défaut.
- `automatisabilite.py` : note à 6 critères, plafonds, mode recommandé.
- `capture.py` : voie de capture par tâche, « confort » par défaut.
- `valeur.py` : gain brut, coût de fonctionnement, valeur nette, priorité, en 3 scénarios.
- `leviers.py` : leviers autres que le temps ; refus du double compte.
- **`vers_leviers.py`** : convertit la valeur d'un groupe de tâches en `Levier` du moteur, selon la table de correspondance de la référence, section 5. Le calcul détaillé va dans `base_confiance`. Le levier naît `hypothese` ; il passe à `valide` quand la voie de capture est confirmée.
- **Aucun calcul de MOIC ici** : le MOIC vient du moteur de scénarios (E1.2).
- Fonctions pures, sur des objets Pydantic.
- Par défaut, seuls les faits `valide` entrent dans un calcul. Option explicite `inclure_proposes` pour les estimations ; le résultat porte alors la mention « contient des faits non validés ».

### E1.5 — Couche modèles et contrat du copilote

Cible : `coeur/modeles/`, `coeur/copilote/`, `coeur/catalogue/`.

- `modeles/client.py` : client unique vers une API compatible OpenAI (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`).
- `appel_type(schema, consigne, contenu)` : renvoie un objet Pydantic validé ; 2 relances au plus si la sortie ne respecte pas le schéma.
- Chaque appel est enregistré dans `appel_modele` : modèle, durée, jetons, étape appelante.
- Modèle factice pour les tests (`LLM_BASE_URL=factice://`). Aucun test ne dépend d'un vrai modèle.
- **Port du contrat du copilote** : `proposition.py` (schéma strict construit à partir du vocabulaire actif, rejet de tout terme hors vocabulaire, suppression de tout champ de résultat ou d'hypothèse de scénario) et `ingestion.py` (source `modele`, statut `hypothese`).
- **Catalogue d'analyses** : port du format et du script de construction, avec le test d'intégrité des références. Les 44 fichiers d'analyses de l'aéronautique et de la défense ne sont pas copiés dans Repreneuria ; le catalogue se construit à partir d'un dossier donné en paramètre.
- Porter `proposal.test.ts`, `ingest.test.ts`, `catalog.test.ts`.
- Choisir le LLM open source de départ et vérifier que la licence de ses poids autorise l'usage commercial. L'inscrire dans `docs/references/outils-et-licences.md`.

## Critères d'acceptation

- [x] Les 47 tests d'origine ont leur équivalent `pytest` et passent tous.
- [x] Les cas de bout en bout d'origine (SaaS, aéronautique) donnent le même MOIC qu'en TypeScript, à 1e-9 près.
- [x] Un scénario qui référence un levier `hypothese` lève une erreur explicite.
- [x] Une proposition du copilote contenant un terme hors vocabulaire actif ou un champ de résultat chiffré est rejetée (comme dans l'original, les sections `resultats_scenario` et `hypotheses` sont retirées ; tout autre champ inconnu fait rejeter la proposition).
- [x] L'évaluateur de formules refuse tout appel de fonction, tout attribut et tout nom inconnu ; un test le prouve.
- [x] Un jeu de test écrit à la main (une entreprise de 12 rôles, 40 tâches, comptes 641 et 645) se charge en base.
- [x] `repreneuria valeur calculer <entreprise_id>` affiche la valeur nette par tâche en 3 scénarios, puis les leviers produits.
- [x] `repreneuria scenario simuler <entreprise_id>` calcule le MOIC à partir des leviers validés, par le moteur.
- [x] Une tâche sans voie de capture confirmée ne produit aucun levier `valide`.
- [x] Un test prouve qu'une requête sur l'entreprise A ne renvoie aucune ligne de l'entreprise B.
- [x] Le moteur n'importe ni le vocabulaire, ni le copilote, ni la base ; `coeur/` n'importe ni LangGraph ni un SDK Microsoft.
- [x] Ajouter l'extension `distribution` n'a modifié aucun fichier de `coeur/moteur/`.
- [x] `mypy` strict passe sur `coeur/`.

## Hors périmètre

- Interface du cockpit (graphe, vue entreprise) : phase 2 de `Valuecreation`, non reprise ici.
- Remplissage automatique de l'ontologie (E4).
- Notation de l'automatisabilité par un modèle (E5.5) : en E1, les critères sont saisis à la main.

## Git

Branche :

```bash
git checkout -b etape/e1-coeur-commun
```

Commits :

```bash
git commit -m "feat(coeur): porter le vocabulaire en couches et le registre par secteur" -m "Étape: E1.1"
```

```bash
git commit -m "feat(coeur): porter le moteur déterministe et les gabarits de secteur" -m "Étape: E1.2"
```

```bash
git commit -m "feat(coeur): créer l'ontologie de l'organisation avec provenance et cloisonnement" -m "Étape: E1.3"
```

```bash
git commit -m "feat(coeur): chiffrer la valeur des tâches et la convertir en leviers" -m "Étape: E1.4"
```

```bash
git commit -m "feat(coeur): ajouter la couche modèles et porter le contrat du copilote" -m "Étape: E1.5"
```

Pousser :

```bash
git push -u origin etape/e1-coeur-commun
```

Pull request : `E1 — Cœur commun`. Étiquette après fusion : `e1-termine`.
