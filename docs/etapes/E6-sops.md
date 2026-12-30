# E6 — SOPs

## Objectif

Écrire les procédures que les agents exécuteront. D'abord décrire le processus tel qu'il se fait aujourd'hui, puis écrire la SOP cible dans un format YAML neutre, lisible par un humain et exécutable par les deux stacks.

## Contexte à lire

- `docs/references/guide-pme.md` (règles de métier reprises, facture électronique)
- `CLAUDE.md`, règle d'architecture 6
- `docs/references/design-organisationnel.md`, section 6 (règles propres aux agents)
- Le livrable `scoring.md` de E5 : liste des SOPs candidates
- **`docs/references/agents.md`, sections 1 à 4** : les huit types d'agents, les schémas d'assemblage, le type par service, le format de fiche
- `docs/references/outils-et-licences.md` (Agency Agents)

## Prérequis

E5 terminée sur `negoce`.

## Le format SOP

Une SOP est un fichier YAML validé par un schéma Pydantic (`sops/schema.py`). Elle ne contient aucune référence à LangGraph ni à Power Automate.

```yaml
sop: relance-factures-impayees
version: 1
entreprise: negoce
processus: 9.2          # code APQC
capacite: encaisser-les-creances
responsable: role:comptable        # rôle humain qui répond de la SOP
assemblage: redaction-controlee    # un des cinq schémas de docs/references/agents.md
leviers: [temps-de-traitement, encaissement-plus-rapide, couverture-complete]
declencheur:
  type: planifie                   # planifie | evenement | manuel
  frequence: "chaque lundi 8h"
entrees:
  - nom: factures_echues
    source: outil:gestion-commerciale
    schema: {numero: str, client: str, montant: float, echeance: date}
etapes:
  - id: trier
    type: agent                    # agent | regle | humain | outil
    agent: relanceur
    type_agent: classeur           # un des huit types de docs/references/agents.md
    consigne: >
      Classe chaque facture selon le retard et l'historique du client.
    entree: factures_echues
    sortie: {facture: str, categorie: "simple | ferme | litige"}
    autonomie: 3                   # 0 à 3, voir ci-dessous
  - id: rediger
    type: agent
    agent: relanceur
    type_agent: redacteur
    consigne: >
      Rédige le message de relance adapté à la catégorie.
    condition: "categorie != 'litige'"
    sortie: {facture: str, message: str}
    autonomie: 1
    validation:
      par: role:comptable
      delai_max: "24h"
  - id: envoyer
    type: outil
    outil: messagerie
    action: envoyer
    condition: "validation.acceptee et categorie != 'litige'"   # reprend celle du texte
escalades:
  - si: "categorie == 'litige'"
    vers: role:dirigeant
    motif: "Litige client : décision commerciale"
  - si: "montant > 5000"
    vers: role:comptable
    motif: "Montant élevé"
outils_autorises: [gestion-commerciale, messagerie]
donnees_interdites: [salaires, donnees-personnelles-salaries]
mesures:
  - nom: taux_acceptation
    cible: 0.9
  - nom: delai_moyen_encaissement_jours
    cible: 45
valeur_prevue:
  taches: [tache:relancer-impayes]
  gain_net_an_eur: {bas: 0, central: 0, haut: 0}   # rempli par le modèle de valeur
```

### Niveaux d'autonomie

| Niveau | L'agent | L'humain |
|---|---|---|
| 0 | N'intervient pas | Fait tout |
| 1 | Propose | Valide avant toute action |
| 2 | Exécute | Valide les cas signalés et un échantillon |
| 3 | Exécute seul | Audite après coup |

Une étape nouvelle démarre au niveau 1 au plus si elle agit vers l'extérieur (envoi, paiement, engagement). Le passage au niveau supérieur se fait sur preuve mesurée (E7.4), jamais à l'écriture de la SOP.

### Contrôles du schéma

- La SOP a un responsable humain.
- Toute étape de type `agent` a une sortie typée et déclare un `type_agent` parmi les huit.
- Le niveau d'autonomie d'une étape ne dépasse pas le maximum de son type d'agent.
- Une étape `agent` de type rédacteur tournée vers l'extérieur est suivie d'un vérificateur ou d'une validation humaine.
- Toute étape qui agit vers l'extérieur a soit une validation, soit un niveau 3 justifié par une mesure.
- Au moins une règle d'escalade.
- Tout outil utilisé figure dans `outils_autorises` et existe dans l'ontologie.
- Les tâches de `valeur_prevue` existent et ont une voie de capture confirmée.
- Une SOP rattachée à une capacité différenciante n'a aucune étape de décision au niveau 3.

## Sous-étapes

### E6.1 — Schéma et validation

Dans `sops/`.

- `schema.py` : modèles Pydantic du format ci-dessus.
- `validation.py` : contrôles listés, avec des messages d'erreur qui disent quoi corriger.
- `conditions.py` : mini-langage des conditions (`si`, `condition`) limité à des comparaisons sur les champs. Pas d'exécution de code arbitraire.
- Table `sop` en base : contenu, version, statut (`brouillon`, `validee`, `en_service`, `retiree`). Chaque modification crée une version.
- Commande : `repreneuria sop valider <fichier>`.

### E6.2 — Processus actuel

Dans `sops/actuel.py`.

- Pour chaque SOP candidate de `scoring.md`, reconstituer le déroulé actuel à partir de l'ontologie : enchaînement des tâches, qui, avec quel outil, quelles données, où sont les ressaisies et les attentes.
- Sortie : une description en étapes, au même format que la SOP mais avec toutes les étapes de type `humain`. Elle sert de point de comparaison et de base à la SOP cible.
- Signaler les trous : étape dont personne n'a parlé, donnée dont l'origine est inconnue. Ces trous deviennent des questions pour un entretien complémentaire.

