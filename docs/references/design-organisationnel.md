# Référence — méthode de design organisationnel

Ce document fonde l'étape E5. Il reprend les pratiques publiques des grands cabinets de conseil et les applique à une PME de 100 à 250 salariés, taille à laquelle ces méthodes s'appliquent pleinement.

Les cadres cités sont décrits ici de mémoire, à partir de leurs publications. Avant d'en faire un argument commercial, relire la source d'origine de chacun.

## 1. Principe directeur

**La structure vient en dernier.** Les cabinets convergent sur le même ordre : stratégie, puis capacités, puis modèle opérationnel, puis organigramme. Redessiner les cases sans avoir traité les capacités et les processus est l'erreur la plus fréquente d'une réorganisation.

Conséquence pour Repreneuria : « où placer les agents » n'est pas une question d'organigramme. C'est une question de capacités et de tâches, dont la structure découle.

## 2. Cadres de référence

| Cadre | Origine | Ce qu'on en retient |
|---|---|---|
| Star Model | Jay Galbraith ; repris par Kates Kesler (Accenture) | 5 dimensions à aligner : stratégie, structure, processus, récompenses, personnes |
| 7-S | McKinsey | Vérifier la cohérence entre éléments « durs » (stratégie, structure, systèmes) et « souples » (valeurs, compétences, style, équipe) |
| Stratégie par les capacités | Strategy& (PwC) | Peu de capacités différenciantes ; classer les autres en nécessaires ou support, et y dépenser moins |
| Modèle opérationnel | Bain | 5 éléments : structure, responsabilités, gouvernance, modes de travail, capacités |
| RAPID | Bain | Droits de décision : qui recommande, qui donne son accord, qui exécute, qui est consulté, qui décide |
| Étendues et niveaux | Pratique commune (BCG, McKinsey, Bain) | Mesurer l'étendue de contrôle et le nombre de niveaux hiérarchiques |
| Analyse d'activités | Pratique commune | Répartir le temps de chaque poste par activité pour chiffrer le coût réel d'un processus |
| PCF | APQC | Classification standard des processus, tous secteurs |
| Potentiel d'automatisation | McKinsey Global Institute | Évaluer l'automatisation au niveau de l'activité, pas du métier |
| Exposition des tâches aux LLM | Eloundou et al., 2023 | Grille d'exposition appliquée aux tâches O\*NET |

## 3. Sous-étape 5.1 — Diagnostic

**But** : établir l'état actuel et les points de friction, avec des faits.

### Grille de diagnostic (Star Model adapté)

Pour chaque dimension, une note de 1 à 5 et les faits qui la justifient.

| Dimension | Questions | Sources dans l'ontologie |
|---|---|---|
| Stratégie | Qui sont les clients, pourquoi achètent-ils ici, quelle est la source de marge | MOATs (E3), comptes |
| Structure | Qui rend compte à qui, combien de niveaux, quelle étendue de contrôle | Unités, rôles, rattachements |
| Processus | Quels processus sont écrits, lesquels dépendent d'une seule personne, où sont les ressaisies | Processus, tâches, outils |
| Personnes | Quelles compétences sont rares, quel est le risque de départ | Rôles, affectations |
| Pilotage et récompenses | Quels indicateurs sont suivis, comment les décisions sont prises | Indicateurs, droits de décision |

### Mesures calculées

- **Étendue de contrôle** : nombre de subordonnés directs par encadrant. Repère usuel : 5 à 8 pour un travail varié, 8 à 15 pour un travail répétitif. Signaler les encadrants à 1 ou 2 subordonnés et ceux à plus de 15.
- **Niveaux hiérarchiques** : nombre de niveaux entre le dirigeant et le terrain. Au-delà de 4 à cette taille, signaler.
- **Doublons** : unités ou rôles qui font le même travail sur des sites différents, sans raison liée au client.
- **Personne unique** : part des tâches qu'une seule personne sait faire.
- **Taux de formalisation** : part des processus qui ont une procédure écrite.
- **Ressaisies** : nombre de données saisies à la main dans plus d'un outil.

### Livrable

`diagnostic.md` : les 5 notes, les mesures, et au plus 7 constats classés par impact. Chaque constat cite ses faits et leur statut de validation.

## 4. Sous-étape 5.2 — Capacités

