# E2 — Données réelles et PME de test

## Objectif

Alimenter le système : des connecteurs vers les données publiques, et un générateur qui fabrique les données internes des trois PME de test. À la fin, une commande charge les trois PME en base.

## Contexte à lire

- `CLAUDE.md`, section « Les trois PME de test »
- `docs/references/outils-et-licences.md`, section « Sources de données »
- `docs/references/intelligence-externe.md` en entier (registre des sources, contrôle d'admission)
- `docs/references/design-organisationnel.md`, section 5 (attributs d'une tâche)
- `docs/references/modele-de-valeur.md`, section 1 (contrôle de cohérence)

## Prérequis

E1 terminée.

## Sous-étapes

### E2.1 — Connecteurs de données publiques

Dans `donnees/reel/`. Un module par source, une interface commune.

| Module | Source | Ce qu'il renvoie |
|---|---|---|
| `entreprises.py` | API Recherche d'entreprises, SIRENE | Fiche : nom, SIREN, code d'activité, tranche d'effectif, dirigeants |
| `comptes.py` | INPI | Comptes annuels sur 3 exercices, convertis en lignes `compte` |
| `cessions.py` | BODACC | Annonces de cession d'un secteur ou d'une entreprise |
| `metiers.py` | ROME 4.0, O\*NET | Tâches de référence par métier |
| `processus.py` | APQC PCF | Arbre des processus |

Règles :

- **Commencer par vérifier chaque source** : format réel, conditions d'accès et de réutilisation. Mettre à jour `docs/references/outils-et-licences.md` avec ce qui est constaté. Si une source n'est pas utilisable comme prévu, le dire et proposer un repli avant d'écrire le connecteur.
- Toute réponse brute est mise en cache dans `cache/` (ignoré par git). Un second appel identique ne touche pas le réseau.
- Respecter les limites de débit ; attente progressive en cas de refus.
- Les tests rejouent des réponses enregistrées, réduites et placées dans `tests/donnees/enregistrements/`. Aucun test n'appelle le réseau.
- Les référentiels (ROME, O\*NET, APQC) sont chargés une fois dans des tables de référence sans `entreprise_id` : ils sont communs à toutes les entreprises.
- Table de correspondance entre postes des comptes déposés et numéros du plan comptable général.

Commande : `repreneuria donnees entreprise <siren>` charge la fiche et les comptes d'une entreprise.

### E2.2 — Registre d'intelligence externe

Dans `donnees/externe/`. Méthode : `docs/references/intelligence-externe.md`.

- **Registre** `registre.yaml` au format de la référence, section 4. Y inscrire toutes les sources de E2.1 et les sources candidates de la section 5.
- **Parcourir l'annuaire `public-apis/public-apis`** dans les dix catégories utiles (section 3 de la référence). Pour chaque besoin, retenir la source officielle quand elle existe ; un service tiers n'entre qu'en repli.
- **Contrôle d'admission** en six points pour chaque source retenue : lire les conditions réelles, faire un essai, dater la vérification, passer le statut à `admise` ou `refusee` avec le motif.
- **Client HTTP unique** (`donnees/externe/client.py`) : refuse tout appel vers un hôte absent du registre ou non `admise` ; applique la limite de débit de la source ; met en cache ; journalise chaque appel (source, date, objet de la requête).
- **Connecteurs** par besoin, derrière une interface commune : `geocodage`, `tiers` (existence, TVA), `marches_publics`, `offres_emploi`, `conjoncture` (indices, taux), `calendrier`, `actualite`.
- **Pairs** (`donnees/externe/pairs.py`) : pour un code d'activité, une tranche d'effectif et une zone, lister les entreprises comparables et charger leurs comptes publics. Calculer médiane et quartiles des ratios ; renvoyer la taille de l'échantillon.
- **Mode confidentiel** : pour une cible marquée « en négociation », seules les sources officielles et les jeux téléchargés en entier sont interrogés.
- Aucune donnée personnelle de salarié ne transite par ces connecteurs : un test le vérifie sur les appels enregistrés.

Commande : `repreneuria externe sources` liste le registre et le statut de chaque source.

### E2.3 — Choix des trois entreprises réelles

- Pour chaque profil (`negoce`, `maintenance`, `courtage`), déterminer les codes d'activité pertinents. Point de départ : 46.69B pour le négoce de fournitures industrielles et 66.22Z pour le courtage en assurances ; le code de la maintenance réglementaire est à déterminer. Vérifier les trois dans la nomenclature.
- Sélectionner par profil une entreprise réelle de 10 à 30 salariés dont les comptes complets sont publics sur 3 exercices (sans option de confidentialité).
- Documenter le choix dans `donnees_test/<profil>/SOURCE.md` : SIREN, exercices, date de téléchargement.
- Dans les jeux de test, **remplacer le nom et le SIREN par des valeurs fictives**. Les comptes servent de base réaliste ; l'entreprise réelle ne doit pas être présentée comme l'objet des données internes inventées.

### E2.4 — Générateur de données internes

Dans `donnees/synthetique/`. Un générateur unique, paramétré par un profil de secteur.

**Profil de secteur** (`donnees_test/<profil>/profil.yaml`) :

- les rôles types et leur effectif, avec leur code ROME et O\*NET ;
- les processus types (codes APQC) ;
- les outils types (logiciel comptable, gestion commerciale, tableur, messagerie) ;
- des paramètres de dépendance au dirigeant (part des clients qu'il suit, concentration clients) ;
- la part de revenu récurrent.

**Ce que le générateur produit**, dans cet ordre :

1. **L'organisation** : personnes pseudonymisées, rôles, rattachements. La masse salariale totale est égale aux comptes 641 et 645 réels.
2. **Les tâches et affectations** : tirées des tâches de référence du métier, avec fréquence et durée. La répartition du temps de chaque personne fait 100 %. Le contrôle de cohérence du moteur de valeur doit passer.
3. **La vérité terrain** (`verite.json`) : l'ontologie complète telle qu'elle devrait être reconstruite. Elle sert à noter la qualité de l'extraction en E4. Elle n'est jamais donnée aux modules testés.
4. **Les documents** : 15 à 30 par PME. Procédures incomplètes, organigramme daté, extraits de contrats, export du grand livre, export clients et commandes, quelques courriels. Rédigés par le LLM à partir de la vérité terrain, avec des trous et des contradictions volontaires.
5. **Les transcriptions d'entretiens** : une par personne. Chaque personne décrit ses tâches avec ses mots, oublie des choses et répartit son temps de façon approximative.
6. **Une base de gestion** : une base SQLite d'exemple (clients, articles, commandes, factures) qui simule le logiciel de gestion. Elle sert à tester Auto-Ontology en E4.

Règles :

- Génération reproductible : une graine fixe donne les mêmes données structurées. Les textes rédigés par le LLM sont générés une fois puis commités ; on ne les régénère pas à chaque test.
- Les défauts volontaires sont listés dans `donnees_test/<profil>/defauts.md` : ils servent à vérifier que le diagnostic (E5.1) les retrouve.
- Aucune donnée personnelle réelle.

Commande : `repreneuria donnees generer <profil>` puis `repreneuria donnees charger <profil>`.

## Critères d'acceptation

- [ ] `repreneuria donnees entreprise <siren>` renvoie la fiche et 3 exercices de comptes pour une entreprise réelle.
- [ ] Les tests des connecteurs passent sans réseau.
- [ ] `repreneuria externe sources` affiche le registre ; chaque source `admise` a une date de vérification et ses six points renseignés.
- [ ] Un appel vers un hôte absent du registre est refusé par le client HTTP.
- [ ] `pairs` renvoie médiane, quartiles et taille d'échantillon pour le code d'activité de `negoce`.
- [ ] `repreneuria donnees charger negoce` crée l'entreprise, ses comptes et ses documents en base.
- [ ] Pour les 3 profils, le contrôle de cohérence entre coûts des tâches de la vérité terrain et comptes passe à 2 % près.
- [ ] Chaque dossier `donnees_test/<profil>/` contient `SOURCE.md`, `profil.yaml`, `verite.json`, `defauts.md`, les documents, les entretiens et la base de gestion.
- [ ] Aucun nom d'entreprise réelle ni SIREN réel dans `donnees_test/`.
- [ ] `docs/references/outils-et-licences.md` reflète ce qui a été constaté sur chaque source.

## Hors périmètre

- Extraction d'informations depuis les documents (E4).
- Analyse des comptes (E3).

## Git

Branche :

```bash
git checkout -b etape/e2-donnees
```

Commits :

```bash
git commit -m "feat(donnees): ajouter les connecteurs INPI, SIRENE, BODACC, ROME, O*NET et APQC" -m "Étape: E2.1"
```

```bash
git commit -m "feat(donnees): ajouter le registre d'intelligence externe et ses connecteurs" -m "Étape: E2.2"
```

```bash
git commit -m "data(donnees): sélectionner et anonymiser les comptes réels des trois PME de test" -m "Étape: E2.3"
```

```bash
git commit -m "feat(donnees): ajouter le générateur de données internes paramétré par secteur" -m "Étape: E2.4"
```

```bash
git commit -m "data(donnees): générer les jeux de test negoce, maintenance et courtage" -m "Étape: E2.4"
```

Pousser :

```bash
git push -u origin etape/e2-donnees
```

Pull request : `E2 — Données réelles et PME de test`. Étiquette après fusion : `e2-termine`.