### E6.3 — SOP cible

Dans `sops/cible.py`.

- Le LLM transforme le processus actuel en SOP cible en appliquant les modes de E5.5 : les tâches en mode automatisé deviennent des étapes `agent`, les tâches augmentées deviennent `agent` suivie d'une validation `humain`, les autres restent `humain`.
- **Choix de l'assemblage** : pour chaque SOP, retenir un des cinq schémas de la référence (chaîne de traitement, tri puis orientation, rédaction contrôlée, veille puis déclenchement, suivi de dossier) et le type d'agent de chaque étape, d'après le tableau « type d'agent par service ».
- **Fiches d'agent** (`sops/agents/<nom>.yaml`) au format de la référence, section 3 : type, service, mission, ce qu'il peut et ne peut pas faire, ton, escalade, autonomie maximale, modèle, vérificateur associé. Partir de la fiche Agency Agents indiquée pour le service ; la réécrire en français et l'adapter au contexte français (plan comptable général, pas GAAP). Un agent peut servir plusieurs SOPs.
- **Leviers de valeur** : chaque SOP déclare les leviers qu'elle vise parmi les dix de la référence, section 5, avec la mesure associée.
- Chaque SOP générée passe la validation de E6.1 ; en cas d'échec, le LLM corrige avec le message d'erreur, 2 essais au plus.
- Le modèle de valeur remplit `valeur_prevue`, et chaque SOP référence les leviers du moteur de scénarios qu'elle alimente.
- **Revue humaine** : la SOP naît `brouillon`. L'interface de E4 gagne une page de revue des SOPs : lecture étape par étape, modification, passage à `validee`.
- Écrire d'abord les 3 SOPs les mieux classées. Ne pas en écrire plus avant d'avoir exécuté la première en E7.
- **Volumes** : chaque SOP indique son nombre d'exécutions attendu par an, lu dans les systèmes (E4.2). À cette taille, une SOP de saisie de commandes ou de factures se compte en dizaines de milliers d'exécutions : le coût par exécution et la charge de validation doivent être chiffrés avant mise en service.

**Essai Agency Agents** : le dépôt annonce plus de 230 agents, dont une trentaine utiles à la gestion d'une PME. Lire les fiches citées dans la référence, juger ce qui est réutilisable après adaptation, et noter le résultat. Si une fiche n'apporte rien, écrire la fiche à la main.

## Critères d'acceptation

- [x] `repreneuria sop valider` accepte l'exemple de cette fiche une fois complété et rejette, avec un message clair, une SOP sans responsable, sans escalade ou avec un outil non autorisé.
- [x] Chaque contrôle du schéma a un test qui le fait échouer.
- [x] Les 3 SOPs prioritaires de `negoce` existent en YAML dans `donnees_test/negoce/sops/`, avec leur processus actuel et leurs fiches d'agent.
- [x] Chaque SOP a une valeur prévue non nulle, calculée par le modèle de valeur.
- [x] Aucune étape tournée vers l'extérieur n'est au-dessus du niveau 1.
- [x] Chaque étape `agent` déclare son type ; chaque SOP déclare son schéma d'assemblage et ses leviers de valeur.
- [x] Chaque fiche d'agent est en français, au format de la référence, et cite sa fiche source ou « aucune ».
- [x] Aucun fichier sous `sops/` n'importe LangGraph ou un SDK Microsoft.

Écarts assumés avec la fiche :

- **La structure d'une SOP vient de règles**, pas d'un modèle : modes de E5, type d'agent, fréquence de chaque tâche. Une tâche rare devient une exception ; une tâche d'un autre rythme reste hors de la SOP.
- **Les consignes viennent de la bibliothèque** (`sops/bibliotheque.yaml`). Un modèle peut y ajouter une précision (`--avec-modele`), jamais les remplacer. Essai du 30 décembre 2026 avec Qwen3-4B : ses consignes citaient des noms de champs et oubliaient les règles de prudence.
- **Un écart entre deux sources revient toujours à un humain**, même quand E5 classe la tâche « assistée ».
- **La voix n'est pas prise en charge** : une tâche au téléphone reste humaine.

**Essai Agency Agents** (commit `fd23acf`, licence MIT) : cinq fiches lues. Repris et réécrits : contrôle des doublons, écart signalé sans être corrigé, aucune promesse, ne jamais écraser une donnée. Écartés : l'agent « Accounts Payable », qui paie seul, y compris en cryptomonnaies ; les personnages ; les repères comptables américains. Conclusion : utile comme liste de contrôle, pas comme fiche à traduire.

## Hors périmètre

- Exécution des SOPs (E7).
- Traduction vers Power Automate (E8).
- Les SOPs du pilote 2 : jalon J4.

## Git

Branche :

```bash
git checkout -b etape/e6-sops
```

Commits :

```bash
git commit -m "feat(sops): définir le format YAML des SOPs et ses contrôles" -m "Étape: E6.1"
```

```bash
git commit -m "feat(sops): reconstituer le processus actuel à partir de l'ontologie" -m "Étape: E6.2"
```

```bash
git commit -m "feat(sops): générer les SOPs cibles et les fiches d'agent" -m "Étape: E6.3"
```

```bash
git commit -m "data(sops): ajouter les trois SOPs prioritaires de l'entreprise de test" -m "Étape: E6.3"
```

Pousser :

```bash
git push -u origin etape/e6-sops
```

Pull request : `E6 — SOPs`. Étiquette après fusion : `e6-termine`.
