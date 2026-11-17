# Repreneuria — plan final

## 1. Ce que fait le système

Repreneuria accompagne un repreneur de petite PME sur tout le cycle : évaluer une cible, modéliser l'entreprise rachetée, confier ses procédures à des agents IA, et vérifier que la valeur promise est bien créée.

![Schéma d'orchestration](docs/architecture.png)

La version vectorielle du schéma est dans `docs/architecture.svg`.

## 2. Décisions prises

| Sujet | Décision | Raison |
|---|---|---|
| Utilisateur | Toi seul d'abord, puis d'autres repreneurs | L'authentification arrive en E9, mais chaque donnée porte un `entreprise_id` dès E1 |
| Stack de référence | Open source, construite en premier | Ne pas dépendre de licences |
| Stack Microsoft | Adaptateur ajouté en E8 | Fabric, Power Automate et Copilot Studio traduisent les mêmes SOPs |
| Licences | MIT, Apache 2.0 et BSD uniquement | Permettent la vente et l'hébergement pour des clients |
| Ontologie | Modèle fixe à remplir, pas une ontologie inventée par entreprise | Plus fiable sur peu de données, et rend les entreprises comparables |
| Agents | Workflow déterministe, agents à des étapes précises | Plus fiable et auditable que des agents qui discutent librement |
| Intelligence externe | API publiques dès le screening, par un registre de sources vérifiées | L'annuaire Public APIs sert à découvrir ; chaque source est admise après lecture de ses conditions |
| Types d'agents | Huit types définis par la nature du travail, réutilisés entre services | Un petit nombre de briques testées plutôt qu'un agent sur mesure par SOP |
| Données de test | 3 PME : comptes réels, données internes synthétiques | Aucune donnée interne de PME n'est publique |
| Ordre | La PME `negoce` passe tout le pipeline, puis les deux autres | Éviter de répéter trois fois une erreur de conception |

## 3. Le pipeline en deux temps

Le même moteur de valeur tourne deux fois, avec plus ou moins de données.

**Avant rachat.** Tu n'as que les comptes et la data room. Le système produit une estimation : MOATs, dépendance au dirigeant, potentiel IA approximatif, MOIC en trois scénarios.

**Après rachat.** Tu as accès à tout. Le système construit l'ontologie réelle, refait le scoring tâche par tâche, conçoit l'organisation cible et écrit les SOPs.

**En continu.** L'exécution mesure la valeur réalisée. Les écarts avec la prédiction recalibrent le moteur de valeur, ce qui améliore les estimations des prochaines cibles.

## 4. Les étapes de développement

Chaque étape a une fiche dans `docs/etapes/`. La fiche est le prompt à donner à la session de développement : objectif, contexte à lire, sous-étapes, critères d'acceptation, git.

| Étape | Contenu | Livrable vérifiable | Dépend de |
|---|---|---|---|
| [E0](docs/etapes/E0-socle.md) | Socle du dépôt : outillage, base de données, intégration continue | `uv run pytest` passe sur un dépôt vide de logique | — |
| [E1](docs/etapes/E1-coeur-commun.md) | Cœur commun : ontologie fixe, moteur de valeur, couche modèles | Une entreprise saisie à la main donne un gain en euros par tâche | E0 |
| [E2](docs/etapes/E2-donnees.md) | Données : connecteurs réels, registre d'API publiques, générateur des 3 PME | Les 3 PME sont chargées en base ; le registre liste les sources admises | E1 |
| [E3](docs/etapes/E3-avant-rachat.md) | Module avant rachat : finance, intelligence externe, MOATs, dépendance, MOIC | Un rapport de screening par PME, avec comparaison aux pairs et MOIC en 3 scénarios | E2 |
| [E4](docs/etapes/E4-ontologie.md) | Ontologie après rachat : documents, entretiens, validation humaine | L'ontologie de `negoce` est remplie à partir de ses documents, et corrigeable | E2 |
| [E5](docs/etapes/E5-design-organisationnel.md) | Design organisationnel en 5 sous-étapes | Un dossier de design pour `negoce` : diagnostic, carte des capacités, tâches, structure cible, scoring | E4 |
| [E6](docs/etapes/E6-sops.md) | SOPs : processus actuels, puis SOPs cibles en YAML | Les SOPs prioritaires de `negoce`, validées par le schéma | E5 |
| [E7](docs/etapes/E7-execution-open-source.md) | Exécution open source : moteur, huit types d'agents, validation humaine, mesure par levier | Une SOP de `negoce` s'exécute de bout en bout avec validation et trace | E6 |
| [E8](docs/etapes/E8-adaptateur-microsoft.md) | Adaptateur Microsoft | La même SOP s'exécute dans Power Automate avec approbation | E7 |
| [E9](docs/etapes/E9-passage-a-l-echelle.md) | Authentification, plusieurs clients, déploiement | Deux utilisateurs ne voient chacun que leurs entreprises | E7 |

E3 et E4 sont indépendantes l'une de l'autre : elles peuvent avancer en parallèle après E2.

## 5. Jalons

| Jalon | Étapes | Ce que tu peux faire à ce stade |
|---|---|---|
| J1 — Outil de screening | E0 à E3 | Évaluer de vraies cibles à partir de leurs comptes publics |
| J2 — Modélisation | E4 à E6 sur `negoce` | Produire le plan de transformation d'une PME |
| J3 — Exécution | E7 sur `negoce` | Faire tourner des agents sur des SOPs, avec validation |
| J4 — Généralisation | E4 à E7 sur `maintenance` et `courtage` | Vérifier que l'outil tient sur trois métiers |
| J5 — Microsoft | E8 | Déployer chez une PME équipée Microsoft 365 |
| J6 — Ouverture | E9 | Donner l'accès à d'autres repreneurs |

J1 est utile seul : il sert avant tout rachat.

**Test de généralisation (J4).** Le scoring doit classer les trois PME dans cet ordre de part automatisable : `courtage` > `negoce` > `maintenance`. Si l'ordre est différent, le scoring est à revoir avant d'aller plus loin.

## 6. Méthode de design organisationnel

L'étape E5 suit les pratiques publiques des grands cabinets de conseil. Le principe central : on part de la stratégie et des capacités, et la structure vient en dernier.

| Sous-étape | Pratique de référence |
|---|---|
| Diagnostic | Lecture en 5 dimensions du Star Model de Galbraith ; analyse des étendues de contrôle et des niveaux hiérarchiques |
| Capacités | Carte de capacités à 3 niveaux ; classement différenciante, nécessaire ou support ; maturité de 1 à 5 sur 5 dimensions |
| Estimation des tâches | Analyse d'activités : répartition du temps de chaque poste ; classification des processus APQC ; tâches de référence ROME et O\*NET |
| Design structurel | Options de structure évaluées contre des critères de design ; droits de décision RAPID |
| Scoring | Potentiel technique d'automatisation par activité, puis conversion en valeur par le moteur de valeur |

Le détail, les grilles et les sources sont dans `docs/references/design-organisationnel.md`.

## 7. Les agents : types, services, valeur

Le détail est dans `docs/references/agents.md`.

**Huit types d'agents**, définis par la nature du travail : Extracteur, Classeur, Rapprocheur, Rédacteur, Analyste, Veilleur, Coordinateur, Vérificateur. Ils s'assemblent selon cinq schémas fixes. L'enchaînement est porté par le workflow, pas par un agent chef d'orchestre.

**Où ils agissent** : prospection, devis, administration des ventes, suivi des clients, achats, service client, comptabilité fournisseurs, comptabilité clients et recouvrement, trésorerie et pilotage, ressources humaines, conformité, direction. Pour chaque service, la référence donne les types d'agents, la fiche Agency Agents de départ et le niveau d'autonomie initial.

**Comment ils créent de la valeur** : dix leviers en trois familles.

| Famille | Leviers | Compté dans le scénario central |
|---|---|---|
| Baisser les coûts | Temps de traitement, sous-traitance évitée, erreurs et reprises, pénalités et escomptes | Oui, sous conditions |
| Libérer de la trésorerie | Encaissement plus rapide, stock ajusté | Oui, sur la dette nette |
| Efficacité et chiffre d'affaires | Délai de réponse, couverture complète, croissance sans embauche, moindre dépendance au dirigeant | Non pour le chiffre d'affaires, tant qu'il n'est pas mesuré |

## 8. Outils retenus

| Besoin | Outil | Licence | Étape |
|---|---|---|---|
| Extraction dans les documents | GLiNER2, ScaleDown | Apache 2.0, MIT | E4 |
| Ontologie depuis une base | NVIDIA Auto-Ontology | Apache 2.0 | E4 |
| Prévisions financières | TimesFM | Apache 2.0 | E3 |
| Découverte de sources externes | Public APIs (annuaire) | MIT pour la liste | E2 |
| Fiches d'agents à adapter | Agency Agents | MIT | E6 |
| Workflows | LangGraph | MIT | E7 |
| Agents typés | PydanticAI | MIT | E7 |
| Validation humaine | File maison, AgenticOS à évaluer | Apache 2.0 | E7 |
| Mémoire | Agent Memory, Company Brain | Apache 2.0 | E7 |
| Traces et évaluations | LangWatch | Apache 2.0 | E7 |
| Authentification | ZeroAuthy à évaluer | Apache 2.0 | E9 |

La liste complète, avec les outils écartés et les points non vérifiés, est dans `docs/references/outils-et-licences.md`.

## 9. Risques et parades

| Risque | Parade |
|---|---|
| Les données internes sont synthétiques : le scoring n'est pas validé sur du réel | Calibrer sur ROME et O\*NET ; afficher chaque estimation comme une hypothèse ; recalibrer dès le premier vrai dossier |
| Une API publique disparaît ou change ses conditions | Registre daté, source officielle préférée, repli prévu par source |
| Le gain de chiffre d'affaires promis par les agents ne se réalise pas | Ces leviers restent hors du scénario central jusqu'à leur mesure |
| Un outil repéré sur Instagram ne tient pas ses promesses | Chaque fiche prévoit un essai court et une solution de repli |
| Construire deux fois le système | Cœur commun unique ; seule la couche d'exécution a deux adaptateurs |
| Le gain de temps ne devient pas du résultat | Le moteur de valeur applique un taux de capture explicite (voir `docs/references/modele-de-valeur.md`) |
| Les agents font des erreurs en production | Quatre niveaux d'autonomie ; un agent monte de niveau sur preuve mesurée |
| Données personnelles des salariés | Pseudonymisation dès l'ingestion ; à faire valider par un juriste avant le premier vrai dossier |
| Introduire des agents change le travail des salariés | Le design structurel (E5.4) produit un plan de transition par poste ; les obligations sociales sont à vérifier avec un conseil |

## 10. Ce qui n'est pas dans ce plan

- La recherche de cibles à grande échelle (sourcing automatique sur tout un secteur).
- Le montage juridique et financier du rachat.
- L'application mobile.
- Le réentraînement de modèles.

## 11. Comment lancer une étape

Dans une session Claude Code ouverte sur ce dépôt :

```
/etape E0
```

La skill `etape` charge la fiche, applique les conventions git et s'arrête aux critères d'acceptation. Sans la skill, donner la consigne : « Réalise l'étape décrite dans `docs/etapes/E0-socle.md` en suivant `docs/GIT.md`. »
