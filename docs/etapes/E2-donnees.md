# E2 — Données réelles, entreprise de test et pilote

## Objectif

Alimenter le système : des connecteurs vers les données publiques, un registre d'API externes, une entreprise de test synthétique pour les tests automatisés, et l'import des données d'une PME pilote réelle.

## Contexte à lire

- `CLAUDE.md`, section « Entreprises de travail » et règle 13
- `PLAN.md`, section 6 (conditions d'un pilote)
- `docs/references/reprise-valuecreation.md`, section 6 (ce que fournit une extension de secteur)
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

### E2.3 — Entreprise de test synthétique

Dans `donnees/synthetique/`. Une seule entreprise, `negoce` : distribution entre professionnels, environ 120 salariés. Elle sert aux tests automatisés et à la mise au point de chaque étape. Elle ne prouve pas l'utilité du système.

**Comptes** : partir des comptes publics d'une vraie entreprise du secteur (code d'activité à confirmer, point de départ 46.69B), de 100 à 250 salariés, sur 3 exercices. Documenter la source dans `donnees_test/negoce/SOURCE.md`. Remplacer le nom et le SIREN par des valeurs fictives.

**Profil** (`donnees_test/negoce/profil.yaml`), cohérent avec l'extension de secteur `distribution` :

- les unités (direction, commerce, administration des ventes, achats, logistique, finance, ressources humaines, informatique) et 3 niveaux hiérarchiques ;
- 25 à 35 rôles avec leur effectif, leur code ROME et O\*NET ;
- les processus types (codes APQC) ;
- les systèmes : un ERP, un CRM, un logiciel de paie, la messagerie, des tableurs ;
- les paramètres de dépendance aux personnes clés et la part de revenu répété.

**Ce que le générateur produit**, dans cet ordre :

1. **L'organisation** : unités, rôles, effectifs, personnes pseudonymisées pour la direction et les personnes clés. La masse salariale totale égale les comptes 641 et 645.
2. **Les tâches et affectations par rôle** : tirées des tâches de référence du métier, avec fréquence et durée. La répartition du temps de chaque rôle fait 100 %. Le contrôle de cohérence du modèle de valeur passe.
3. **La vérité terrain** (`verite.json`) : l'ontologie complète telle qu'elle devrait être reconstruite. Elle note la qualité de l'extraction en E4 et n'est jamais donnée aux modules testés.
4. **Les exports de systèmes** : fichiers CSV simulant l'ERP (clients, articles, commandes, factures, stocks, fournisseurs), le CRM (comptes, opportunités, devis) et la paie (effectifs et coûts par rôle, sans nom).
5. **Les documents** : 40 à 60. Procédures incomplètes, organigramme daté, fiches de poste, extraits de contrats, comptes rendus de comité de direction, quelques courriels. Rédigés par le LLM à partir de la vérité terrain, avec des trous et des contradictions volontaires.
6. **Les entretiens** : une transcription par rôle pour un échantillon de 20 à 30 personnes, dont toute la direction.
7. **Les réponses au questionnaire de répartition du temps** : une réponse par rôle, avec des écarts volontaires entre personnes d'un même rôle.

Règles :

- Génération reproductible : une graine fixe donne les mêmes fichiers, et un test compare le dépôt à une régénération. Réalisé avec 20 documents écrits à la main et le reste produit par gabarits, sans modèle de langage : les textes générés sont plus réguliers que de vrais documents, à garder en tête en lisant les scores d'E4.
- Les défauts volontaires sont listés dans `donnees_test/negoce/defauts.md` : le diagnostic (E5.1) doit les retrouver.
- Aucune donnée personnelle réelle.

Commandes : `repreneuria donnees generer negoce` puis `repreneuria donnees charger negoce`.

### E2.4 — Import d'une PME pilote

Dans `donnees/pilote/`. Conditions préalables : `PLAN.md`, section 6. **Ne rien importer sans l'accord écrit de l'entreprise.**

- **Dossier d'un pilote** : `pilotes/<code>/`, ignoré par git. Un test vérifie que ce chemin ne peut pas être ajouté à un commit.
- **Formats acceptés** : exports CSV et Excel d'ERP, de CRM et de paie ; balance et grand livre ; organigramme ; documents bureautiques et PDF. Pas de connexion directe à un système à ce stade.
- **Fichier de correspondance** `pilotes/<code>/correspondance.yaml` : pour chaque export, quelle colonne correspond à quel champ de l'ontologie. Le LLM en propose une première version à partir des en-têtes ; un humain la valide.
- **Pseudonymisation à l'import** : toute colonne désignant une personne est remplacée par un pseudonyme stable avant écriture en base. La table de correspondance des noms reste dans `pilotes/<code>/`, chiffrée.
- **Paie** : importée agrégée par rôle (effectif, coût chargé), jamais par personne, sauf accord explicite.
- **Contrôles à l'import** : totaux des exports rapprochés des comptes ; lignes rejetées listées avec le motif.
- **Extension de secteur** : si le secteur du pilote n'existe pas, l'écrire selon `docs/references/reprise-valuecreation.md`, section 6, avant l'import.
- **Journal d'import** : quoi, quand, par qui, depuis quel fichier.
- **Suppression** : `repreneuria pilote supprimer <code>` efface toutes les données du pilote en base et sur disque. La commande demande de retaper le code du pilote. Elle ne touche pas aux sauvegardes de la base.
- **Documents en texte libre** : ils ne sont pas importés à cette étape. Leurs noms doivent d'abord être pseudonymisés, ce que fait E4.1.

Commande : `repreneuria pilote importer <code>`.

## Critères d'acceptation

- [ ] `repreneuria donnees entreprise <siren>` renvoie la fiche et 3 exercices de comptes pour une entreprise réelle.
- [ ] Les tests des connecteurs passent sans réseau.
- [ ] `repreneuria externe sources` affiche le registre ; chaque source `admise` a une date de vérification et ses six points renseignés.
- [ ] Un appel vers un hôte absent du registre est refusé par le client HTTP.
- [ ] `pairs` renvoie médiane, quartiles et taille d'échantillon pour le code d'activité de `negoce`.
- [ ] `repreneuria donnees charger negoce` crée l'entreprise, ses comptes, ses exports de systèmes et ses documents en base.
- [ ] Le contrôle de cohérence entre coûts des tâches de la vérité terrain et comptes passe à 2 % près.
- [ ] `donnees_test/negoce/` contient `SOURCE.md`, `profil.yaml`, `verite.json`, `defauts.md`, les exports, les documents, les entretiens et les réponses au questionnaire.
- [ ] `repreneuria pilote importer` charge un jeu d'exports d'exemple avec son fichier de correspondance, pseudonymise les personnes et liste les lignes rejetées.
- [ ] Un test prouve qu'un fichier sous `pilotes/` ne peut pas être commité.
- [ ] `repreneuria pilote supprimer` ne laisse aucune ligne ni aucun fichier.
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
git commit -m "feat(donnees): ajouter le générateur de l'entreprise de test" -m "Étape: E2.3"
```

```bash
git commit -m "data(donnees): générer le jeu de test negoce" -m "Étape: E2.3"
```

```bash
git commit -m "feat(donnees): importer les exports d'une PME pilote avec pseudonymisation" -m "Étape: E2.4"
```

Pousser :

```bash
git push -u origin etape/e2-donnees
```

Pull request : `E2 — Données réelles, entreprise de test et pilote`. Étiquette après fusion : `e2-termine`.
