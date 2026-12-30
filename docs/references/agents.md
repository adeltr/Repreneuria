# Référence — les agents : types, services, économies

Ce document fonde E6.3 (fiches d'agent), E7.2 (bibliothèque d'agents) et E7.4 (mesure). Il répond à quatre questions : quels types d'agents existent, où ils agissent dans une PME de 100 à 250 salariés, quel type pour quel service, et comment ils produisent des économies et de l'efficacité.

Aucun pourcentage de gain n'est donné ici. Les gains se calculent par le modèle de valeur, tâche par tâche, et se vérifient par la mesure.

## 1. Les huit types d'agents

Un type se définit par la nature du travail, pas par le métier. Un même type sert plusieurs services. Chaque étape `agent` d'une SOP déclare son type.

| Type | Ce qu'il fait | Entrée → sortie | Modèle | Autonomie maximale |
|---|---|---|---|---|
| **Extracteur** | Lit un document et en tire des données structurées | Facture, bon de commande, courriel → champs typés | LLM à sortie typée ; petit modèle si retenu en E8 | 3 |
| **Classeur** | Trie, catégorise, oriente vers la bonne suite | Demande entrante → catégorie, priorité, destinataire | LLM à sortie typée ; petit modèle si retenu en E8 | 3 |
| **Rapprocheur** | Compare deux sources et signale les écarts | Facture et commande, relevé et écritures → concordances et écarts | Règles d'abord, LLM pour les cas flous | 2 pour les écarts, 3 pour les concordances exactes |
| **Rédacteur** | Produit un texte destiné à quelqu'un | Données et contexte → devis, relance, réponse, compte rendu | LLM | 1 vers l'extérieur, 2 en interne |
| **Analyste** | Calcule, synthétise, alerte | Données de gestion → tableau, synthèse, alerte chiffrée | Code pour les calculs, LLM pour la synthèse | 3 pour informer ; ne décide jamais |
| **Veilleur** | Surveille des sources externes et signale un changement | API publiques, registres → alerte datée et sourcée | Règles et petit modèle | 3 |
| **Coordinateur** | Suit un dossier, relance, passe la main au bon moment | État d'un dossier → relance, rappel, transfert | Règles, LLM pour rédiger la relance | 2 en interne, 1 vers l'extérieur |
| **Vérificateur** | Contrôle la sortie d'un autre agent avant qu'elle parte | Sortie d'agent et règles → conforme ou non, avec motif | Petit modèle ou second LLM | Sans objet : il réduit le besoin de validation humaine |

### Ce qui n'est pas un agent

- **L'action dans un outil** (créer une commande, envoyer un courriel, passer une écriture) est faite par un connecteur, étape de type `outil`. L'agent prépare ; le connecteur agit, après contrôle du niveau d'autonomie.
- **L'enchaînement des étapes** est fait par le workflow, pas par un agent chef d'orchestre. Agency Agents propose un « Agents Orchestrator » : on ne le reprend pas. Un ordre fixé dans la SOP est plus fiable et se laisse auditer.
- **La décision** sur une capacité différenciante reste humaine.

### Règles par type

| Type | Risque principal | Parade imposée |
|---|---|---|
| Extracteur | Champ mal lu, montant faux | Contrôles de cohérence par code (totaux, TVA, dates) ; échantillon vérifié |
| Classeur | Mauvaise orientation d'une demande urgente | Catégorie « incertain » obligatoire, envoyée à un humain |
| Rapprocheur | Écart masqué | Les écarts ne sont jamais résolus seuls au-delà d'un seuil en euros |
| Rédacteur | Engagement non voulu, ton inadapté, fait inventé | Tout chiffre du texte vient des données d'entrée ; validation humaine vers l'extérieur |
| Analyste | Chiffre faux présenté avec assurance | Les calculs sont faits par du code ; le LLM ne fait que commenter |
| Veilleur | Fausse alerte, source non fiable | Chaque alerte cite sa source et sa date ; sources inscrites au registre |
| Coordinateur | Relances excessives | Calendrier et plafond de relances par dossier, appliqués par le code ; un litige ou un avoir attendu les arrête (`guide-pme.md`) |
| Vérificateur | Complaisance envers l'agent contrôlé | Modèle ou consigne différents de ceux de l'agent contrôlé |

## 2. Les schémas d'assemblage

Les agents ne discutent pas librement. Ils s'assemblent selon cinq schémas, tous exprimables dans le format SOP.

