# Référence — le screening face à des chiffres d'experts

Confrontation faite le 29 décembre 2026. Elle porte sur des documents publics lus à la source, sauf mention contraire. Elle ne remplace pas un pilote : trois rachats et un rapport d'expert ne font pas une statistique.

## 1. Ce qui a été confirmé

| Point | Expert | Outil | Écart |
|---|---|---|---|
| EBITDA de C2AI, 2024 | 1 423 k€, annoncés par l'acquéreur | 1 401 k€, lus dans les comptes publics | 1,5 % |
| Chiffre d'affaires de C2AI, 2024 | 11,3 M€ | 11 340 k€ | Aucun |
| Calcul du MOIC | 3,59x, cas moyen de 232 LBO (France Invest / EY) | 3,59x à 0,03 près, avec les mêmes hypothèses | Aucun |
| Ordre des métiers selon leur exposition à l'IA | Eloundou et al., notes du modèle | Corrélation de rang de 0,92 sur 14 métiers | Bon accord |
| Prix face à l'actif net | Le prix de l'offre sur Ober est fixé sur l'actif net consolidé | L'outil alerte quand le prix est loin des capitaux propres | Même réflexe |

Face aux annotateurs humains de la même étude, l'accord est plus faible : 0,57 sur les métiers et 0,36 sur les tâches. Les humains et le modèle de l'étude ne s'accordent eux-mêmes qu'à 0,46 sur ces tâches. Le plus gros désaccord porte sur la comptabilité : 0,79 pour l'outil, 0,31 pour les humains, 0,80 pour le modèle. L'étude mesure une exposition, pas un gain réalisé.

## 2. Ce qui était faux, et a été corrigé

