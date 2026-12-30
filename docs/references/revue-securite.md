# Revue de sécurité — 30 décembre 2026

Faite par l'auteur du code, avec des tests. Elle ne remplace pas un audit externe, à prévoir avant un premier client payant.

## Barrières

1. **Identité** : OpenID Connect, code avec PKCE. Jeton contrôlé : signature, algorithme, émetteur, destinataire, échéance, usage unique.
2. **Droit** : chaque page exige un droit (`echelle/acces/droits.py`). Une page sans ligne est refusée à tous.
3. **Entreprise** : prise dans la session du serveur, jamais dans l'adresse ni dans un formulaire.
4. **Base** : PostgreSQL filtre chaque ligne (sécurité au niveau des lignes). Le compte de l'application n'a aucun droit propre ; il prend un rôle limité à une entreprise, le temps d'une transaction.

## Ce qui est testé

| Attaque | Résultat | Test |
|---|---|---|
| Un client appelle toutes les pages avec les identifiants d'un autre, sous les quatre rôles | Rien ne fuit, rien n'est modifié | `test_cloisonnement.py` |
| Requête SQL sans filtre, sans contexte, ou écrivant chez un autre | Aucune ligne, ou refus | `test_barriere_base.py` |
| Nouvelle table sans règle de cloisonnement | Le test échoue | idem |
| Jeton d'une autre application, expiré, rejoué, non signé, signé d'une autre clé ou avec la clé publique | Refusé | `test_connexion.py` |
| Courriel non vérifié, ou compte non invité | Refusé | idem |
| Formulaire envoyé depuis un autre site | Refusé | idem |
| Nom d'auteur inventé dans un formulaire | Ignoré : le nom vient de la connexion | `test_cloisonnement.py` |
| Balise dans un rapport | Affichée, pas exécutée | idem |

## Défauts trouvés et corrigés pendant E9

- Le compte de l'application avait perdu l'accès à la base (trouvé en montant la pile complète).
- La version de Keycloak prévue avait deux ans de retard.
- La fonction de consommation acceptait des tables temporaires : `search_path` fermé.

## Risques acceptés, à traiter ensuite

| Risque | Suite proposée |
|---|---|
| Pas de limite de débit sur la page de connexion | Keycloak bloque les essais répétés de mot de passe ; ajouter une limite dans Caddy |
| Deux onglets partagent la même entreprise : un ajout peut tomber dans la mauvaise | Afficher le nom en tête, déjà fait ; à revoir si l'usage le demande |
| Un compte désactivé dans Keycloak garde sa session jusqu'à 12 heures | Retirer aussi l'accès dans l'application |
| Sauvegardes non chiffrées | À chiffrer lors de la copie hors du serveur |
| La ligne de commande passe outre le cloisonnement | Réservée à l'administrateur du serveur |
| Images désignées par version, pas par empreinte | À figer avant un premier client |
