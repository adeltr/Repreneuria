# Origine des données de `negoce`

`negoce` est une entreprise **fictive**. Elle sert aux tests automatisés ; elle ne prouve rien sur l'utilité du système.

## Comptes (`exports/balance.csv`)

- Point de départ : les comptes publics de trois exercices (2022 à 2024) d'une entreprise réelle de commerce de gros de fournitures industrielles (code 46.69B), de 100 à 199 salariés.
- Source : « Données financières détaillées des entreprises », Signaux Faibles, d'après les comptes déposés à l'INPI. Licence Ouverte 2.0. Lecture du 29 décembre 2026.
- Transformation : chaque montant est multiplié par un coefficient commun et par un écart propre à chaque ligne, puis arrondi au millier d'euros. Les totaux de la liasse ne s'y retrouvent donc pas à l'euro près.
- L'entreprise de départ n'est nommée nulle part, volontairement : **rien de ce qui suit ne la décrit**.

## Tout le reste

Organisation, tâches, clients, commandes, contrats, courriels, entretiens et noms de personnes sont inventés. Toute ressemblance est fortuite.

- `profil.yaml`, `defauts.md`, `exports/correspondance.yaml` et `documents/ecrits/` sont écrits à la main.
- `verite.json`, les autres fichiers de `exports/` (hors balance), `documents/generes/`, `entretiens/` et `questionnaire.csv` sont produits par `repreneuria donnees generer negoce`, à graine fixe. Les textes générés viennent de gabarits, pas d'un modèle de langage : ils sont plus réguliers que de vrais documents.
