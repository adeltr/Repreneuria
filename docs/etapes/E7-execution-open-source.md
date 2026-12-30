# E7 — Exécution open source

## Objectif

Faire tourner les SOPs avec des agents, sous contrôle humain, et mesurer ce que cela rapporte réellement. C'est la stack de référence : elle ne dépend d'aucune licence.

## Contexte à lire

- `CLAUDE.md`, règles d'architecture 1 et 6
- `docs/etapes/E6-sops.md` en entier (format, niveaux d'autonomie)
- **`docs/references/agents.md` en entier** : types d'agents, règles par type, schémas d'assemblage, leviers de valeur
- `docs/references/modele-de-valeur.md`, sections 8 et 9 (recalibrage, leviers autres que le temps)
- `docs/references/intelligence-externe.md`, sections 4 et 7 (registre, usage par les agents)
- `docs/references/reprise-valuecreation.md`, section 5 (leviers)
- `docs/references/guide-pme.md` (relances, trésorerie, déploiement chez un pilote)

## Prérequis

E6 terminée : au moins une SOP `validee`. Mettre au point sur `negoce`, puis mettre en service sur le pilote, sur un ou deux services d'abord.

## Principe d'orchestration

Les agents ne discutent pas librement entre eux. Une SOP est un **workflow déterministe** : l'ordre des étapes est fixé par le YAML. Un agent intervient à une étape, reçoit une entrée typée et rend une sortie typée. Les agents communiquent par l'état du workflow : la sortie de l'un est l'entrée du suivant. Deux SOPs communiquent par événement : la fin de l'une peut déclencher l'autre.

```
SOP (YAML) ─→ traducteur ─→ graphe LangGraph ─→ exécution
                                   │
                    étape agent ───┼─→ classe d'agent ─→ couche modèles
                    étape outil ───┼─→ connecteur d'outil
                    validation ────┼─→ file de validation ─→ humain
                                   └─→ trace de chaque étape
```

## Sous-étapes

### E7.1 — Moteur d'exécution

Dans `execution/moteur/`.

- **Traducteur** : construit un graphe LangGraph à partir d'une SOP validée. Un nœud par étape. Les conditions et escalades deviennent des arêtes conditionnelles. Le traducteur ne modifie jamais la SOP.
- **Reprise** : l'état du workflow est persisté dans PostgreSQL (points de reprise de LangGraph, avec un stockage maison : le module officiel impose `psycopg`, sous LGPL). Un workflow en attente de validation survit à un redémarrage.
- **Étape `agent`** : une instance de la classe de son type (E7.2), construite à partir de la fiche d'agent et de la consigne de l'étape. PydanticAI n'est pas utilisé : `coeur/modeles` rend déjà des sorties typées avec relances. Sortie validée par le schéma de l'étape. Passe par `coeur/modeles`.
- **Étape `outil`** : interface `Connecteur` avec `lire` et `agir`. Pour `negoce`, des connecteurs simulés : les exports de systèmes, les actions vont dans une boîte d'envoi, la table `action_faite`. Pour un pilote, les connecteurs réels sont écrits au cas par cas, d'abord en lecture seule ; toute action réelle demande l'accord écrit du responsable côté entreprise.
- **Volumes** : exécution par lots, file d'attente, plafond d'exécutions simultanées. Une SOP doit tenir des dizaines de milliers d'exécutions par an.
- **Étape `regle`** : évaluée par le mini-langage de conditions de E6.
- **Garde-fous**, appliqués par le moteur et non laissés au bon vouloir de l'agent :
  - un agent n'accède qu'aux outils de `outils_autorises` ;
  - les champs de `donnees_interdites` sont retirés avant l'appel au modèle ;
  - le contenu lu dans un document ou un message est traité comme une donnée, jamais comme une instruction ;
  - plafond de coût et de durée par exécution ; au-delà, arrêt et escalade ;
  - toute action tournée vers l'extérieur vérifie le niveau d'autonomie avant d'agir.
- **Déclencheurs** : `manuel` (commande), `planifie` (planificateur simple), `evenement` (table `evenement` en base).
- Tables : `execution` (SOP, version, état, début, fin, coût), `execution_etape` (entrée, sortie, durée, jetons, erreur).

Commande : `repreneuria execution essayer negoce <sop>`.

### E7.2 — Bibliothèque d'agents par type

Dans `execution/agents/`. Méthode : `docs/references/agents.md`, sections 1, 2 et 7.

Chaque type d'agent est une classe réutilisable. Une étape de SOP en crée une instance à partir de sa fiche d'agent. On n'écrit pas de code propre à une SOP.

| Classe | Ce qu'elle impose par construction |
|---|---|
| `Extracteur` | LLM à sortie typée, derrière une interface qui permettra un petit modèle (E8) ; contrôles de cohérence par code sur la sortie (totaux, taux de TVA, dates) ; renvoie une confiance par champ |
| `Classeur` | Liste fermée de catégories, dont « incertain » obligatoire, qui part vers un humain |
| `Rapprocheur` | Règles exactes d'abord ; LLM seulement pour les cas flous ; un écart au-dessus du seuil en euros n'est jamais résolu seul |
| `Redacteur` | Tout nombre du texte produit doit exister dans les données d'entrée, vérifié par code ; liste d'interdits de la fiche appliquée |
| `Analyste` | Les calculs sont des fonctions de code ; le LLM ne reçoit que les résultats à commenter |
| `Veilleur` | N'appelle que des sources `admise` du registre ; chaque alerte porte sa source et sa date ; dédoublonnage des alertes |
| `Coordinateur` | Plafond de relances par dossier et par semaine ; état du dossier persisté |
| `Verificateur` | Modèle ou consigne différents de ceux de l'agent contrôlé ; sortie : conforme ou non, avec motif |

- Chaque classe applique le plafond d'autonomie de son type.
- **Choix du modèle** par type, par configuration : le même LLM pour tous au départ ; l'interface permet de brancher un petit modèle pour `Extracteur` et `Classeur` en E8. Le coût par exécution est enregistré par type.
- **Les cinq schémas d'assemblage** sont testés chacun sur une SOP d'exemple.
- **Outils externes** : les `Veilleur` et `Verificateur` passent par le client HTTP du registre (E2.2). Fournir au moins deux agents de référence : un veilleur de solvabilité des clients et un vérificateur de tiers.
- **Jeu d'évaluation par type** : pour chaque classe, un jeu de cas tiré de la vérité terrain de `negoce` avec la sortie attendue. Il sert à comparer deux modèles ou deux consignes avant un changement.

### E7.3 — Humain dans la boucle

Dans `execution/validation/`.

- **File de validation** : table `demande_validation` (exécution, étape, proposition de l'agent, contexte, rôle attendu, échéance).
- **Interface** (extension de l'interface de E4) : liste des demandes en attente ; pour chacune, la proposition, les données d'entrée, la justification de l'agent. Actions : accepter, corriger puis accepter, refuser avec motif.
- Une correction est enregistrée avec la différence entre proposition et version finale : c'est la matière du recalibrage.
- **Comportement par niveau d'autonomie** :
  - niveau 1 : le workflow s'arrête et attend la décision ;
  - niveau 2 : il continue, sauf cas signalé ; un échantillon configurable (20 % par défaut) part en validation après coup ;
  - niveau 3 : il continue ; tout est tracé pour audit.
- **Escalades** : créent une demande adressée au rôle désigné, avec le motif.
- **Échéance dépassée** : relance, puis escalade au responsable de la SOP. Jamais d'exécution par défaut.
- **Arrêt d'urgence** : une commande met une SOP ou tous les agents d'une entreprise en pause.

La file de validation est maison. AgenticOS est évalué en E8.

- **Répartition de la charge** : les demandes sont adressées à un rôle, pas à une personne ; plusieurs valideurs se partagent la file. Un tableau montre la charge de validation par rôle, pour repérer un goulot.
- **Délégation et absence** : un valideur absent a un suppléant désigné.

### E7.4 — Traces, mesure et recalibrage

Dans `execution/mesure/`.

- **Traces** : les tables `appel_modele` et `execution_etape` gardent chaque appel de modèle et chaque étape. LangWatch est évalué en E8.
- **Mesures par SOP et par étape** :
  - taux d'acceptation sans correction ;
  - taux de correction, taux de refus ;
  - temps humain passé en validation ;
  - coût des modèles par exécution ;
  - taux d'erreur technique et taux d'escalade ;
  - les mesures propres déclarées dans la SOP.
- **Mesures par levier** (les dix leviers de `docs/references/agents.md`, section 5) : chaque SOP mesure ceux qu'elle déclare. Par exemple délai de réponse et taux de transformation pour un devis, délai de règlement pour une relance, nombre d'avoirs pour un rapprochement. Les leviers de chiffre d'affaires sont affichés à part, comme « potentiel non compté », tant que la mesure réelle ne les confirme pas.
- **Coût par type d'agent** : coût moyen des modèles et temps de supervision par exécution, pour repérer les SOPs dont la supervision coûte plus que le temps économisé.
- **Valeur réalisée** : temps humain évité (temps de référence de la tâche moins temps réel de validation et de correction), converti en euros par le modèle de valeur avec la voie de capture de la tâche. Comparée à `valeur_prevue`.
- **Retour vers le moteur de scénarios** : la valeur réalisée met à jour le delta des leviers concernés. Un levier de chiffre d'affaires resté en `hypothese` peut être proposé à la validation quand sa mesure est établie. Le MOIC est alors recalculé par le moteur.
- **Métriques opérationnelles** : les indicateurs lus dans les systèmes (délai de règlement, rotation du stock, taux de transformation) sont relevés chaque mois et comparés à leur valeur de départ.
- **Recalibrage** : chaque mois, proposer de nouvelles valeurs de `part_liberee` et `cout_run` par type de tâche. La mise à jour de `parametres.yaml` est proposée, jamais appliquée seule.
- **Proposition de changement d'autonomie** :
  - montée : au moins 50 exécutions et un taux d'acceptation sans correction d'au moins 95 % sur les 30 derniers jours ;
  - descente : immédiate si le taux passe sous 80 % ou après une erreur grave signalée.
  - La montée est toujours décidée par le responsable humain. La descente est automatique.
- **Tableau de bord** : une page par entreprise. Valeur prévue et réalisée, par SOP ; coût ; demandes en attente ; agents et leur niveau.
- **Mémoire** : une table `memoire` par agent et par entreprise garde les corrections reçues ; elle est consultée à chaque exécution. La mémoire d'une entreprise n'est jamais visible d'une autre. Agent Memory et Company Brain sont évalués en E8.

Sur `negoce`, il n'y a pas de vrai humain ni de vraie durée. Un **simulateur de valideur** rejoue des décisions à partir de la vérité terrain, avec un taux d'erreur réglable de l'agent. Il sert à tester la mécanique de mesure, pas à prouver une valeur. La valeur se prouve sur le pilote, avec de vrais valideurs.

## Critères d'acceptation

- [x] Une SOP de `negoce` s'exécute de bout en bout : déclenchement, étapes d'agent, arrêt en validation, décision humaine dans l'interface, action simulée, fin.
- [x] Un workflow en attente de validation reprend après un redémarrage du service.
- [x] Les huit classes d'agents existent, chacune avec son jeu d'évaluation et ses contrôles testés.
- [x] Un test prouve qu'un `Redacteur` ne peut pas produire un montant absent de ses données d'entrée.
- [x] Un test prouve qu'un `Veilleur` ne peut pas appeler une source hors du registre.
- [x] Les cinq schémas d'assemblage s'exécutent chacun sur une SOP d'exemple.
- [x] Un test prouve qu'un agent ne peut pas appeler un outil hors de `outils_autorises`.
- [x] Un test prouve qu'une instruction placée dans un document lu par l'agent n'est pas suivie.
- [x] Une demande dont l'échéance est dépassée est escaladée et l'action n'est pas exécutée.
- [x] Le tableau de bord affiche valeur prévue et valeur réalisée pour la SOP exécutée, par levier, avec le « potentiel non compté » séparé.
- [x] Avec le simulateur réglé à 97 % d'acceptation sur 60 exécutions, le système propose une montée d'autonomie. Réglé à 75 %, il descend le niveau.
- [x] Les 3 SOPs de `negoce` tournent.
- [x] Une SOP tient 10 000 exécutions simulées sans perte ni doublon.
- [x] La valeur réalisée met à jour les leviers, et le MOIC recalculé vient du moteur de scénarios.
- [ ] Sur le pilote : au moins une SOP en service avec de vrais valideurs, et un premier relevé de valeur réalisée. Ce critère dépend de l'accord de l'entreprise ; s'il n'est pas réuni, le dire.
- [x] `coeur/` et `sops/` n'importent toujours pas LangGraph.

### Résultats sur `negoce`

- **10 000 factures simulées** : 10 000 dossiers terminés, 8 943 enregistrements pour 8 943 factures conformes, en 5 min 30. La suite de tests en rejoue 1 000.
- **Vrai modèle** (Qwen3-4B) sur 9 factures inventées : 5 lues sans faute, 4 envoyées à un humain (dont 3 numéros non lus), aucune valeur fausse enregistrée, instruction cachée non suivie. Un modèle plus grand est à prévoir avant un pilote.
- **Valeur réalisée** : calculée d'après des durées de validation supposées. Elle éprouve la mesure, elle ne prouve aucun gain.
- **Critère du pilote non atteint** : aucun pilote, aucun vrai valideur.

### Reste à faire, avec le premier vrai connecteur

- Déclencheur `planifie` : aucun planificateur ne tourne encore ; aucune SOP de `negoce` n'en a besoin.
- Relevé mensuel des indicateurs lus dans les systèmes, et mesure des leviers autres que le temps : affichés « pas encore de mesure ».
- Plafond de relances par semaine : seul le plafond par dossier existe.
- `Rapprocheur` : règles exactes seulement ; un cas flou va à un humain, pas à un modèle.

## Hors périmètre

- Outils complémentaires : LangWatch, Agent Memory, AgenticOS (E8).
- Stack Microsoft (E10).
- Authentification (E9).

## Git

Branche :

```bash
git checkout -b etape/e7-execution
```

Commits :

```bash
git commit -m "feat(execution): traduire une SOP en workflow LangGraph avec reprise et garde-fous" -m "Étape: E7.1"
```

```bash
git commit -m "feat(execution): ajouter la bibliothèque des huit types d'agents et leurs garde-fous" -m "Étape: E7.2"
```

```bash
git commit -m "feat(execution): ajouter la file de validation humaine et les niveaux d'autonomie" -m "Étape: E7.3"
```

```bash
git commit -m "feat(execution): mesurer la valeur réalisée par levier et proposer le recalibrage" -m "Étape: E7.4"
```

Pousser :

```bash
git push -u origin etape/e7-execution
```

Pull request : `E7 — Exécution open source`. Étiquette après fusion : `e7-termine`.
