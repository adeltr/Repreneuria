# Référence — outils et licences

Règle : seules les licences MIT, Apache 2.0 et BSD sont admises, parce que le produit sera hébergé pour des tiers et vendu.

## Ce qui a été vérifié

Le fichier de licence de chaque dépôt a été lu sur GitHub le 17 novembre 2026. La qualité, l'activité et le bon fonctionnement des projets n'ont **pas** été vérifiés.

## Principe

Le système se construit sans les outils complémentaires. Chacun est évalué en E8, face à la solution de base déjà en place, et n'entre que s'il fait mieux sur une mesure. Font exception les outils du socle, utilisés dès le départ.

## Socle

| Outil | Dépôt | Licence | Usage | Étape |
|---|---|---|---|---|
| LangGraph | `langchain-ai/langgraph` | MIT | Workflows avec reprise après arrêt | E7 |
| PydanticAI | `pydantic/pydantic-ai` | MIT | Agents à sorties typées. Non retenu en E7 : `coeur/modeles` le fait déjà | — |
| Agency Agents | `msitarzewski/agency-agents` | MIT | Fiches d'agents à adapter : plus de 230 annoncées, une trentaine utiles à la gestion d'une entreprise, en anglais et pour un contexte américain | E6 |
| Public APIs | `public-apis/public-apis` | MIT pour la liste | Annuaire pour découvrir des sources externes. Chaque API a ses propres conditions | E2 |
| pg8000 | `tlocke/pg8000` | BSD 3 clauses | Pilote PostgreSQL. Remplace `psycopg`, sous LGPL | E0 |
| pyarrow | `apache/arrow` | Apache 2.0 | Lecture partielle du fichier des comptes annuels | E2 |
| openpyxl | `openpyxl/openpyxl` | MIT | Lecture des exports Excel | E2 |
| pypdf | `py-pdf/pypdf` | BSD 3 clauses | Texte des documents PDF | E4 |
| python-docx | `python-openxml/python-docx` | MIT | Texte des documents Word | E4 |
| Jinja2 | `pallets/jinja` | BSD 3 clauses | Pages de la revue humaine | E4 |
| cryptography | `pyca/cryptography` | Apache 2.0 ou BSD | Chiffrement de la table des noms d'un pilote | E2 |
| Keycloak | `keycloak/keycloak` | Apache 2.0 d'après mes informations, à relire | Service d'identité | E9 |

Le cœur est repris de `adeltr/Valuecreation`, dépôt du porteur du projet : voir `docs/references/reprise-valuecreation.md`.

## Complémentaires, à évaluer en E8

| Outil | Dépôt | Licence | Usage | S'insère dans | Solution de base à battre |
|---|---|---|---|---|---|
| GLiNER2 | `fastino-ai/GLiNER2` | Apache 2.0 | Extraction d'entités dans les documents | E4 | Extraction par LLM avec sortie typée |
| ScaleDown | `scaledown-team/langchain-scaledown` | MIT | Classer, extraire, résumer à bas coût | E4 | LLM généraliste |
| Auto-Ontology | `NVIDIA/auto-ontology` | Apache 2.0 | Lire le schéma d'une base et proposer des faits | E4 | Lecture du schéma SQL par script, puis LLM |
| TimesFM | `google-research/timesfm` | Apache 2.0 | Prévoir les séries financières | E3 | Tendance linéaire sur 3 ans |
| AgenticOS | `vstorm-co/agenticos` | Apache 2.0 | Espace partagé humains et agents | E7 | File de validation maison (prévue par défaut) |
| Agent Memory | `rohitg00/agentmemory` | Apache 2.0 | Mémoire persistante des agents | E7 | Table `memoire` dans PostgreSQL |
| Company Brain | `supermemoryai/company-brain` | Apache 2.0 | Mémoire d'entreprise | E7 | L'ontologie sert de mémoire |
| LangWatch | `langwatch/langwatch` | Apache 2.0 | Traces et évaluations | E7 | Table `trace` dans PostgreSQL |
| ZeroAuthy | `occupysaas/zeroauthy` | Apache 2.0 | Authentification auto-hébergée | E9 | Keycloak |
| Chatwoot | `chatwoot/chatwoot` | MIT hors dossier `enterprise/` | Support client, si une SOP le demande | Optionnel | — |

ZeroAuthy est en aperçu 1.0 d'après sa description.

