# Sources publiques canadiennes

Ajoutées le 30 décembre 2026. Elles se lisent avec `repreneuria canada …`.

## Ce qui change par rapport à la France

**Les comptes des sociétés non cotées ne sont pas publiés.** L'évaluation par numéro d'entreprise, qui marche en France avec le SIREN, n'y est donc pas possible. Elle part des comptes fournis par le cédant.

## Évaluer une cible canadienne

1. Écrire le tableau à faire remplir par le cédant :

```bash
uv run repreneuria canada modele-comptes comptes.csv
```

2. Lancer l'évaluation :

```bash
uv run repreneuria screening "<nom>" --marche canada --comptes comptes.csv --scian 418 --province QC --valide-par "<qui>"
```

La même option est dans l'application, page Entreprises. `donnees_test/canada/comptes-exemple.csv` est un exemple inventé.

| Ce qui change | Canada |
|---|---|
| Comptes | Tableau du cédant. Le bénéfice net déclaré vérifie le classement : une charge comptée deux fois est refusée |
| Montants | Dollars canadiens, jamais convertis |
| Impôt | Taux général 2026, fédéral et provincial : 26,5 % (Québec, Ontario), 23 % (Alberta), 27 % (Colombie-Britannique) ; sinon `--taux-impot`. Sources : [KPMG](https://assets.kpmg.com/content/dam/kpmgsites/ca/pdf/services/tax/corporate-tables/ca-substantively-enacted-income-tax-rates-for-general-corporation-for-2026-and-beyond-en.pdf.coredownload.inline.pdf), [RCGT](https://www.rcgt.com/contentassets/5142f7cf936d42d7aa7666314c21ccd1/corporate_tax_rates_2026.pdf) |
| Multiple d'entrée | 6x, repère nord-américain de seconde main ([GF Data cité par CapitalPad](https://capitalpad.com/canadian-lower-middle-market-private-equity/)). Aucune statistique propre au Canada trouvée |
| Pairs, situation légale | Aucun |
| Facture électronique | Règle française non appliquée |

Tout le reste (moteur, dépendance, potentiel IA, MOIC) est commun. Les profils de métiers et les notes de potentiel IA viennent de la France. **Après le rachat, les rapports de design et le tableau de bord écrivent encore « € »** : à adapter si une cible canadienne va jusque-là.

## Ce que donne chaque source

| Besoin | Source | Ce qu'on obtient | Limite |
|---|---|---|---|
| Trouver des cibles | Registre des entreprises du Québec | Entreprises par activité et par tranche d'effectif : 180 grossistes de 100 à 249 salariés | **Usage non commercial seulement**. Québec seulement. Effectif déclaré par l'entreprise |
| Vérifier une société | Corporations Canada | Nom, statut, loi, province, dernier rapport annuel | Régime fédéral seulement, et il faut le numéro |
| Marchés publics | Contrats fédéraux de plus de 10 000 $ | Nombre, montant, ministères | Recherche par nom : homonymes et graphies à vérifier. Ni provinces, ni villes |
| Offres d'emploi | Guichet-Emplois | Offres, postes et salaire médian par métier et province | L'employeur n'est pas nommé |
| Conjoncture | Statistique Canada, PIB mensuel par industrie | Évolution sur un an, par code SCIAN | — |
| Taux | Banque du Canada | Taux directeur | — |

Codes à connaître : SCIAN pour les industries, CNP 2021 pour les métiers. Le registre du Québec a sa propre nomenclature d'activités (« 5 » pour le commerce de gros).

## Exemples

```bash
PROJET_ACADEMIQUE=oui uv run repreneuria canada cibles-quebec --activite 5 --sortie rapports/cibles-quebec.csv
```

```bash
uv run repreneuria canada conjoncture 418
```

```bash
uv run repreneuria canada emplois 14200 --province Québec
```

## Non retenu pour l'instant

- **Marchés publics du Québec (SEAO)** : licence libre, mais un fichier par semaine à assembler. À faire si une cible québécoise en dépend.
- **Autres provinces** : chacune a son registre, souvent payant ou sans effectif.
- **Nombre d'entreprises par taille et par industrie (Statistique Canada)** : utile pour dimensionner un marché, pas pour trouver une cible.