| Schéma | Enchaînement | Exemple |
|---|---|---|
| **Chaîne de traitement** | Extracteur → Rapprocheur → action | Facture fournisseur : lecture, rapprochement avec la commande, mise en paiement |
| **Tri puis orientation** | Classeur → SOP ou humain selon la catégorie | Boîte de réception commerciale |
| **Rédaction contrôlée** | Rédacteur → Vérificateur → humain si besoin → envoi | Devis, relance client |
| **Veille puis déclenchement** | Veilleur → événement → autre SOP | Un client entre en procédure collective : blocage des livraisons à crédit |
| **Suivi de dossier** | Coordinateur sur toute la durée, qui appelle les autres | Sinistre en cours, renouvellement de contrat |

Deux agents communiquent par l'état du workflow : la sortie typée de l'un est l'entrée de l'autre. Deux SOPs communiquent par événement.

## 3. Où les agents agissent : type d'agent par service

Pour chaque service d'une PME : les tâches visées, les types d'agents, la fiche Agency Agents qui sert de point de départ, et le niveau d'autonomie de départ.

| Service | Tâches visées | Types d'agents | Fiche Agency Agents de départ | Autonomie de départ |
|---|---|---|---|---|
| **Prospection** | Repérer des prospects, préparer un premier message | Veilleur, Rédacteur | Outbound Strategist, Sales Outreach | 1 |
| **Devis et offres** | Lire la demande, chiffrer selon le tarif, rédiger le devis, relancer | Extracteur, Rédacteur, Vérificateur, Coordinateur | Proposal Strategist, Pricing Analyst | 1 |
| **Administration des ventes** | Saisir les commandes reçues, contrôler prix et stock, confirmer | Extracteur, Rapprocheur, Rédacteur | Sales Data Extraction Agent, Data Consolidation Agent | 2 |
| **Suivi des comptes clients** | Détecter les clients qui commandent moins, préparer les rendez-vous | Analyste, Rédacteur | Account Strategist, Customer Success Manager, Pipeline Analyst | 3 pour l'alerte, 1 pour le contact |
| **Achats et approvisionnement** | Proposer les réapprovisionnements, comparer les offres, relancer les fournisseurs | Analyste, Rapprocheur, Coordinateur | Supply Chain Strategist | 1 pour commander, 3 pour proposer |
| **Service client** | Trier les demandes, répondre aux questions courantes, suivre les réclamations | Classeur, Rédacteur, Coordinateur | Support Responder, Customer Service | 2 pour les réponses types, 1 sinon |
| **Comptabilité fournisseurs** | Lire les factures, rapprocher avec commande et réception, préparer le paiement | Extracteur, Rapprocheur | Accounts Payable Agent, Bookkeeper & Controller | 2 ; le paiement reste validé |
| **Comptabilité clients et recouvrement** | Émettre les factures, relancer les impayés, lettrer les règlements | Rapprocheur, Rédacteur, Coordinateur | Bookkeeper & Controller, Finance Tracker | 1 pour la relance, 3 pour le lettrage exact |
| **Trésorerie et pilotage** | Prévision de trésorerie, tableau de bord mensuel, écarts au budget | Analyste | Financial Analyst, FP&A Analyst, Analytics Reporter | 3 pour informer |
| **Ressources humaines** | Dossier d'arrivée, réponses aux questions courantes, tri de candidatures | Coordinateur, Rédacteur, Classeur | HR Onboarding, Recruitment Specialist | 1 |
| **Conformité** | Vérifier un dossier contre une liste d'exigences, suivre les échéances | Vérificateur, Veilleur, Coordinateur | Legal Compliance Checker, Data Privacy Officer | 3 pour signaler ; jamais pour attester |
| **Direction** | Synthèse hebdomadaire, comptes rendus de réunion, veille du marché | Analyste, Rédacteur, Veilleur | Executive Summary Generator, Meeting Notes Specialist, Chief of Staff | 3 pour informer |

### Limites des fiches Agency Agents

- Le dépôt annonce plus de 230 agents. La plupart visent le développement logiciel, le marketing ou le jeu vidéo. Une trentaine concernent la gestion d'une entreprise.
- Les fiches sont en anglais et pensées pour un contexte américain : la fiche comptable cite les normes GAAP, pas le plan comptable général. **Chaque fiche reprise est réécrite en français et adaptée**, puis relue par un humain qui connaît le métier.
- Une fiche d'origine décrit une personnalité et une méthode. Elle ne fixe ni outils autorisés, ni escalade, ni sortie typée : ces éléments viennent de la SOP.
- Le tri de candidatures et tout traitement de données de salariés demandent une vérification juridique avant mise en service.

### Format d'une fiche d'agent Repreneuria

