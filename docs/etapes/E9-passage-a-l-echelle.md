# E9 — Passage à l'échelle

## Objectif

Ouvrir l'outil à d'autres repreneurs : comptes utilisateurs, cloisonnement entre clients, rôles, et un déploiement reproductible.

## Contexte à lire

- `CLAUDE.md`, règle d'architecture 2
- `docs/etapes/E1-coeur-commun.md`, section E1.3 (cloisonnement par `entreprise_id`)

## Prérequis

E7 terminée. E8 et E10 ne sont pas nécessaires.

## Modèle d'accès

```
organisation (un repreneur ou un fonds)
  └─ utilisateurs
  └─ entreprises (cibles et sociétés rachetées)
        └─ membres avec un rôle
```

| Rôle | Peut |
|---|---|
| Propriétaire | Tout, y compris inviter et supprimer |
| Analyste | Lancer screening et design, valider des faits |
| Valideur | Traiter les demandes de validation qui lui sont adressées |
| Lecteur | Consulter rapports et tableau de bord |

Un salarié d'une PME est typiquement « valideur » sur sa seule entreprise, pour les demandes adressées à son rôle. Un responsable d'unité peut être « analyste » sur son périmètre : prévoir des droits limités à une unité.

## Sous-étapes

### E9.1 — Authentification

Dans `echelle/auth/`.

- Protocole OpenID Connect. L'application ne stocke aucun mot de passe.
- Service d'identité : Keycloak (Apache 2.0). ZeroAuthy est évalué en E8.
- Prévoir la connexion par l'annuaire de l'entreprise (Microsoft Entra ID ou autre fournisseur OpenID Connect) : à 100 à 250 salariés, les valideurs se connectent avec leur compte d'entreprise.
- Sessions par jeton, durée limitée, renouvellement.
- Toutes les routes de l'API exigent une identité, sauf la page de connexion et le contrôle de santé.

### E9.2 — Cloisonnement et rôles

Dans `echelle/acces/`.

- Tables `organisation`, `utilisateur`, `membre` (utilisateur, entreprise, rôle). Ajouter `organisation_id` à `entreprise`.
- Chaque requête passe par un contexte d'accès : l'`entreprise_id` vient de la session vérifiée, jamais d'un paramètre fourni par le client.
- **Seconde barrière en base** : sécurité au niveau des lignes de PostgreSQL sur toutes les tables portant `entreprise_id`. Une erreur dans le code applicatif ne suffit alors pas à exposer les données d'un autre client.
- Contrôle du rôle sur chaque action.
- Le journal de validation enregistre désormais l'utilisateur réel.
- Les éléments propres à une entreprise restent cloisonnés : mémoire des agents, traces, fichiers, dossier de pilote.
- Les tables de référence (ROME, O\*NET, APQC, paramètres par défaut du modèle de valeur) restent communes. Les paramètres recalibrés par la mesure sont propres à chaque organisation.

### E9.3 — Déploiement et exploitation

- Image de conteneur de l'application ; `docker-compose` de production avec PostgreSQL, l'application, le service d'authentification et le service de modèles.
- Chiffrement des connexions ; secrets fournis par l'environnement.
- Sauvegarde quotidienne de la base et procédure de restauration **testée**.
- Journal d'accès : qui a consulté ou modifié quoi.
- Suppression d'une entreprise : efface toutes ses données, y compris fichiers, traces et mémoire.
- Limites par organisation : nombre d'exécutions et budget de modèles, pour qu'un client ne consomme pas la capacité des autres.
- Document `docs/exploitation.md` : installer, mettre à jour, sauvegarder, restaurer, supprimer un client.

### E9.4 — Revue de sécurité et de conformité

- Revue de sécurité du code : contrôle d'accès, injection, fuite entre clients, gestion des secrets.
- Tests d'intrusion de base sur le cloisonnement : un utilisateur de l'organisation A tente d'atteindre chaque route avec un identifiant de l'organisation B.
- Lister les traitements de données personnelles (salariés des PME) : finalité, durée de conservation, sous-traitants, lieu d'hébergement. **Ce registre est à faire valider par un juriste avant d'accueillir un premier client** ; cette étape le prépare, elle ne le valide pas.

## Critères d'acceptation

- [x] Deux utilisateurs de deux organisations se connectent ; chacun ne voit que ses entreprises.
- [x] Un test automatisé parcourt toutes les routes et vérifie qu'aucune ne renvoie de données d'une autre organisation.
- [x] La sécurité au niveau des lignes bloque une requête SQL directe sans contexte d'entreprise.
- [x] Un valideur ne peut pas lancer un screening ; un lecteur ne peut rien modifier.
- [x] Une sauvegarde est restaurée avec succès sur une base vide.
- [x] La suppression d'une entreprise ne laisse aucune ligne ni aucun fichier.
- [x] `docs/exploitation.md` permet à quelqu'un d'autre d'installer le système.
- [x] Le registre des traitements existe et porte la mention « à valider par un juriste ».

Précisions :

- La connexion a été essayée avec un vrai Keycloak, dans un navigateur, sur la pile de production montée en local.
- `docs/exploitation.md` a été suivi par son auteur, pas encore par quelqu'un d'autre.
- Non essayés : annuaire Microsoft Entra ID, certificats publics, service de modèle sur carte graphique.
- Les paramètres recalibrés propres à une organisation ne sont pas stockés : E7 les propose, personne ne les applique encore.

## Hors périmètre

- Facturation et abonnements.
- Application mobile.
- Certification de sécurité.

## Git

Branche :

```bash
git checkout -b etape/e9-echelle
```

Commits :

```bash
git commit -m "feat(echelle): ajouter l'authentification OpenID Connect" -m "Étape: E9.1"
```

```bash
git commit -m "feat(echelle): cloisonner par organisation avec rôles et sécurité au niveau des lignes" -m "Étape: E9.2"
```

```bash
git commit -m "chore(echelle): ajouter le déploiement, les sauvegardes et la suppression d'un client" -m "Étape: E9.3"
```

```bash
git commit -m "docs(echelle): ajouter la revue de sécurité et le registre des traitements" -m "Étape: E9.4"
```

Pousser :

```bash
git push -u origin etape/e9-echelle
```

Pull request : `E9 — Passage à l'échelle`. Étiquette après fusion : `e9-termine`.
