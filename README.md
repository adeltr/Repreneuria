# Repreneuria

Outil d'aide à la reprise de petites PME et à leur transformation par l'IA : évaluer une cible, modéliser l'entreprise rachetée, confier ses procédures à des agents sous contrôle humain, mesurer la valeur créée.

![Schéma d'orchestration](docs/architecture.png)

## État

Le dépôt contient le plan et les fiches de développement. Aucun code n'est encore écrit. L'avancement est suivi dans `docs/GIT.md`.

## Où lire quoi

| Document | Contenu |
|---|---|
| [`PLAN.md`](PLAN.md) | Le plan final : décisions, étapes, jalons, risques |
| [`CLAUDE.md`](CLAUDE.md) | Contexte permanent et règles d'architecture, chargé dans chaque session |
| [`docs/architecture.svg`](docs/architecture.svg) | Schéma d'orchestration : quel outil, pour quoi faire |
| [`docs/GIT.md`](docs/GIT.md) | Conventions git, commandes par étape, tableau d'avancement |
| [`docs/etapes/`](docs/etapes/) | Une fiche par étape de développement, E0 à E9 |
| [`docs/references/design-organisationnel.md`](docs/references/design-organisationnel.md) | Méthode de design organisationnel |
| [`docs/references/modele-de-valeur.md`](docs/references/modele-de-valeur.md) | Formules : automatisabilité, valeur, MOIC, dépendance au dirigeant, MOATs |
| [`docs/references/agents.md`](docs/references/agents.md) | Les huit types d'agents, où ils agissent, quel type pour quel service, comment ils créent de la valeur |
| [`docs/references/intelligence-externe.md`](docs/references/intelligence-externe.md) | API publiques : registre des sources, analyses avant rachat, usage par les agents |
| [`docs/references/outils-et-licences.md`](docs/references/outils-et-licences.md) | Outils retenus et écartés, licences vérifiées, sources de données |

## Lancer une étape

Dans une session Claude Code ouverte sur ce dépôt :

```
/etape E0
```