**But** : savoir ce que l'entreprise sait faire, ce qui la distingue, et où investir.

### Définition

Une capacité est ce que l'entreprise sait faire de façon répétable pour produire un résultat. Elle se décrit par ce qu'elle produit, pas par qui la fait ni comment. « Tenir un prix compétitif sur 8 000 références » est une capacité. « Le service achats » n'en est pas une.

### Carte à 3 niveaux

- **Niveau 1** : 6 à 10 domaines. Point de départ : les catégories de niveau 1 du PCF d'APQC, regroupées pour une PME.
- **Niveau 2** : 3 à 6 capacités par domaine.
- **Niveau 3** : seulement pour les capacités différenciantes.

Domaines de départ proposés :

1. Développer l'offre
2. Vendre et fidéliser
3. Acheter et approvisionner
4. Produire ou délivrer le service
5. Servir le client après la vente
6. Gérer les finances
7. Gérer les personnes
8. Gérer les systèmes et les données
9. Piloter et se conformer

### Classement (Strategy&)

| Classe | Définition | Règle d'investissement |
|---|---|---|
| Différenciante | Raison pour laquelle le client choisit cette entreprise. Liée à un MOAT identifié en E3. | Investir ; l'humain garde la décision ; l'IA augmente |
| Nécessaire | Indispensable pour rester dans le marché, sans avantage | Viser la parité au moindre coût ; forte candidate à l'automatisation |
| Support | Fait tourner l'entreprise, invisible du client | Minimiser le coût ; automatiser ou externaliser |

Règle de contrôle : pas plus de 3 à 6 capacités différenciantes. Si la carte en compte davantage, le classement est trop généreux.

### Maturité

Chaque capacité de niveau 2 reçoit une note de 1 à 5 sur 5 dimensions.

| Dimension | 1 | 3 | 5 |
|---|---|---|---|
| Personnes | Une seule personne sait faire | Plusieurs personnes formées | Compétence transmise et renouvelée |
| Processus | Non écrit, variable | Écrit et suivi | Mesuré et amélioré en continu |
| Technologie | Papier ou tableur | Outil dédié, ressaisies | Outils intégrés, automatisés |
| Données | Absentes ou dispersées | Disponibles, qualité inégale | Fiables, historisées, exploitables |
| Gouvernance | Personne n'en répond | Un responsable identifié | Objectifs, indicateurs et revue |

La maturité d'une capacité est la plus basse de ses 5 notes : une capacité bien outillée mais tenue par une seule personne reste fragile.

Pour chaque capacité : maturité actuelle, maturité cible, écart. La cible dépend de la classe. Une capacité support n'a pas besoin de dépasser 3.

### Livrable

`capacites.md` et les lignes `capacite` en base : la carte, le classement, les notes, et la liste des écarts triés par classe puis par taille.

## 5. Sous-étape 5.3 — Estimation des tâches

**But** : chiffrer le temps et le coût de chaque tâche. C'est l'entrée du scoring.

### Méthode : analyse d'activités

1. **Lister les tâches par rôle** à partir de l'ontologie (documents, entretiens).
2. **Compléter avec les référentiels** : pour chaque rôle, rapprocher du métier ROME et de l'occupation O\*NET correspondants, et proposer les tâches de référence absentes. Elles naissent au statut `propose`.
3. **Répartir le temps** : un questionnaire envoyé à tous les salariés d'un rôle leur fait répartir 100 % de leur temps entre les tâches du rôle. On retient la moyenne par rôle et on garde la dispersion. À défaut de réponses, estimation calibrée sur le référentiel, marquée comme telle.
4. **Contrôler par les volumes** : la fréquence d'une tâche est rapprochée des volumes lus dans les systèmes (commandes, factures, devis).
5. **Rattacher chaque tâche** à un processus, à une capacité et à une ligne du compte de résultat.
6. **Contrôler** : la somme des temps d'un rôle fait 100 % ; la somme des coûts des tâches égale la masse salariale chargée, à 2 % près.

### Attributs d'une tâche

| Attribut | Valeurs |
|---|---|
| Fréquence | Nombre d'occurrences par an |
| Durée unitaire | Minutes |
| Entrées | Structurées, semi-structurées, non structurées |
| Règles | Explicites, implicites, jugement |
| Nature | Information, relation, physique |
| Tolérance à l'erreur | Forte, moyenne, nulle |
| Outils utilisés | Liens vers les outils de l'ontologie |
| Données disponibles | Oui, partiellement, non |

