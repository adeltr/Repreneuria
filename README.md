# Repreneuria

Outil d'aide à la reprise de PME de 100 à 250 salariés et à leur transformation par l'IA : évaluer une cible, modéliser l'entreprise rachetée, confier ses procédures à des agents sous contrôle humain, mesurer la valeur créée.

![Schéma d'orchestration](docs/architecture.png)

## État

Le code avance étape par étape ; l'avancement est suivi dans `docs/GIT.md`.

## Où lire quoi

| Document | Contenu |
|---|---|
| [`PLAN.md`](PLAN.md) | Le plan final : décisions, étapes, jalons, risques |
| [`CLAUDE.md`](CLAUDE.md) | Contexte permanent et règles d'architecture, chargé dans chaque session |
| [`docs/architecture.svg`](docs/architecture.svg) | Schéma d'orchestration : quel outil, pour quoi faire |
| [`docs/GIT.md`](docs/GIT.md) | Conventions git, commandes par étape, tableau d'avancement |
| [`docs/etapes/`](docs/etapes/) | Une fiche par étape de développement, E0 à E10 |
| [`docs/references/reprise-valuecreation.md`](docs/references/reprise-valuecreation.md) | Ce qui est repris de `Valuecreation` et porté en Python, les quatre invariants, socle et extensions par secteur |
| [`docs/references/design-organisationnel.md`](docs/references/design-organisationnel.md) | Méthode de design organisationnel |
| [`docs/references/modele-de-valeur.md`](docs/references/modele-de-valeur.md) | Formules : automatisabilité, valeur des tâches, leviers, dépendance aux personnes clés, MOATs |
| [`docs/references/validation-experts.md`](docs/references/validation-experts.md) | Le screening confronté à des rachats réels, à un rapport d'expert et à des études : ce qui tient, ce qui a été corrigé |
| [`docs/references/agents.md`](docs/references/agents.md) | Les huit types d'agents, où ils agissent, quel type pour quel service, comment ils créent de la valeur |
| [`docs/references/intelligence-externe.md`](docs/references/intelligence-externe.md) | API publiques : registre des sources, analyses avant rachat, usage par les agents |
| [`docs/references/outils-et-licences.md`](docs/references/outils-et-licences.md) | Outils retenus et écartés, licences vérifiées, sources de données |

## Se connecter sur son ordinateur

Il faut Docker, `uv` et un terminal Mac, Linux ou WSL sous Windows.

```bash
make local COURRIEL=<votre courriel>
```

La commande prépare tout, charge l'entreprise simulée et affiche un mot de passe provisoire. Ouvrir ensuite <http://localhost:8000>. La relancer garde les données et le mot de passe. L'accès est limité à cet ordinateur ; pour un serveur, voir `docs/exploitation.md`.

## Développer

Il faut `uv` et Docker.

```bash
make installer
```

```bash
make base
```

```bash
export DATABASE_URL=postgresql+pg8000://repreneuria:repreneuria@localhost:5432/repreneuria && make migrer
```

```bash
make verifier
```

Les tests créent leur propre base, `repreneuria_test`. `DATABASE_URL_TEST` permet d'en désigner une autre, dont le nom doit finir par `_test`.

## Servir le modèle en local

Le code parle à n'importe quelle API compatible OpenAI, désignée par `LLM_BASE_URL` et `LLM_MODEL`. Modèle de départ : Mistral Small 3.2 24B (poids sous Apache 2.0). Il demande une carte graphique d'environ 24 Go en version quantifiée.

Avec Ollama :

```bash
ollama pull mistral-small3.2
```

```bash
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=mistral-small3.2
```

Avec vLLM :

```bash
vllm serve mistralai/Mistral-Small-3.2-24B-Instruct-2506
```

```bash
export LLM_BASE_URL=http://localhost:8000/v1 LLM_MODEL=mistralai/Mistral-Small-3.2-24B-Instruct-2506
```

Ajouter `LLM_FORMAT=json_schema` avec ces deux serveurs, `json_object_schema` avec llama.cpp : le serveur impose alors la forme de la réponse. Sans cela, un petit modèle peut rendre un objet vide.

Mistral, Ollama et vLLM n'ont pas encore été essayés sur ce projet. Les essais réels ont été faits avec Qwen3-4B et llama.cpp ; les tests utilisent un modèle factice.

## Essayer le cœur

```bash
uv run repreneuria organisation charger tests/donnees/entreprise_essai.yaml
```

La commande affiche un identifiant, à passer à `valeur calculer` puis à `scenario simuler`.

## Évaluer une cible

```bash
uv run repreneuria screening <siren> --valide-par "<qui>"
```

Le rapport est écrit dans `rapports/<siren>/`, ignoré par git. Sans `--valide-par`, la commande montre les leviers et refuse de simuler. `--multiple-entree`, `--dette`, `--duree` et `--ebitda-normatif` posent les hypothèses ; `--confidentiel` n'interroge que des sources officielles.

### Marché canadien

Ajouter `--marche canada`, avec les comptes remis par le cédant : `docs/references/sources-canada.md`.

### Autres sources publiques

```bash
uv run repreneuria donnees conjoncture 46.69B
```

```bash
uv run repreneuria donnees marches <siren>
```

`donnees metier "<intitulé>"` propose des métiers ROME ; sur `negoce`, le bon figure parmi les trois premiers dans 17 cas sur 32, donc un humain choisit. Pour le Canada : `docs/references/sources-canada.md`.

## Importer une PME pilote

Il faut l'accord écrit de l'entreprise. Ses fichiers restent dans `pilotes/<code>/`, ignoré par git.

1. Créer une clé avec `uv run repreneuria pilote nouvelle-cle`, la placer dans `PILOTE_CLE` et la garder en lieu sûr.
2. Déposer les exports CSV ou Excel dans `pilotes/<code>/`.
3. Écrire `pilotes/<code>/correspondance.yaml` : l'accord, l'entreprise, qui a validé, et les colonnes de chaque export. `donnees_test/negoce/exports/correspondance.yaml` montre la partie `exports` ; les autres champs sont décrits dans `src/repreneuria/donnees/pilote/importation.py`.
4. Importer :

```bash
uv run repreneuria pilote importer <code> --auteur "<qui>"
```

5. Déposer les documents dans `pilotes/<code>/documents/`, un sous-dossier par nature : `entretiens`, `procedures`, `fiches_de_poste`, `organisation`, et ce que l'on veut pour le reste. Placer le questionnaire rempli dans `pilotes/<code>/questionnaire.csv`. Puis :

```bash
uv run repreneuria pilote documents <code>
```

Les noms de personnes sont remplacés avant d'entrer en base. Aucun masquage automatique n'est sûr à 100 % : relire quelques documents avant d'appeler un modèle.

Pour tout effacer, définitivement et après confirmation :

```bash
uv run repreneuria pilote supprimer <code>
```

## Remplir et revoir l'ontologie

`<cible>` est le code d'un pilote, ou `negoce`. Un modèle doit être configuré (voir plus haut).

```bash
uv run repreneuria ontologie remplir <cible>
```

La commande reprend où elle s'est arrêtée. Pour l'essayer sur `negoce` sans modèle, avec des réponses déjà enregistrées :

```bash
LLM_BASE_URL=factice://donnees_test/negoce/reponses_modele.json uv run repreneuria ontologie remplir negoce
```

Ouvrir la revue, sur cette machine seulement :

```bash
uv run repreneuria ontologie revoir <cible>
```

| Commande | Rôle |
|---|---|
| `ontologie plan` | Qui interroger : la direction et chaque rôle, 20 à 40 entretiens |
| `ontologie entretien --role "<rôle>"` | Mène un entretien à l'écran, une question à la fois |
| `ontologie questionnaire --sortie <dossier>` | Un formulaire de répartition du temps par rôle |
| `ontologie dependance` | Score de dépendance, avec les données de l'entreprise |
| `ontologie moat-donnees` | Note du MOAT de données |
| `ontologie evaluer negoce` | Rappel et précision face à la vérité terrain |

### Renforcer le masquage des noms (conseillé pour un pilote)

Les règles de base laissent passer des noms rares écrits sans prénom ni civilité. GLiNER2, un petit modèle local, les repère ; rien ne sort de la machine. Installer d'abord PyTorch dans sa version processeur : la version standard contient des composants propriétaires.

```bash
uv pip install torch --index-url https://download.pytorch.org/whl/cpu
```

```bash
uv pip install "gliner2[local]"
```

Télécharger le modèle `fastino/gliner2-multi-v1` (1,2 Go) depuis Hugging Face dans un dossier, puis :

```bash
export DETECTEUR_NOMS=<dossier du modèle>
```

La première commande n'a pas pu être essayée ici : le site de PyTorch n'est pas accessible depuis l'environnement de développement. Sans `DETECTEUR_NOMS`, seules les règles s'appliquent.

## Concevoir l'organisation cible

Une fois l'ontologie validée. Chaque étape refuse de partir sur des faits non relus, sauf `--brouillon`.

| Commande | Livrable |
|---|---|
| `design diagnostic <cible>` | Cinq notes et sept constats au plus |
| `design capacites <cible>` | Carte des capacités, classe et maturité. Noter les MOATs avant, dans la revue |
| `design taches <cible>` | Temps, coût et catégories de chaque tâche |
| `design structure <cible>` | Options notées, rôles, droits de décision, transition |
| `design scoring <cible>` | Où placer les agents, valeur et MOIC recalculé |
| `design tout <cible>` | Tout le dossier, avec une synthèse |

Le dossier d'un pilote va dans `dossiers/`, ignoré par git. Celui de `negoce` est dans `donnees_test/negoce/rapports/design/`.

## Écrire les SOPs

Une fois le design validé :

```bash
uv run repreneuria sop ecrire <cible>
```

La commande écrit en brouillon les trois procédures les mieux classées (ou une seule, avec `--processus "<nom>"`), leurs fiches d'agent et la description du processus actuel. Elles se relisent, se modifient et se valident dans `ontologie revoir <cible>`, page SOPs. Pour contrôler un fichier :

```bash
uv run repreneuria sop valider <fichier.yaml> --entreprise <cible>
```

## Faire tourner les SOPs

Sur l'entreprise de test seulement : aucun connecteur vers de vrais logiciels n'existe encore. Les dossiers, le modèle et le valideur sont simulés.

```bash
uv run repreneuria execution essayer negoce payer-les-fournisseurs --nombre 60 --laisser
```

```bash
uv run repreneuria execution revoir negoce
```

`--laisser` garde les demandes ouvertes, pour les trancher vous-même dans la page Validations. La page Agents compare valeur prévue et valeur mesurée, et porte l'arrêt d'urgence. Le MOIC recalculé avec les valeurs mesurées :

```bash
uv run repreneuria execution mesurer negoce
```

Arrêter tous les agents depuis le terminal :

```bash
uv run repreneuria execution arreter negoce --auteur "<votre nom>" --motif "<pourquoi>"
```

## Servir plusieurs clients

Connexion, rôles, HTTPS, sauvegardes et suppression : voir `docs/exploitation.md`. Sécurité : `docs/references/revue-securite.md`.

## Lancer une étape

Dans une session Claude Code ouverte sur ce dépôt :

```
/etape E0
```