Le protocole de comparaison est dans `docs/etapes/E8-outils-complementaires.md`. Chaque évaluation ajoute ici une ligne datée : mesures, décision, motif.

## Écartés pour leur licence

| Outil | Dépôt | Motif |
|---|---|---|
| Multica | `multica-ai/multica` | Apache 2.0 avec conditions ajoutées : interdit d'héberger pour des tiers ou d'intégrer dans un produit vendu sans licence commerciale |
| Dify | `langgenius/dify` | Apache 2.0 modifiée : interdit d'opérer un service à plusieurs clients sans autorisation écrite |
| NocoDB | `nocodb/nocodb` | Sustainable Use License : usage interne ou non commercial seulement |
| OpenHuman | `tinyhumansai/openhuman` | GPL-3.0 d'après la description ; fichier non relu |

## Non tranchés

| Sujet | État | Action |
|---|---|---|
| Jev | Le lien pointe vers un site (typesafe.ai), sans dépôt | Traité comme propriétaire. La vérification des sorties passe par PydanticAI |
| MCP Pennylane | Aucun dépôt dans la source | À rechercher en E8 si une PME pilote utilise ce logiciel |
| Poids des modèles | Seule la licence du code a été lue | Vérifier la licence des poids de GLiNER2, ScaleDown et TimesFM en E8, avant tout essai |
| LLM open source | Choisi le 29 décembre 2026 : Mistral Small 3.2 24B (`mistralai/Mistral-Small-3.2-24B-Instruct-2506`). Licence Apache 2.0 déclarée sur sa page Hugging Face | Pas encore exécuté : à éprouver en français sur les documents d'essai en E4 |
| Dépendances indirectes sous MPL 2.0 | `certifi` (tirée par `httpx`), `meteorjson` (tirée par LangGraph depuis E7) et `pathspec` (développement). MPL 2.0 permet la vente et l'hébergement tant que leurs fichiers ne sont pas modifiés, mais la règle 12 ne la cite pas | Décision du porteur du projet : admettre MPL 2.0 en dépendance non modifiée, ou remplacer `httpx` |

## Sources de données

| Source | Contenu | Accès | À vérifier en E2 |
|---|---|---|---|
| Signaux Faibles, données financières détaillées | Liasse fiscale complète par SIREN et par exercice | **Admise le 29 décembre 2026** : Licence Ouverte 2.0, sans compte. Source retenue pour les comptes annuels | Fichier daté du 10 février 2026 : suivre les mises à jour |
| Ratios financiers (BCE / INPI) | Chiffre d'affaires, marge brute, EBE, délais, par SIREN | **Admise le 29 décembre 2026** : Licence Ouverte 2.0, 50 000 appels par jour. Sert à la comparaison aux pairs | — |
| INPI (API directe) | Comptes annuels déposés | Compte obligatoire (401 constaté sans identifiants). Repli, pas nécessaire aujourd'hui | — |
| API Recherche d'entreprises | Fiche d'entreprise, chiffre d'affaires et résultat du dernier exercice | Ouverte, sans clé. **Admise le 29 décembre 2026** : 7 appels par seconde au plus | — |
| SIRENE (INSEE) | Établissements, effectifs par tranche, code d'activité | Ouverte, clé gratuite | — |
| BODACC | Annonces légales, dont cessions et procédures collectives | **Admise le 29 décembre 2026** : Licence Ouverte, 20 000 appels par jour | — |
| ROME 4.0 (France Travail) | Métiers, compétences, activités | Données ouvertes | Licence de réutilisation |
| O\*NET | 18 838 tâches détaillées par occupation (version 31.1) | **Admise le 29 décembre 2026** : CC BY 4.0, mention obligatoire de l'USDOL/ETA | En anglais : à traduire avant usage dans un entretien |
| APQC PCF | Classification des processus | Téléchargement après inscription | Conditions de réutilisation dans un produit commercial |

Le registre des sources externes et son contrôle d'admission sont décrits dans `docs/references/intelligence-externe.md`.

## Règle d'ajout d'un outil

Avant d'ajouter une dépendance :

1. Lire son fichier de licence, pas seulement l'étiquette affichée par GitHub.
2. Si c'est un modèle, lire aussi la licence des poids.
3. L'inscrire dans ce fichier avec la date de vérification.
4. Prévoir un repli.
