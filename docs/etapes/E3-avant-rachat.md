# E3 — Module avant rachat

## Objectif

Évaluer une cible à partir de ses comptes publics, de l'intelligence externe et, si elle existe, de sa data room. Produire un rapport de screening : santé financière, position face aux pairs, MOATs, dépendance aux personnes clés, potentiel IA approximatif, MOIC en trois scénarios.

C'est le premier livrable utile seul : il sert avant tout rachat, sur de vraies entreprises.

## Contexte à lire

- `CLAUDE.md`
- `docs/references/modele-de-valeur.md`, sections 4 à 7
- `docs/references/reprise-valuecreation.md`, sections 4 et 5 (pont de valeur, leviers)
- `docs/references/intelligence-externe.md`, section 6 (les cinq analyses avant rachat)
- `docs/references/outils-et-licences.md` (TimesFM)

## Prérequis

E2 terminée.

## Sous-étapes

### E3.1 — Analyse financière

Dans `avant_rachat/finance.py`.

- Sur 3 exercices : chiffre d'affaires, marge brute, valeur ajoutée, EBITDA, résultat net, capitaux propres, dette nette, besoin en fonds de roulement.
- Ratios : marge d'EBITDA, charges de personnel sur valeur ajoutée, délais clients et fournisseurs, dette nette sur EBITDA, productivité par salarié.
- **EBITDA retraité** selon la liste du modèle de valeur. Chaque retraitement est une ligne avec son montant, sa justification et son état : `calcule`, `estime` ou `a_confirmer`.
- Tendances : variation annuelle de chaque poste et tendance linéaire. Avec 3 points annuels, la projection est affichée comme indicative. TimesFM est évalué plus tard, en E8.
- **Alimenter le gabarit du secteur** : les chiffres retraités deviennent les métriques d'entrée du gabarit (`REVENUE`, `EBITDA_MARGIN`, `DSO`, `NET_DEBT_ENTRY`…). Les métriques opérationnelles du secteur absentes des comptes sont marquées `a_confirmer`.
- Signaux d'alerte : capitaux propres négatifs, chute de marge, hausse des délais clients, trésorerie tendue.
- Structure des charges par nature : c'est l'entrée de l'estimation du potentiel IA.

### E3.2 — Intelligence externe

Dans `avant_rachat/intelligence.py`. Méthode : `docs/references/intelligence-externe.md`, section 6. S'appuie sur les connecteurs de E2.2.

Cette sous-étape tourne **avant** les MOATs et la dépendance : elle leur fournit des faits.

- **Situation légale** : statut, établissements, dirigeants et leurs autres mandats, procédures collectives sur la cible et sur les autres sociétés du dirigeant.
- **Comparaison aux pairs** : situer chaque ratio de E3.1 dans la distribution des entreprises comparables (médiane, quartiles). Donner la taille de l'échantillon ; en dessous de 15 pairs, élargir la zone et le dire.
- **Marché local** : nombre de concurrents dans la zone, créations et fermetures sur 5 ans, densité.
- **Signaux d'activité** : offres d'emploi de la cible et des concurrents, marchés publics gagnés, actualité.
- **Conjoncture** : évolution du chiffre d'affaires du secteur face à celle de la cible ; niveau des taux pour le modèle de MOIC.
- Chaque résultat est un fait daté avec sa source. Une analyse sans donnée dit « aucune trace publique » ; elle ne conclut rien.
- Respecter le mode confidentiel pour une cible en négociation.
- Le LLM n'intervient que pour résumer l'actualité. Tout le reste est calculé.

### E3.3 — MOATs

Dans `avant_rachat/moats.py`.

- Noter les 7 MOATs du modèle de valeur de 0 à 3.
- Les indices tirés des comptes et de l'intelligence externe (écart aux pairs, densité concurrentielle) sont calculés. Les indices de data room sont extraits par le LLM (sortie typée) quand des documents existent ; sinon le MOAT est marqué `a_confirmer`.
- **MOAT de données** : grille à 6 critères. Sans data room, produire la liste des questions à poser au cédant plutôt qu'une note.
- Chaque note cite les faits qui la fondent. Une note sans fait est interdite.
- Écrire les lignes `moat` en base, au statut `propose`.

### E3.4 — Score de dépendance aux personnes clés

Dans `avant_rachat/dependance.py`.

- Calculer le score de 0 à 100 selon la grille à 6 critères. À cette taille, la dépendance porte sur le dirigeant et sur l'équipe de direction : commercial, technique, finance.
- Un critère sans donnée prend la valeur prudente et est marqué `a_confirmer`.
- Sortir le score, le détail par critère, la part du score qui repose sur des valeurs par défaut, et la liste des questions à poser pour la réduire.
- Calculer `perte_dependance` pour le MOIC.

### E3.5 — Potentiel IA approximatif et MOIC

Dans `avant_rachat/potentiel.py`, avec le moteur de scénarios de `coeur/moteur/`.

