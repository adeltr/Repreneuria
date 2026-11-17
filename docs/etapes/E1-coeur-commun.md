# E1 — Cœur commun

## Objectif

Construire les trois briques dont tout le reste dépend : l'ontologie fixe, le moteur de valeur et la couche d'accès aux modèles. À la fin, une entreprise saisie à la main donne un gain en euros par tâche.

## Contexte à lire

- `CLAUDE.md`, en particulier les règles d'architecture 1 à 5
- `docs/references/modele-de-valeur.md` en entier
- `docs/references/design-organisationnel.md`, sections 4 et 5 (capacités, attributs d'une tâche)

## Prérequis

E0 terminée.

## Sous-étapes

### E1.1 — Ontologie fixe

Le modèle est le même pour toutes les entreprises. On le remplit ; on ne l'invente pas par entreprise.

**Colonnes communes à toutes les tables** (mixin SQLAlchemy) :

| Colonne | Type | Rôle |
|---|---|---|
| `id` | UUID | Clé |
| `entreprise_id` | UUID, indexé | Cloisonnement |
| `source` | texte | D'où vient le fait : `saisie`, `document:<id>`, `entretien:<id>`, `referentiel:<nom>`, `modele:<nom>` |
| `confiance` | réel 0 à 1 | 1 pour une saisie humaine |
| `statut` | `propose`, `valide`, `rejete` | Un fait issu d'un modèle naît `propose` |
| `cree_le`, `modifie_le` | horodatage | |

**Entités** :

| Entité | Champs propres | Liens |
|---|---|---|
| `entreprise` | nom, siren, code_naf, secteur_test | — |
| `unite` | nom | unité parente |
| `role` | intitule, mission, code_rome, code_onet | unité, rôle supérieur |
| `personne` | pseudonyme, cout_charge_an, heures_an, est_dirigeant | — |
| `capacite` | nom, niveau (1 à 3), classe, maturités actuelle et cible sur 5 dimensions | capacité parente, moat |
| `processus` | nom, code_apqc, est_ecrit | capacité |
| `tache` | libelle, frequence_an, duree_min, entrees, regles, nature, tolerance_erreur, donnees_disponibles | processus, rôle, compte |
| `affectation` | part_temps | personne, tâche |
| `outil` | nom, type, a_une_api | — |
| `jeu_de_donnees` | nom, profondeur_annees, structure, fraicheur, droits | outil |
| `indicateur` | nom, unite, valeur, periode | capacité ou processus |
| `compte` | numero_pcg, libelle, montant, exercice | — |
| `moat` | type, note (0 à 3), justification | — |
| `decision` | libelle | rôles R, A, P, I, D (RAPID) |

- `personne` ne stocke jamais de nom réel : un pseudonyme stable par entreprise. La table de correspondance vit hors de l'ontologie et n'est pas exposée aux modèles.
- Tables de liaison : `tache_outil`, `tache_jeu_de_donnees`.
- Schémas Pydantic de lecture et d'écriture pour chaque entité.
- Dépôt générique (`coeur/ontologie/depot.py`) : toute requête filtre par `entreprise_id`. Un test vérifie qu'on ne peut pas lire une autre entreprise.
- Fonctions `valider(fait)` et `rejeter(fait)` qui changent le statut et journalisent qui et quand dans une table `journal_validation`.
- Migration Alembic.

### E1.2 — Moteur de valeur

Implémenter `docs/references/modele-de-valeur.md`, sections 1, 2, 3, 5 et 9, dans `coeur/valeur/`.

- `parametres.yaml` : tous les poids, seuils et taux du document, avec bornes basse, centrale et haute. Aucun chiffre en dur dans le code.
- `cout.py` : coût annuel par tâche à partir des affectations.
- `controle.py` : rapprochement entre coûts des tâches et montant des comptes ; lève une erreur explicite au-delà de 2 % d'écart, en listant les comptes en défaut.
- `automatisabilite.py` : note `a(t)` à partir des 6 critères, plafonds (part physique, capacité différenciante), mode recommandé.
- `capture.py` : voie de capture par tâche, « confort » par défaut.
- `valeur.py` : gain brut, coût de fonctionnement, valeur nette, priorité, en 3 scénarios.
- `leviers.py` : leviers autres que le temps (section 9 du modèle de valeur) : autres coûts, trésorerie, chiffre d'affaires non compté, réduction du risque de dépendance. Refuse le double compte.
- `moic.py` : modèle de rachat simplifié, décomposition du MOIC en désendettement, croissance et gain IA.
- Les fonctions de calcul sont pures : elles prennent des objets Pydantic et ne touchent pas la base.
- Par défaut, seuls les faits au statut `valide` entrent dans un calcul. Une option explicite `inclure_proposes` existe pour les estimations ; le résultat porte alors la mention « contient des faits non validés ».

### E1.3 — Couche modèles

Dans `coeur/modeles/`.

- `client.py` : un client unique vers une API compatible OpenAI, configuré par `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`.
- `appel_type(schema, consigne, contenu)` : renvoie un objet Pydantic validé ; relance jusqu'à 2 fois si la sortie ne respecte pas le schéma, puis échoue clairement.
- Chaque appel enregistre dans une table `appel_modele` : modèle, durée, jetons d'entrée et de sortie, étape appelante. Cette table sert de trace de repli tant que LangWatch n'est pas branché (E7).
- Un modèle factice pour les tests (`LLM_BASE_URL=factice://`) qui renvoie des réponses enregistrées. Aucun test ne dépend d'un vrai modèle.
- Choisir le LLM open source de départ et vérifier que la licence de ses poids autorise l'usage commercial. L'inscrire dans `docs/references/outils-et-licences.md`.
- Documenter dans le `README.md` comment servir le modèle en local (Ollama ou vLLM).

## Critères d'acceptation

- [ ] Un jeu de test écrit à la main (une entreprise de 5 personnes, 20 tâches, comptes 641 et 645) se charge en base.
- [ ] `repreneuria valeur calculer <entreprise_id>` affiche la valeur nette par tâche en 3 scénarios et le total.
- [ ] Si les coûts des tâches s'écartent de plus de 2 % des comptes, la commande échoue et dit quels comptes sont en défaut.
- [ ] Une tâche sans voie de capture choisie a une valeur nulle.
- [ ] Une tâche rattachée à une capacité différenciante n'est jamais en mode automatisé.
- [ ] Un test prouve qu'une requête sur l'entreprise A ne renvoie aucune ligne de l'entreprise B.
- [ ] Les tests du moteur de valeur comparent les résultats à des valeurs calculées à la main, écrites dans le test.
- [ ] `mypy` strict passe sur `coeur/`.
- [ ] Aucun import de LangGraph ou d'un SDK Microsoft sous `coeur/`.

## Hors périmètre

- Remplissage automatique de l'ontologie (E4).
- Scoring par un modèle : en E1, les 6 critères d'une tâche sont saisis à la main (E5.5 les fera proposer par un modèle).
- Estimation avant rachat par profil de secteur (E3).

## Git

Branche :

```bash
git checkout -b etape/e1-coeur-commun
```

Commits :

```bash
git commit -m "feat(coeur): créer l'ontologie fixe avec provenance et cloisonnement par entreprise" -m "Étape: E1.1"
```

```bash
git commit -m "feat(coeur): ajouter le moteur de valeur, du temps de tâche au MOIC" -m "Étape: E1.2"
```

```bash
git commit -m "feat(coeur): ajouter la couche modèles compatible OpenAI avec sorties typées" -m "Étape: E1.3"
```

Pousser :

```bash
git push -u origin etape/e1-coeur-commun
```

Pull request : `E1 — Cœur commun`. Étiquette après fusion : `e1-termine`.