### Livrable

Les lignes `tache` et `affectation` en base, et `taches.md` : tableau des tâches par coût annuel décroissant, avec le niveau de confiance de chaque estimation.

## 6. Sous-étape 5.4 — Design structurel

**But** : proposer l'organisation cible, humains et agents ensemble.

### Démarche

1. **Fixer les critères de design** : 4 à 6 critères tirés de la stratégie et du diagnostic. Exemples : réduire la dépendance au dirigeant, raccourcir le délai de devis, garder la relation client chez un humain.
2. **Construire 2 ou 3 options** de structure. Ne pas partir de l'organigramme actuel : partir des capacités et regrouper.
3. **Noter chaque option** contre chaque critère. Retenir une option et dire pourquoi.
4. **Définir les rôles cibles** : pour chaque rôle, sa mission, ses tâches conservées, ses tâches confiées à un agent, ses tâches nouvelles (dont la supervision des agents).
5. **Attribuer les droits de décision** avec RAPID pour les 10 à 15 décisions qui comptent. Un agent peut recommander ou exécuter. Il ne décide que si son niveau d'autonomie le permet (voir E7).
6. **Vérifier les étendues** : un humain supervise un nombre limité d'agents. Point de départ : 5 SOPs en validation systématique par personne, à ajuster avec la mesure.
7. **Écrire le plan de transition** par rôle : ce qui change, quand, quelle formation, quel effectif.
8. **Lister les points sociaux** : ce qui relève de l'information ou de la consultation du comité social et économique, à remettre au conseil de l'entreprise.

### Règles propres aux agents

- Un agent est rattaché à un rôle humain responsable. Aucun agent sans responsable.
- Une capacité différenciante garde un humain comme décideur.
- Une tâche de nature « relation » reste humaine par défaut ; l'agent prépare.
- Toute tâche confiée à un agent garde un chemin d'escalade vers un humain nommé.

### Livrable

`structure-cible.md` : critères, options notées, structure retenue, fiches de rôle cibles, tableau RAPID, plan de transition.

## 7. Sous-étape 5.5 — Scoring

**But** : dire où placer les agents et combien de valeur cela crée.

La grille d'automatisabilité et les formules sont dans `docs/references/modele-de-valeur.md`. Cette sous-étape les applique à chaque tâche et produit :

- le mode recommandé par tâche : humain, augmenté, automatisé ;
- la valeur nette annuelle par tâche, par processus et par capacité ;
- la liste priorisée des SOPs à écrire en E6 ;
- les leviers du moteur de scénarios, un ou plusieurs par SOP candidate ;
- le MOIC recalculé par le moteur avec les leviers validés, comparé à l'estimation d'avant rachat.

### Livrable

`scoring.md` : tableau priorisé, total de valeur en 3 scénarios, écart avec l'estimation E3 et explication de l'écart.

## 8. Adaptation à une entreprise de 100 à 250 salariés

- **On raisonne par rôle, pas par personne.** L'ontologie décrit des rôles avec leur effectif. Seules la direction et les personnes clés sont décrites individuellement.
- **On n'interroge pas tout le monde.** Entretiens sur un échantillon de 20 à 40 personnes ; questionnaire de répartition du temps pour tous les salariés des rôles concernés.
- **Les systèmes sont une source à part entière.** L'ERP et le CRM donnent les volumes réels et les délais ; ils contrôlent ce que disent les entretiens.
- **Il y a une équipe de direction.** La dépendance porte sur plusieurs personnes clés, pas sur le seul dirigeant. Le diagnostic isole leurs tâches.
- **Il y a souvent plusieurs sites.** Le diagnostic compare les sites entre eux : mêmes rôles, mêmes processus, pratiques différentes.
- **Il y a un comité social et économique.** Le projet le concerne ; le plan de transition liste les points à lui soumettre, à cadrer avec un conseil.
- **La revue des faits se répartit.** Chaque responsable d'unité relit son périmètre ; la validation par lot est indispensable.
- **Le dossier reste lisible.** Moins de 30 pages, avec une synthèse de 2 pages pour la direction.