```yaml
agent: relanceur
type: redacteur                 # un des huit types
service: comptabilite-clients
mission: >
  Rédiger des relances de paiement adaptées au retard et à l'historique du client.
fiche_source: agency-agents/support/support-finance-tracker.md   # ou "aucune"
peut:
  - lire les factures échues et l'historique de paiement
  - rédiger un message de relance
ne_peut_pas:
  - accorder un délai ou une remise
  - menacer d'une action en justice
  - citer un montant absent des données d'entrée
ton: courtois, direct, sans formule menaçante
escalade:
  - litige déclaré par le client
  - client classé stratégique
autonomie_max: 1
modele: llm                     # petit | llm
verificateur: controle-relance  # agent vérificateur associé, ou "aucun"
```

## 4. Exemples par secteur

Trois illustrations. Seul le premier secteur a une extension et une entreprise de test ; les deux autres montrent comment les mêmes types d'agents se réassemblent ailleurs. Le scoring de E5.5 décide de la liste réelle pour chaque entreprise.

### Distribution entre professionnels

| SOP | Assemblage | Ce que ça change |
|---|---|---|
| Saisie des commandes reçues par courriel | Extracteur → Rapprocheur (prix, stock) → création de commande | Plus de ressaisie ; les écarts de prix sont vus avant la livraison |
| Devis | Extracteur → Rédacteur → Vérificateur → validation → envoi → Coordinateur (relance) | Délai de réponse réduit ; tous les devis sont relancés |
| Réapprovisionnement | Analyste (seuils, saisonnalité) → proposition de commande → validation | Moins de ruptures et de surstock |
| Relance des impayés | Rapprocheur → Rédacteur → validation → envoi | Encaissement plus rapide |

### Maintenance réglementaire

| SOP | Assemblage | Ce que ça change |
|---|---|---|
| Planification des visites | Analyste (échéances, zones) → proposition de tournées → validation | Moins de trajets, aucune échéance réglementaire oubliée |
| Rapport d'intervention | Extracteur (notes du technicien) → Rédacteur → Vérificateur (mentions obligatoires) | Le technicien ne rédige plus ; la facturation part le jour même |
| Renouvellement des contrats | Veilleur (échéances) → Rédacteur → validation → Coordinateur | Aucun contrat ne se termine sans relance |

Le travail de terrain reste humain : la part automatisable est faible, ce que le scoring doit montrer.

### Courtage en assurances

