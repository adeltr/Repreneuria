# Registre des traitements de données personnelles

> **Projet, à valider par un juriste.** Ce document prépare la discussion ; il ne vaut pas avis juridique. Aucun client réel ne doit être accueilli avant cette validation.

| Traitement | Personnes | Données | Finalité | Conservation prévue | Où |
|---|---|---|---|---|---|
| Export de paie | Salariés de la PME | Emploi, unité, coût. Nom remplacé par un pseudonyme à l'import | Coût et effectif par rôle | Jusqu'à la suppression de l'entreprise | Base ; fichier d'origine dans `pilotes/` |
| Table des pseudonymes | Salariés | Nom et pseudonyme, chiffrés | Retrouver une personne si besoin | Idem | Fichier chiffré, clé dans `.env` |
| Entretiens et questionnaire | Salariés interrogés | Propos sur le travail, temps passé. Noms masqués | Décrire l'organisation | Idem | Base |
| Documents internes | Salariés, clients, fournisseurs cités | Textes, noms masqués | Décrire l'organisation | Idem | Base |
| Dossiers traités par les agents | Clients, fournisseurs | Factures, commandes, messages, **noms non masqués** | Exécuter les SOPs | À fixer | Base |
| Comptes d'accès | Utilisateurs | Nom, courriel, rôle | Se connecter | Tant que l'accès existe | Base, Keycloak |
| Journal d'accès | Utilisateurs | Courriel, page, date | Sécurité | **À fixer** : aucune purge automatique aujourd'hui | Base |
| Screening | Dirigeants | Aucun nom enregistré | Évaluer une cible | — | — |

## Sous-traitants et lieu

- Hébergeur : à choisir, dans l'Union européenne.
- Modèle de langage : sur le même serveur par défaut. Un modèle servi par un tiers ferait de lui un sous-traitant.
- Aucune donnée personnelle ne part vers les sources publiques du registre.

## Questions pour le juriste

1. Qui est responsable de traitement : la PME, le repreneur, ou les deux ?
2. Faut-il une analyse d'impact ? L'outil évalue des postes et peut toucher à l'organisation du travail.
3. Quand et comment informer les salariés, et consulter le comité social et économique ?
4. Un rôle tenu par une seule personne reste identifiable, malgré le pseudonyme. Faut-il masquer son coût ?
5. Quelles durées de conservation, notamment pour le journal d'accès et les dossiers des agents ?
6. Les agents entrent-ils dans une catégorie à obligations du règlement européen sur l'IA ?
7. Quelles clauses dans le contrat avec la PME, et l'effacement dans les sauvegardes suffit-il après 30 jours ?
