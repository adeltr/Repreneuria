---
name: etape
description: Réalise une étape de développement de Repreneuria à partir de sa fiche dans docs/etapes/. À utiliser quand l'utilisateur tape /etape suivi d'un code d'étape (E0 à E10) ou de sous-étape (par exemple E5.2), ou demande de « faire l'étape E3 ».
---

# Réaliser une étape de Repreneuria

L'argument est un code d'étape (`E3`) ou de sous-étape (`E5.2`). Sans argument, lire le tableau « Avancement » de `docs/GIT.md` et proposer la première étape « À faire » dont les prérequis sont terminés.

## Déroulé

1. **Charger le contexte.** Lire `CLAUDE.md`, puis la fiche `docs/etapes/E<n>-*.md` en entier, puis chaque document cité dans sa section « Contexte à lire ». Ne rien coder avant.

2. **Vérifier les prérequis.** Contrôler dans `docs/GIT.md` que les étapes requises sont terminées, et que leurs tests passent. Si un prérequis manque, s'arrêter et le dire.

3. **Annoncer le plan.** Lister les sous-étapes à réaliser et les fichiers à créer, en quelques lignes. Si l'argument est une sous-étape, se limiter à elle.

4. **Préparer la branche** selon `docs/GIT.md`. Si la session impose déjà une branche, la garder.

5. **Réaliser chaque sous-étape, une à la fois** :
   - écrire le code et ses tests ;
   - n'ajouter aucun outil complémentaire hors de l'étape E8 ; en E8, suivre le protocole de comparaison et consigner le résultat dans `docs/references/outils-et-licences.md` ;
   - lancer les vérifications : `uv run ruff check . && uv run ruff format --check . && uv run mypy src/repreneuria/coeur && uv run pytest` ;
   - committer avec le message exact donné dans la section « Git » de la fiche ;
   - pousser.

6. **Contrôler les critères d'acceptation** un par un, en exécutant réellement chaque vérification. Rapporter le résultat de chacun : passe, échoue, ou non vérifiable avec la raison.

7. **Clore l'étape** seulement si tous les critères passent : mettre à jour le tableau « Avancement » de `docs/GIT.md` et committer. Ne pas ouvrir de pull request sans que l'utilisateur le demande.

## Règles

- Respecter les quatre invariants et les règles d'architecture de `CLAUDE.md`. En cas de conflit entre une fiche et ces règles, s'arrêter et demander.
- Ne pas sortir du périmètre : la section « Hors périmètre » de la fiche fait foi.
- Ne jamais affaiblir ou supprimer un test pour faire passer un critère.
- Ne jamais committer de secret, de donnée réelle d'un pilote ou d'un salarié, ni de rapport sur une entreprise réelle.
- Si la fiche prévoit un arrêt obligatoire (par exemple après E10.1), s'arrêter et rendre compte.
- Si un critère ne peut pas être atteint, le dire avec ce qui a été tenté. Ne pas déclarer l'étape terminée.

## Compte rendu final

- Ce qui a été réalisé, par sous-étape.
- Le résultat de chaque critère d'acceptation.
- Les essais d'outils et les replis appliqués.
- Ce qui reste à décider par l'utilisateur.
