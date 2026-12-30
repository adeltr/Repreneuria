# E8 — Outils complémentaires

## Objectif

Évaluer, un par un, les outils open source repérés, et n'intégrer que ceux qui font mieux que la solution de base déjà en place. Le système fonctionne sans eux : cette étape améliore, elle ne débloque rien.

Cette étape peut se faire à tout moment après E4 pour les outils d'extraction, et après E7 pour les outils d'exécution. Chaque outil est indépendant des autres.

## Contexte à lire

- `CLAUDE.md`, règle sur les licences
- `docs/references/outils-et-licences.md` en entier
- La fiche de l'étape où l'outil s'insère (E3, E4, E7 ou E9)

## Prérequis

L'étape où l'outil s'insère est terminée, avec sa solution de base et son jeu d'évaluation.

## Protocole commun à chaque outil

1. **Licence** : relire le fichier de licence du dépôt et, pour un modèle, la licence des poids. Seules MIT, Apache 2.0 et BSD sont admises.
2. **État du projet** : date du dernier commit, tickets ouverts, documentation. Un projet abandonné est écarté.
3. **Installation** en local, hors du chemin critique.
4. **Comparaison** avec la solution de base, sur le même jeu d'évaluation, avec les mêmes mesures : qualité, coût, délai.
5. **Décision** : intégrer seulement si le gain est net et mesuré. Sinon, écarter et dire pourquoi.
6. **Intégration** derrière l'interface existante. La solution de base reste disponible par configuration.
7. **Consigner** le résultat dans `docs/references/outils-et-licences.md` : date, mesures, décision.

Un outil qui n'apporte rien n'est pas intégré, même s'il fonctionne.

## Sous-étapes

| Sous-étape | Outil | Solution de base à battre | Mesure de comparaison | S'insère dans |
|---|---|---|---|---|
| E8.1 | GLiNER2, ScaleDown | Extraction par LLM à sortie typée | Rappel et précision des mentions, coût par document, tenue du français | E4.1, agents `Extracteur` et `Classeur` |
| E8.2 | NVIDIA Auto-Ontology | Lecture du schéma par script, description par LLM | Qualité des entités et relations proposées sur une base de gestion | E4.2 |
| E8.3 | TimesFM | Tendance linéaire | Erreur de prévision sur des séries mensuelles réelles | E3.1, prévisions de trésorerie de l'`Analyste` |
| E8.4 | LangWatch | Tables `appel_modele` et `execution_etape` | Ce qu'il apporte en diagnostic et en évaluation, coût d'hébergement | E7.4 |
| E8.5 | Agent Memory, Company Brain | Table `memoire` par agent et par entreprise | Baisse du taux de correction après retour d'expérience ; cloisonnement par entreprise garanti | E7.4 |
| E8.6 | AgenticOS | File de validation maison | Confort de validation pour les utilisateurs, intégration par API | E7.3 |
| E8.7 | ZeroAuthy | Keycloak | Maturité, correctifs de sécurité, stabilité | E9.1 |

Deux sujets à instruire si le besoin apparaît :

- **Connecteur comptable par MCP** (Pennylane ou autre) : rechercher un dépôt sous licence admise, quand une PME pilote utilise ce logiciel.
- **Chatwoot** : seulement si une SOP de service client demande une boîte partagée.

## Critères d'acceptation

- [x] Chaque outil évalué a une entrée datée dans `docs/references/outils-et-licences.md` : licence relue, mesures comparées, décision motivée.
- [x] Chaque outil intégré bat la solution de base sur la mesure annoncée.
- [x] Chaque outil intégré peut être désactivé par configuration, et les tests passent dans les deux cas.
- [x] Aucun outil sous licence non admise n'a été ajouté.
- [x] La mémoire des agents reste cloisonnée par entreprise : un test le prouve.

Bilan : un seul outil intégré, GLiNER2, pour le masquage des noms. Six outils ont été écartés sans installation, pour un motif éliminatoire. Détail et mesures dans `docs/references/outils-et-licences.md`.

## Hors périmètre

- Les outils écartés pour leur licence : Multica, Dify, NocoDB, OpenHuman.
- Agency Agents, déjà utilisé en E6.
- Le réentraînement de modèles.

## Git

Branche :

```bash
git checkout -b etape/e8-outils
```

Un commit par outil, que la décision soit d'intégrer ou d'écarter :

```bash
git commit -m "feat(outils): intégrer <outil> pour <usage>" -m "Mesure : <résultat face à la solution de base>" -m "Étape: E8.<n>"
```

```bash
git commit -m "docs(outils): écarter <outil> après essai" -m "Motif : <raison>" -m "Étape: E8.<n>"
```

Pousser :

```bash
git push -u origin etape/e8-outils
```

Pull request : `E8 — Outils complémentaires`. Étiquette après fusion : `e8-termine`.
