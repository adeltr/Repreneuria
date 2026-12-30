# Ce que nous reprenons du guide « Intégrer Claude dans sa PME »

Source : Grégory Hissiger, Balt, novembre 2026, 43 pages, fourni par le porteur du projet. Le guide apprend à une équipe de 5 à 50 personnes à se servir de Claude à la main, et présente un produit payant, Balt. Notre cible est plus grande et notre système exécute des procédures. **Nous en reprenons des règles de métier et une partie des prompts, réécrits.** L'auteur offre ses prompts à la copie, mais le guide ne donne pas de licence de republication : ce dépôt étant public, les textes d'origine n'y sont pas recopiés.

## Repris

| Idée du guide | Ce que nous en faisons | Où |
|---|---|---|
| Relancer un devis à J+3, J+10 et J+21 | Calendrier appliqué par le code | `execution/agents/relances.py`, E7.2 |
| Relancer un impayé à J+1, J+15, puis mettre en demeure à J+30 | Les deux premières relances sont préparées par l'agent. La mise en demeure va toujours à un humain | idem |
| Avant une relance ferme : facture reçue, aucun avoir attendu ; passer la main en cas de contestation ou de procédure collective | Chacun de ces cas arrête les relances | idem, et règles de `sops/bibliotheque.yaml` |
| Trésorerie sur 8 semaines, avec un seuil d'alerte | Additions faites par le code ; l'alerte ne dépend pas du modèle. Un encaissement en retard n'est pas compté | `execution/agents/tresorerie.py` |
| Un prix absent de la grille s'écrit « à chiffrer » | Interdit ajouté à l'administration des ventes | `sops/bibliotheque.yaml`, E6 |
| Prompts prêts à l'emploi | 14 textes, adaptés aux tâches sans SOP | `docs/modeles/prompts-pme.md` |
| Charte d'une page pour l'équipe | Modèle réécrit pour des agents | `docs/modeles/charte-agents.md` |
| Commencer par deux ou trois volontaires, sur une tâche à eux, 30 minutes à deux | Mode de déploiement conseillé chez un pilote | ci-dessous |

Les délais des séquences sont des valeurs de départ, sans preuve chiffrée dans le guide. Le responsable de la SOP les ajuste.

## Déjà fait autrement, et gardé

| Idée du guide | Notre version |
|---|---|
| Noter chaque tâche de 1 à 3 sur quatre critères | Le scoring d'E5 chiffre chaque tâche en euros, avec son risque |
| Temps gagné = fois × (avant − après), relecture comprise | Même calcul en E7.4, sur le temps mesuré à l'écran |
| Coût d'une heure : brut × 1,45 ÷ 1 607 | Coût chargé réel, tiré de la paie |
| Rien ne part sans relecture ; aucun chiffre inventé | Imposé par le moteur, pas par une consigne |
| Garder, corriger ou arrêter chaque tâche chaque mois | Montée et descente d'autonomie, sur preuve |

## Écarté

- **Balt** : service payant concurrent, sans intérêt pour nous.
- **Brancher Claude directement sur la messagerie et la comptabilité** : notre système passe par une interface de modèle interchangeable et des connecteurs contrôlés.
- **Prospection à froid, tri de boîte mail, comptes rendus de réunion** : hors des procédures retenues aujourd'hui. À reprendre si le scoring d'un pilote les fait sortir.
- **Le module de pénalités de retard** : le taux légal change chaque semestre. À faire avec une source officielle admise au registre.

## La facture électronique

Toutes les entreprises doivent pouvoir recevoir des factures électroniques depuis le 1er septembre 2026 ; les PME doivent en émettre au 1er septembre 2027 ([DGFiP](https://www.impots.gouv.fr/professionnel/questions/partir-de-quand-suis-je-concerne-par-la-reforme-de-la-facturation)). Les données arrivent alors déjà structurées.

**Corrigé le 30 décembre 2026.** Une partie de la saisie disparaît sans nos agents : elle n'est plus comptée dans leur gain. La règle est dans `coeur/valeur/parametres.yaml`, section `evolutions`.

| Sur `negoce`, par an | Avant | Après |
|---|---|---|
| « Payer les fournisseurs », central | 41 k€ | 25 k€ (de 15 à 39) |
| Toutes les tâches, central | 217 k€ | 201 k€ |
| MOIC central | 1,87x | 1,85x |

- **La part de 70 % (de 40 à 90 %) est une hypothèse**, posée sans mesure. Restent à saisir les fournisseurs étrangers, les reçus, et le choix du compte et du service.
- « Payer les fournisseurs » passe du deuxième au cinquième rang. « Encaisser et relancer » entre dans les trois premières SOPs.
- « Émettre les factures » n'est pas touché : le logiciel les produit déjà, seul le canal change. À vérifier chez un pilote.
- L'estimation d'avant rachat, faite par métier, n'applique pas cette règle : elle ne distingue pas les tâches.
- Reste à faire : lire directement ces factures structurées, sans passer par l'extracteur.

À demander au premier pilote : sa plateforme agréée et la part de factures déjà reçues sous cette forme.

## Déployer chez un pilote

1. **Un référent**, qui répond aux questions et relit la charte.
2. **Deux ou trois volontaires**, chacun sur une SOP qui le concerne, en binôme au départ.
3. **Le reste du service**, une fois le gain visible sur ces premières tâches.

Un point chaque semaine pendant le premier mois : ce qui tourne, ce qui coince, ce qu'on arrête. Avant tout cela, l'information des salariés et la consultation éventuelle du comité social et économique (`docs/references/registre-traitements.md`).