- **Profil de secteur** : répartition de la masse salariale par métier, à partir des rôles types de l'extension de secteur et des référentiels. Prévoir un profil générique quand le secteur n'a pas d'extension.
- `a_moyen` par métier : moyenne des notes d'automatisabilité des tâches de référence. Les notes des tâches de référence sont proposées une fois par le LLM, relues, puis stockées dans les tables de référence.
- Potentiel IA en euros par an, en 3 scénarios, avec le taux de capture prudent.
- **Leviers** : le potentiel IA et la perte liée à la dépendance deviennent des leviers au statut `hypothese`. Pour le screening, l'analyste les valide explicitement, en bloc ou un par un, avant simulation.
- MOIC en 3 scénarios, **calculé par le moteur de scénarios** avec le gabarit du secteur. Hypothèses posées par l'analyste : multiple d'entrée, multiple de sortie, dette, durée.
- Décomposition du MOIC : désendettement, croissance, gain IA, perte liée à la dépendance.
- Analyse de sensibilité : MOIC selon le multiple d'entrée et selon la part du potentiel IA réellement captée.

### E3.6 — Rapport de screening

Dans `avant_rachat/rapport.py`.

- Sortie en Markdown et en JSON. Une page de synthèse, puis le détail.
- Plan du rapport :
  1. Synthèse : verdict en 3 lignes, MOIC central, 3 forces, 3 risques
  2. Chiffres clés sur 3 ans
  3. EBITDA retraité
  4. Marché, pairs et signaux externes
  5. MOATs
  6. Dépendance aux personnes clés
  7. Potentiel IA
  8. MOIC, décomposition et sensibilité
  9. Ce qui reste à confirmer en data room
- Chaque chiffre porte son état : `calcule`, `estime` ou `a_confirmer`.
- Le rapport dit explicitement que le potentiel IA est une hypothèse non validée sur un cas réel.
- La rédaction de la synthèse est faite par le LLM à partir des chiffres calculés. Le LLM ne calcule rien et ne peut pas modifier un chiffre : un test vérifie que tous les montants du texte existent dans le JSON.

Commande : `repreneuria screening <siren>`.

## Critères d'acceptation

- [x] `repreneuria screening <siren>` produit un rapport complet pour une entreprise réelle, à partir des seules données publiques.
- [x] Le screening tourne sur au moins 10 entreprises réelles de 100 à 250 salariés, dans au moins 2 secteurs. Les rapports restent hors du dépôt.
- [x] Le rapport de `negoce` est commité dans `donnees_test/negoce/rapports/screening.md`.
- [x] Le MOIC du rapport est produit par le moteur de scénarios ; aucun autre calcul de MOIC n'existe dans le code.
- [x] Sans validation des leviers par l'analyste, la simulation est refusée.
- [x] Le rapport situe la cible face à ses pairs, avec la taille de l'échantillon et la source de chaque fait externe.
- [x] Les ratios financiers sont testés contre des valeurs calculées à la main sur un jeu de comptes de test.
- [x] Sans data room, le rapport ne contient aucune note de MOAT de données ; il contient la liste des questions.
- [x] Tout montant cité dans le texte du rapport existe dans le JSON.
- [x] Le rapport sépare la part du MOIC due à l'IA.

## Écarts assumés

- **Non couvert, faute de source admise** : offres d'emploi, marchés publics, actualité, niveau des taux. Le rapport le dit. Le résumé de l'actualité par le modèle n'existe donc pas.
- **Mandats des dirigeants** : seules les sociétés mandataires sont suivies. Les personnes physiques ne sont pas recherchées par leur nom.
- **Comparaison aux pairs** : marge brute, EBITDA et délai clients. La productivité et le poids du personnel demanderaient les comptes détaillés de chaque pair.
- **Notes d'automatisabilité** : proposées tâche par tâche, gardées dans `avant_rachat/metiers.yaml` plutôt qu'en base, à relire par le porteur du projet.
- **Synthèse** : écrite par des règles par défaut. `--redaction-modele` la confie au modèle, sous contrôle des nombres ; essayé avec un modèle factice seulement.
- **Indices de data room** : `moats.relever_indices` existe et est testé, mais la commande ne l'appelle pas encore : il faut d'abord pseudonymiser les documents (E4.1).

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
git commit -m "feat(avant-rachat): ajouter l'intelligence externe : pairs, marché local, signaux" -m "Étape: E3.2"
```

```bash
git commit -m "feat(avant-rachat): noter les MOATs, dont le MOAT de données" -m "Étape: E3.3"
```

```bash
git commit -m "feat(avant-rachat): calculer le score de dépendance aux personnes clés" -m "Étape: E3.4"
```

```bash
git commit -m "feat(avant-rachat): estimer le potentiel IA par secteur et le MOIC en trois scénarios" -m "Étape: E3.5"
```

```bash
git commit -m "feat(avant-rachat): produire le rapport de screening" -m "Étape: E3.6"
```

```bash
git commit -m "data(avant-rachat): ajouter le rapport de screening de l'entreprise de test" -m "Étape: E3.6"
```

Pousser :

```bash
git push -u origin etape/e3-avant-rachat
```

Pull request : `E3 — Module avant rachat`. Étiquette après fusion : `e3-termine`.