| Défaut trouvé | Preuve | Correction |
|---|---|---|
| **MOIC de 3,34x sur Ober**, avec un EBITDA presque nul : un prix de 0,8 M€, porté par le seul gain IA | L'expert (Ledouble, 2023) situe l'action entre 8,9 et 11,0 €, soit environ 13 à 16 M€ de titres | Pas de MOIC sous 2 % de marge d'EBITDA, ni quand la dette dépasse le prix |
| Pas d'EBITDA normatif | L'expert raisonne sur une marge normative de 10 % | Option `--ebitda-normatif` |
| Filiales invisibles : les comptes publics sont ceux d'une seule société | Ober a des filiales, notamment en Tunisie ; l'expert travaille sur les comptes consolidés | Alerte quand les participations sont importantes |
| Multiple d'entrée de 5x, trop bas | 6,2x sous 50 M€ de valeur (EY, 65 opérations) ; 5,9x pour C2AI | 6x par défaut |
| Gain IA trop optimiste : 6,2 % de la masse salariale en central | Acemoglu (2024) : au plus 0,71 % de productivité totale en dix ans (résumé de l'article) | Taux de capture de 10, 20 et 40 % selon le scénario, au lieu de 40 % partout |
| Perte liée aux personnes clés sans limite, parfois supérieure à l'EBITDA | Décote de 30 à 40 % au plus citée par un évaluateur, taille comprise (lu dans un résumé, pas à la source) | Perte plafonnée à 40 % de l'EBITDA |
| Plantage sur un dépôt sans compte de résultat | Comptes de Thermacome | Exercice ignoré |

## 3. Cas de rachats réels

| Cible | Date | Prix des titres | Valeur d'entreprise | EBITDA | Multiple |
|---|---|---|---|---|---|
| C2AI, instrumentation, 45 salariés | Juin 2025 | 8,7 M€ | 8,4 M€ (trésorerie nette de 272 k€) | 1 423 k€ | 5,9x |
| Thermacome, chauffage, 32 salariés | Avril 2020 | 7 M€ | Dette nette non trouvée | Résultat d'exploitation de 972 k€ | 7,2x ce résultat, hors dette |
| Distrilabo, instrumentation, 20 salariés | Décembre 2019 | 5,2 M€ | Trésorerie non trouvée | Résultat d'exploitation 2018 de 387 k€ | 13,4x ce résultat, hors trésorerie |

Ces trois sociétés sont plus petites que la cible du projet. Le prix de Distrilabo montre qu'un multiple seul n'explique pas tout : trésorerie, stock et synergies comptent. Les chiffres de Thermacome viennent d'un résumé de presse.

## 4. Ce qui reste différent des experts

- **Le scénario central ne suppose ni croissance forte, ni hausse du multiple.** Dans l'étude EY, sous 50 M€, la création de valeur vient à 46 % du résultat, 25 % du multiple et 29 % du désendettement. L'outil est donc plus prudent que ce qu'ont obtenu les fonds. À l'inverse, l'étude ne porte que sur des sociétés cédées par des fonds, acquisitions comprises : elle est flatteuse.
- **Pas d'actualisation des flux.** L'expert d'Ober retient un DCF à 11,4 %, l'outil un multiple.
- **Pas de besoin en fonds de roulement normatif.** L'expert ajoute 1,4 € par action pour un BFR ramené à la normale.
- **Multiple unique.** Il devrait dépendre de la taille, du secteur et de la croissance.

## 5. Sources

- [Thermador Groupe, comptes semestriels 2025](https://www.thermador-groupe.fr/wp-content/uploads/rapport-etats-financiers-consolides-resumes-au-30-juin-2025.pdf), pages 6, 8 et 9 : C2AI.
- [Thermador Groupe, document d'enregistrement universel 2019](https://www.thermador-groupe.fr/app/uploads/ra-2019-urd-gb-03-03-2020-09h00.pdf), pages 102 et 115 : Distrilabo.
- [Acquisition de Thermacome](https://www.marketscreener.com/quote/stock/THERMADOR-GROUPE-43328026/news/Thermador-Groupe-Acquisition-of-Thermacome-company-30506417/) : résumé seulement.
- [France Invest / EY, création de valeur, vintage 2024](https://www.ey.com/content/dam/ey-unified-site/ey-com/fr-fr/insights/private-equity/documents/ey-creation-de-valeur-19022026.pdf), pages 5, 12, 16, 17 et 18.
- [Argos Index, premier trimestre 2026](https://argos.fund/wp-content/uploads/2026/05/ARGOS-INDEX-Q1-2026_EN.pdf) : 8,6x, pour des opérations plus grandes que la cible du projet.
- [Ober, projet de note en réponse avec le rapport de Ledouble, novembre 2023](https://bdif.amf-france.org/back/api/v1/documents/2023/223C1791/FB3F52BA0A2D9354CAD26FBC02F574FDCF58624C3A84088069BE2799D1F827DC.pdf), pages 66, 72, 79 à 84.
- [Eloundou et al., données d'exposition par tâche](https://github.com/openai/GPTs-are-GPTs).
- [Acemoglu, The Simple Macroeconomics of AI](https://economics.mit.edu/sites/default/files/2024-05/The%20Simple%20Macroeconomics%20of%20AI.pdf) : résumé seulement.
- [Copeps, décote des PME](https://copeps.fr/actualites/le-taux-de-decote-pme-definition/) : résumé seulement.

## 6. Test rétrospectif sur des entreprises tombées en procédure

Fait le 29 décembre 2026. Question : avec les seuls comptes publiés avant le jugement, le screening aurait-il donné l'alerte ?

**Échantillon** : distributeurs (codes NAF 45 et 46) de 8 à 150 M€ de chiffre d'affaires, entrés en redressement ou en liquidation entre 2019 et 2026 d'après le BODACC. Témoins : entreprises actives de même code d'activité, sans procédure relevée, lues à la même date. Comptes clos au plus 30 mois avant. La règle a été choisie sur le premier groupe, puis vérifiée sur le second.

| Constat | Défaillantes, groupe 1 (60) | Témoins (73) | Défaillantes, groupe 2 (54) | Témoins (61) |
|---|---|---|---|---|
| Au moins 3 signes sur 4 | 58 % | 7 % | 41 % | 11 % |
| Au moins 2 signes sur 4 | 83 % | 25 % | 65 % | 21 % |
| Aucun signe | 7 % | 48 % | 7 % | 52 % |

Les quatre signes : perte nette, EBITDA nul ou négatif, fonds propres sous 10 % du chiffre d'affaires, trésorerie de moins d'une semaine de charges. Une alerte s'affiche à partir de trois.

Dans le premier groupe, 63 % des défaillantes avaient un EBITDA négatif, contre 15 % des témoins : le screening leur refusait donc déjà un MOIC.

**Limites** : la moitié environ des défaillantes passe sous le seuil de trois signes. Beaucoup avaient cessé de publier leurs comptes : seules celles qui publiaient encore sont testées. Les témoins sont des survivants, tirés de l'ordre de l'API et non au hasard. Ce n'est pas une probabilité de défaillance.
