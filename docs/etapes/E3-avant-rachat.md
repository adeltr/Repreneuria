# E3 — Module avant rachat

## Objectif

Évaluer une cible à partir de ses comptes publics et, si elle existe, de sa data room. Produire un rapport de screening : santé financière, MOATs, dépendance au dirigeant, potentiel IA approximatif, MOIC en trois scénarios.

C'est le premier livrable utile seul : il sert avant tout rachat, sur de vraies entreprises.

## Contexte à lire

- `CLAUDE.md`
- `docs/references/modele-de-valeur.md`, sections 4 à 7
- `docs/references/outils-et-licences.md` (TimesFM)

## Prérequis

E2 terminée.

## Sous-étapes

### E3.1 — Analyse financière

Dans `avant_rachat/finance.py`.

- Sur 3 exercices : chiffre d'affaires, marge brute, valeur ajoutée, EBITDA, résultat net, capitaux propres, dette nette, besoin en fonds de roulement.
- Ratios : marge d'EBITDA, charges de personnel sur valeur ajoutée, délais clients et fournisseurs, dette nette sur EBITDA, productivité par salarié.
- **EBITDA retraité** selon la liste du modèle de valeur. Chaque retraitement est une ligne avec son montant, sa justification et son état : `calcule`, `estime` ou `a_confirmer`.
- Tendances : variation annuelle de chaque poste. Prévision à 3 ans par TimesFM si l'essai est concluant ; sinon tendance linéaire. Avec 3 points annuels, afficher la prévision comme indicative.
- Signaux d'alerte : capitaux propres négatifs, chute de marge, hausse des délais clients, trésorerie tendue.
- Structure des charges par nature : c'est l'entrée de l'estimation du potentiel IA.

**Essai TimesFM** : installer, vérifier la licence des poids, prévoir une série courte. Si l'essai échoue ou n'apporte rien sur 3 points, garder la tendance linéaire et le noter dans le fichier des outils.

### E3.2 — MOATs

Dans `avant_rachat/moats.py`.

- Noter les 7 MOATs du modèle de valeur de 0 à 3.
- Les indices tirés des comptes sont calculés. Les indices de data room sont extraits par le LLM (sortie typée) quand des documents existent ; sinon le MOAT est marqué `a_confirmer`.
- **MOAT de données** : grille à 6 critères. Sans data room, produire la liste des questions à poser au cédant plutôt qu'une note.
- Chaque note cite les faits qui la fondent. Une note sans fait est interdite.
- Écrire les lignes `moat` en base, au statut `propose`.

### E3.3 — Score de dépendance au dirigeant

Dans `avant_rachat/dependance.py`.

- Calculer le score de 0 à 100 selon la grille à 6 critères.
- Un critère sans donnée prend la valeur prudente et est marqué `a_confirmer`.
- Sortir le score, le détail par critère, la part du score qui repose sur des valeurs par défaut, et la liste des questions à poser pour la réduire.
- Calculer `perte_dependance` pour le MOIC.

### E3.4 — Potentiel IA approximatif et MOIC

Dans `avant_rachat/potentiel.py` et en appelant `coeur/valeur/moic.py`.

- **Profil de secteur** : répartition de la masse salariale par métier, à partir du code d'activité et des référentiels. Les 3 profils de test existent déjà (E2) ; prévoir un profil générique pour tout autre secteur.
- `a_moyen` par métier : moyenne des notes d'automatisabilité des tâches de référence. Les notes des tâches de référence sont proposées une fois par le LLM, relues, puis stockées dans les tables de référence.
- Potentiel IA en euros par an, en 3 scénarios, avec le taux de capture prudent.
- MOIC en 3 scénarios. Hypothèses saisissables : multiple d'entrée, part de dette, horizon, croissance.
- Décomposition du MOIC : désendettement, croissance, gain IA, perte liée à la dépendance.
- Analyse de sensibilité : MOIC selon le multiple d'entrée et selon la part du potentiel IA réellement captée.

### E3.5 — Rapport de screening

Dans `avant_rachat/rapport.py`.

- Sortie en Markdown et en JSON. Une page de synthèse, puis le détail.
- Plan du rapport :
  1. Synthèse : verdict en 3 lignes, MOIC central, 3 forces, 3 risques
  2. Chiffres clés sur 3 ans
  3. EBITDA retraité
  4. MOATs
  5. Dépendance au dirigeant
  6. Potentiel IA
  7. MOIC, décomposition et sensibilité
  8. Ce qui reste à confirmer en data room
- Chaque chiffre porte son état : `calcule`, `estime` ou `a_confirmer`.
- Le rapport dit explicitement que le potentiel IA est une hypothèse non validée sur un cas réel.
- La rédaction de la synthèse est faite par le LLM à partir des chiffres calculés. Le LLM ne calcule rien et ne peut pas modifier un chiffre : un test vérifie que tous les montants du texte existent dans le JSON.

Commande : `repreneuria screening <siren>` et `repreneuria screening --profil negoce`.

## Critères d'acceptation

- [ ] `repreneuria screening <siren>` produit un rapport complet pour une entreprise réelle, à partir des seules données publiques.
- [ ] Les 3 PME de test ont leur rapport, commité dans `donnees_test/<profil>/rapports/screening.md`.
- [ ] Le potentiel IA en part de la masse salariale respecte l'ordre : `courtage` > `negoce` > `maintenance`.
- [ ] Les ratios financiers sont testés contre des valeurs calculées à la main sur un jeu de comptes de test.
- [ ] Sans data room, le rapport ne contient aucune note de MOAT de données ; il contient la liste des questions.
- [ ] Tout montant cité dans le texte du rapport existe dans le JSON.
- [ ] Le rapport sépare la part du MOIC due à l'IA.

## Hors périmètre

- Scoring tâche par tâche (E5.5).
- Recherche automatique de cibles sur tout un secteur.
- Valorisation juridique ou fiscale du montage.

## Git

Branche :

```bash
git checkout -b etape/e3-avant-rachat
```

Commits :

```bash
git commit -m "feat(avant-rachat): calculer les ratios, l'EBITDA retraité et les tendances" -m "Étape: E3.1"
```

```bash
git commit -m "feat(avant-rachat): noter les MOATs, dont le MOAT de données" -m "Étape: E3.2"
```

```bash
git commit -m "feat(avant-rachat): calculer le score de dépendance au dirigeant" -m "Étape: E3.3"
```

```bash
git commit -m "feat(avant-rachat): estimer le potentiel IA par secteur et le MOIC en trois scénarios" -m "Étape: E3.4"
```

```bash
git commit -m "feat(avant-rachat): produire le rapport de screening" -m "Étape: E3.5"
```

```bash
git commit -m "data(avant-rachat): ajouter les rapports de screening des trois PME de test" -m "Étape: E3.5"
```

Pousser :

```bash
git push -u origin etape/e3-avant-rachat
```

Pull request : `E3 — Module avant rachat`. Étiquette après fusion : `e3-termine`.