| SOP | Assemblage | Ce que ça change |
|---|---|---|
| Constitution du dossier client | Extracteur (pièces) → Vérificateur (pièces manquantes) → Coordinateur (relance du client) | Dossiers complets plus vite |
| Comparaison d'offres | Extracteur (conditions des assureurs) → Analyste (tableau comparatif) → courtier | Le courtier garde le conseil ; la préparation est faite |
| Suivi des sinistres | Coordinateur → Rédacteur (points d'étape) → validation | Le client est tenu informé sans charge pour le courtier |
| Échéances et renouvellements | Veilleur → Rédacteur → validation | Moins de résiliations par oubli |

Le conseil au client est une capacité différenciante et une obligation réglementaire : l'agent prépare, le courtier conseille et signe.

## 5. Comment les agents créent de la valeur

Dix leviers, en trois familles. Chaque levier a une mesure et une ligne des comptes. Les formules sont dans `docs/references/modele-de-valeur.md`, section 9. Chacun devient un levier du moteur de scénarios, selon la table de `docs/references/reprise-valuecreation.md`, section 5.

À 100 à 250 salariés, deux choses changent par rapport à une petite structure : les volumes (des dizaines de milliers de commandes ou de factures par an) rendent le gain par exécution significatif, et le renouvellement naturel des effectifs rend crédible la voie de capture « départ non remplacé ».

### Baisser les coûts

| Levier | Mécanisme | Types d'agents | Mesure | Où ça se voit |
|---|---|---|---|---|
| **Temps de traitement** | La tâche prend moins de temps humain | Tous | Temps humain par dossier, avant et après | Charges de personnel (641, 645), selon la voie de capture |
| **Sous-traitance évitée** | Un travail acheté à l'extérieur est repris en interne par un agent | Extracteur, Rapprocheur, Classeur | Factures de sous-traitance | Services extérieurs (611, 622) |
| **Erreurs et reprises** | Moins d'avoirs, de retours, de ressaisies | Rapprocheur, Vérificateur | Nombre d'avoirs, de litiges, de retours | Chiffre d'affaires net, transport, temps de reprise |
| **Pénalités et escomptes** | Paiements à l'heure, escomptes fournisseurs obtenus | Coordinateur, Rapprocheur | Pénalités payées, escomptes obtenus | Charges et produits financiers |

### Libérer de la trésorerie

| Levier | Mécanisme | Types d'agents | Mesure | Où ça se voit |
|---|---|---|---|---|
| **Encaissement plus rapide** | Facturation le jour même, relances systématiques | Rédacteur, Coordinateur | Délai moyen de règlement des clients | Créances clients (bilan), dette nette |
| **Stock ajusté** | Réapprovisionnement calculé, pas estimé | Analyste | Rotation du stock, ruptures | Stocks (bilan), dette nette |

Ces deux leviers n'augmentent pas l'EBITDA. Ils réduisent la dette nette, donc ils comptent dans le MOIC par une autre ligne.

### Gagner en efficacité et en chiffre d'affaires

| Levier | Mécanisme | Types d'agents | Mesure | Où ça se voit |
|---|---|---|---|---|
| **Délai de réponse** | Un devis part en une heure au lieu de deux jours | Extracteur, Rédacteur | Délai de réponse, taux de transformation des devis | Chiffre d'affaires |
| **Couverture complète** | Tous les devis, impayés et renouvellements sont relancés, pas seulement ceux qu'on a le temps de traiter | Coordinateur, Veilleur | Part des dossiers relancés | Chiffre d'affaires, créances |
| **Croissance sans embauche** | Le volume augmente sans recruter en administratif | Tous | Dossiers traités par personne | Charges de personnel rapportées au chiffre d'affaires |
| **Moindre dépendance aux personnes clés** | Le savoir est dans les SOPs, les tâches tenues par une seule personne sont reprises | Tous, par les SOPs | Score de dépendance, part des tâches à personne unique | Risque de la reprise : réduit la perte attendue au départ du cédant |

### Ce qui est compté, et quand

| Famille | Dans le scénario central | Condition |
|---|---|---|
| Temps de traitement, sous-traitance évitée | Oui | Voie de capture confirmée par un humain |
| Erreurs, pénalités, escomptes | Oui, si l'historique chiffré existe | Montants passés lus dans les comptes ou la base de gestion |
| Trésorerie | Oui, sur la dette nette | Délais et stocks actuels mesurés |
| Délai de réponse, couverture | Non : affichés à part comme « potentiel non compté » | Passent dans le central après mesure réelle (E7.4) |
| Croissance sans embauche | Seulement si un plan de croissance chiffré existe | — |
| Dépendance aux personnes clés | Oui, par la baisse de `perte_dependance` | Tâches à personne unique effectivement reprises par une SOP en service |

Les leviers de chiffre d'affaires sont les plus séduisants et les moins certains. Les tenir hors du scénario central évite de fonder un prix d'achat sur eux.

## 6. Ce que coûte un agent

La valeur nette retire trois coûts, mesurés par exécution.

| Coût | Dépend de | Comment le réduire |
|---|---|---|
| Modèles | Type d'agent, taille du modèle, longueur des documents, volume | Règles et code avant tout modèle ; petit modèle pour l'Extracteur et le Classeur s'il est retenu en E8 |
| Supervision humaine | Niveau d'autonomie, taux de correction | Vérificateur avant l'humain ; montée d'autonomie sur preuve |
| Mise en place et entretien | Nombre de SOPs, stabilité des outils connectés | Réutiliser les agents entre SOPs ; commencer par 3 SOPs sur un ou deux services |

Une SOP dont le coût de supervision dépasse le temps économisé a une valeur négative. La mesure la signale, et elle est retirée ou revue.

## 7. Utilisation des API publiques par les agents

Les Veilleurs et certains Vérificateurs s'appuient sur les sources du registre décrit dans `docs/references/intelligence-externe.md`. Exemples :

| Agent | Source | Usage |
|---|---|---|
| Veilleur de solvabilité | Annonces légales | Alerte quand un client ou un fournisseur entre en procédure collective |
| Vérificateur de tiers | Répertoire des entreprises, validation de TVA | Contrôle d'un nouveau client ou fournisseur avant création |
| Vérificateur d'adresse | Base adresse nationale | Adresse de livraison valide avant expédition |
| Analyste de tournées | Géocodage, jours fériés | Regroupement des visites par zone |
| Veilleur de marché | Marchés publics, offres d'emploi | Appels d'offres à étudier, signaux sur les concurrents |

Règle : aucune donnée personnelle ni donnée confidentielle de l'entreprise n'est envoyée à une API tierce non inscrite au registre.
