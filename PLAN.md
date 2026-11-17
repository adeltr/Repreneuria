# Repreneuria — plan final

Version révisée : cible de 100 à 250 salariés, tout en Python, cœur repris de `Valuecreation`, PME pilotes réelles.

## 1. Ce que fait le système

Repreneuria accompagne le rachat d'une PME de 100 à 250 salariés et sa transformation par l'IA : évaluer une cible, modéliser l'entreprise rachetée, confier ses procédures à des agents sous contrôle humain, et vérifier que la valeur promise est bien créée.

![Schéma d'orchestration](docs/architecture.png)

La version vectorielle du schéma est dans `docs/architecture.svg`.

## 2. Décisions prises

| Sujet | Décision | Raison |
|---|---|---|
| Taille des cibles | PME de 100 à 250 salariés | En dessous, le gain capté par les agents est trop faible face au coût de mise en place |
| Langage | Tout en Python | Un seul langage, une seule chaîne de tests |
| Cœur | Repris de `Valuecreation`, porté en Python | Le moteur, le vocabulaire en couches et le contrat du copilote existent et sont testés |
| Adaptation à toute entreprise | Un socle commun et une extension par secteur | Ajouter un secteur ne touche pas au moteur |
| Données | Une ou deux PME pilotes réelles ; une entreprise synthétique pour les tests automatisés | Seul le réel valide l'utilité ; le synthétique valide la mécanique |
| Utilisateur | Toi seul d'abord, puis d'autres | L'authentification arrive en E9, mais chaque donnée porte un `entreprise_id` dès E1 |
| Stack d'exécution de référence | Open source | Ne pas dépendre de licences |
| Outils repérés sur Instagram | Reportés en E8, sauf Agency Agents | Le système se construit sans eux ; ils s'ajoutent s'ils font mieux que la base |
| Stack Microsoft | En dernier (E10), mais prévue dès la conception | Importante à cette taille de cible ; les mêmes SOPs y sont traduites |
| Licences | MIT, Apache 2.0 et BSD uniquement | Permettent la vente et l'hébergement pour des clients |
| Agents | Workflow déterministe, huit types d'agents à des étapes précises | Plus fiable et auditable que des agents qui discutent librement |
| Intelligence externe | API publiques dès le screening, par un registre de sources vérifiées | L'annuaire Public APIs sert à découvrir ; chaque source est admise après lecture de ses conditions |

## 3. Le modèle en cinq couches

Repris de `Valuecreation`, avec une couche ajoutée pour l'organisation.

```
C0  Contexte et thèse       secteur, modèle d'affaires → choisit le gabarit
C1  Pont de valeur          MOIC entre l'entrée et la sortie
C2  Métriques financières   chiffre d'affaires, coûts, BFR, investissements, flux
C3  Métriques opérationnelles du secteur
C4  Organisation            rôles, tâches, capacités, SOPs, agents        ← ajout Repreneuria
```

La causalité remonte : ce que font les agents (C4) déplace des métriques (C3, C2), ce qui déplace le MOIC (C1). Il n'y a qu'un seul calcul de MOIC, celui du moteur de scénarios.

Quatre invariants s'appliquent partout : aucun chiffre produit par un LLM, aucune confiance sans base, vocabulaire contrôlé, validation humaine avant simulation. Le détail est dans `docs/references/reprise-valuecreation.md`.

## 4. Le pipeline en deux temps

**Avant rachat.** Tu n'as que les comptes, l'intelligence externe et la data room. Le système produit une estimation : MOATs, dépendance aux personnes clés, potentiel IA approximatif, MOIC en trois scénarios.

**Après rachat.** Tu as accès à tout. Le système construit l'ontologie réelle, chiffre la valeur tâche par tâche, conçoit l'organisation cible et écrit les SOPs.

**En continu.** L'exécution mesure la valeur réalisée. Les écarts recalibrent le modèle de valeur, ce qui améliore les estimations des cibles suivantes.

## 5. Les étapes de développement

Chaque étape a une fiche dans `docs/etapes/`. La fiche est le prompt à donner à la session de développement.

| Étape | Contenu | Livrable vérifiable | Dépend de |
|---|---|---|---|
| [E0](docs/etapes/E0-socle.md) | Socle du dépôt : outillage, base, intégration continue | Les vérifications passent sur un dépôt sans logique | — |
| [E1](docs/etapes/E1-coeur-commun.md) | Cœur : port de `Valuecreation`, ontologie de l'organisation, valeur des tâches | Les 47 tests d'origine passent en Python ; une entreprise saisie à la main donne des leviers et un MOIC | E0 |
| [E2](docs/etapes/E2-donnees.md) | Données : connecteurs réels, registre d'API publiques, entreprise de test, import d'un pilote | L'entreprise de test est en base ; le registre liste les sources admises | E1 |
| [E3](docs/etapes/E3-avant-rachat.md) | Avant rachat : finance, intelligence externe, MOATs, dépendance, MOIC | Un rapport de screening sur de vraies entreprises | E2 |
| [E4](docs/etapes/E4-ontologie.md) | Ontologie après rachat : documents, systèmes, entretiens et questionnaire, validation humaine | L'ontologie de l'entreprise de test est remplie et corrigeable | E2 |
| [E5](docs/etapes/E5-design-organisationnel.md) | Design organisationnel en 5 sous-étapes | Un dossier de design complet | E4 |
| [E6](docs/etapes/E6-sops.md) | SOPs : processus actuels, puis SOPs cibles en YAML | Les SOPs prioritaires, validées par le schéma | E5 |
| [E7](docs/etapes/E7-execution-open-source.md) | Exécution open source : moteur, huit types d'agents, validation humaine, mesure par levier | Une SOP s'exécute de bout en bout avec validation et trace | E6 |
| [E8](docs/etapes/E8-outils-complementaires.md) | Outils complémentaires, évalués un par un | Chaque outil a une décision datée et mesurée | E4 ou E7 selon l'outil |
| [E9](docs/etapes/E9-passage-a-l-echelle.md) | Authentification, plusieurs clients, déploiement | Deux utilisateurs ne voient chacun que leurs entreprises | E7 |
| [E10](docs/etapes/E10-adaptateur-microsoft.md) | Adaptateur Microsoft : Fabric, Power Automate, Copilot Studio | La même SOP s'exécute dans Power Automate avec approbation | E7 |

E3 et E4 sont indépendantes l'une de l'autre après E2.

## 6. Les PME pilotes

Une ou deux PME réelles de 100 à 250 salariés, à trouver par le porteur du projet. Elles n'ont pas besoin d'être rachetées : un diagnostic offert suffit.

| Moment | Ce qu'on fait avec le pilote |
|---|---|
| Après E3 | Screening sur ses comptes et sur ses pairs : le rapport dit-il quelque chose d'utile au dirigeant ? |
| Après E4 | Import de ses données, entretiens par échantillon, questionnaire de répartition du temps |
| Après E6 | Dossier de design et premières SOPs, relus avec la direction |
| Après E7 | Deux ou trois SOPs en service sur un ou deux services, avec de vrais valideurs |

**Conditions d'un pilote** :

- Un accord écrit avec l'entreprise sur les données, leur usage et leur durée de conservation.
- Un responsable désigné côté entreprise.
- Les données réelles ne sont **jamais** dans le dépôt : elles vivent dans un dossier `pilotes/` ignoré par git, ou sur un stockage séparé.
- Les noms de personnes sont pseudonymisés dès l'import.
- Le modèle est hébergé en local, ou chez un fournisseur accepté par écrit par l'entreprise.
- À cette taille, l'entreprise a un comité social et économique : son information ou sa consultation sur le projet est à cadrer avec un conseil avant tout entretien.
- Le plan est révisé après chaque pilote avec ce qu'on a appris.

## 7. Jalons

| Jalon | Étapes | Ce que tu peux faire à ce stade |
|---|---|---|
| J1 — Screening | E0 à E3 | Évaluer de vraies cibles ; premier retour d'un dirigeant de pilote |
| J2 — Modélisation | E4 à E6 | Dossier de design et SOPs sur l'entreprise de test, puis sur le pilote 1 |
| J3 — Exécution | E7 | Des SOPs en service sur le pilote 1 ; première valeur mesurée |
| J4 — Adaptation | Extension de secteur, E4 à E7 sur le pilote 2 | Vérifier que le système s'adapte à une autre entreprise |
| J5 — Outils | E8 | Améliorer l'extraction, les traces, la mémoire, là où c'est mesurable |
| J6 — Ouverture | E9 | Donner l'accès à d'autres utilisateurs |
| J7 — Microsoft | E10 | Déployer chez une PME équipée Microsoft 365 |

J1 est utile seul. E10 peut être avancé si un pilote l'exige.

**Test d'adaptation (J4).** Passer au pilote 2 ne doit demander que l'écriture d'une extension de secteur et de ses tests. Si un fichier du moteur doit changer, la conception est à revoir.

## 8. Méthode de design organisationnel

L'étape E5 suit les pratiques publiques des grands cabinets de conseil. Le principe central : on part de la stratégie et des capacités, et la structure vient en dernier.

| Sous-étape | Pratique de référence |
|---|---|
| Diagnostic | Star Model de Galbraith en 5 dimensions ; étendues de contrôle et niveaux hiérarchiques |
| Capacités | Carte à 3 niveaux ; classement différenciante, nécessaire ou support ; maturité de 1 à 5 sur 5 dimensions |
| Estimation des tâches | Analyse d'activités par questionnaire de répartition du temps ; classification APQC ; tâches de référence ROME et O\*NET |
| Design structurel | Options de structure évaluées contre des critères de design ; droits de décision RAPID |
| Scoring | Automatisabilité par tâche, type d'agent, valeur, puis leviers pour le moteur de scénarios |

Le détail est dans `docs/references/design-organisationnel.md`.

## 9. Les agents : types, services, valeur

Le détail est dans `docs/references/agents.md`.

**Huit types d'agents**, définis par la nature du travail : Extracteur, Classeur, Rapprocheur, Rédacteur, Analyste, Veilleur, Coordinateur, Vérificateur. Ils s'assemblent selon cinq schémas fixes. L'enchaînement est porté par le workflow, pas par un agent chef d'orchestre.

**Où ils agissent** : prospection, devis, administration des ventes, suivi des clients, achats, service client, comptabilité fournisseurs, comptabilité clients et recouvrement, trésorerie et pilotage, ressources humaines, conformité, direction.

**Comment ils créent de la valeur** : dix leviers en trois familles, chacun converti en levier du moteur de scénarios.

| Famille | Leviers | Compté dans le scénario central |
|---|---|---|
| Baisser les coûts | Temps de traitement, sous-traitance évitée, erreurs et reprises, pénalités et escomptes | Oui, sous conditions |
| Libérer de la trésorerie | Encaissement plus rapide, stock ajusté | Oui, sur la dette nette |
| Efficacité et chiffre d'affaires | Délai de réponse, couverture complète, croissance sans embauche, moindre dépendance aux personnes clés | Non pour le chiffre d'affaires, tant qu'il n'est pas mesuré |

## 10. Outils

**Socle, dès le départ** : Python, PostgreSQL, un LLM open source servi par une API compatible OpenAI, LangGraph et PydanticAI pour l'exécution, Agency Agents comme source de fiches d'agents, l'annuaire Public APIs pour découvrir des sources.

**Complémentaires, évalués en E8** : GLiNER2, ScaleDown, Auto-Ontology, TimesFM, LangWatch, Agent Memory, Company Brain, AgenticOS, ZeroAuthy. Chacun n'entre que s'il bat la solution de base sur une mesure.

**Écartés pour leur licence** : Multica, Dify, NocoDB, OpenHuman.

La liste complète est dans `docs/references/outils-et-licences.md`.

## 11. Risques et parades

| Risque | Parade |
|---|---|
| La thèse économique ne tient pas sur une vraie entreprise | Pilote réel dès J1 ; plan révisé après chaque pilote |
| Aucune PME pilote n'est trouvée | J1 reste utile seul ; l'entreprise de test permet d'avancer jusqu'à E7, sans valider l'utilité |
| Le gain de temps ne devient pas du résultat | Voie de capture explicite, confirmée par un humain ; sans elle, pas de levier validé |
| Le gain de chiffre d'affaires promis ne se réalise pas | Ces leviers restent en hypothèse, donc hors simulation, jusqu'à leur mesure |
| Le port en Python introduit des écarts avec `Valuecreation` | Les 47 tests d'origine sont portés et doivent donner les mêmes résultats |
| Le système ne s'adapte pas à un autre secteur | Socle et extensions ; test d'adaptation en J4 |
| Les agents font des erreurs en production | Quatre niveaux d'autonomie ; montée sur preuve mesurée ; descente automatique |
| Une API publique disparaît ou change ses conditions | Registre daté, source officielle préférée, repli prévu par source |
| Données personnelles des salariés | Pseudonymisation dès l'import ; à faire valider par un juriste avant le premier pilote |
| Introduire des agents change le travail de 100 à 250 personnes | Plan de transition par rôle (E5.4) ; comité social et économique associé ; obligations à cadrer avec un conseil |
| Les interfaces Microsoft ne permettent pas la traduction prévue | E10 commence par un essai de faisabilité et un arrêt obligatoire |

## 12. Ce qui n'est pas dans ce plan

- L'interface du cockpit de `Valuecreation` (graphe, vue entreprise).
- La recherche automatique de cibles sur tout un secteur.
- Le montage juridique et financier du rachat.
- L'application mobile.
- Le réentraînement de modèles.

## 13. Comment lancer une étape

Dans une session Claude Code ouverte sur ce dépôt :

```
/etape E0
```

La skill `etape` charge la fiche, applique les conventions git et s'arrête aux critères d'acceptation. Sans la skill, donner la consigne : « Réalise l'étape décrite dans `docs/etapes/E0-socle.md` en suivant `docs/GIT.md`. »
