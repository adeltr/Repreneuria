# Référence — outils et licences

Règle : seules les licences MIT, Apache 2.0 et BSD sont admises, parce que le produit sera hébergé pour des tiers et vendu.

## Projet académique, pour l'instant

Le projet est académique (décision du 30 décembre 2026). Une **source de données** dont la licence interdit un usage commercial est donc permise, avec le statut `academique` au registre. Elle ne s'ouvre que si `PROJET_ACADEMIQUE=oui`, et jamais dans l'application servie à des clients. **Le jour où l'outil est vendu, vider ce réglage** : ces sources se ferment d'elles-mêmes.

Les **dépendances du code** restent sous MIT, Apache 2.0 ou BSD : en changer plus tard coûterait cher.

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
| PyJWT | `jpadilla/pyjwt` | MIT | Contrôle des jetons d'identité | E9 |
| markdown-it-py | `executablebooks/markdown-it-py` | MIT | Affichage des rapports dans l'application | E9 |
| Caddy | `caddyserver/caddy` | Apache 2.0 | HTTPS et certificats, service à part | E9 |
| Keycloak | `keycloak/keycloak` | Apache 2.0, relue le 30 décembre 2026 | Service d'identité | E9 |

Le cœur est repris de `adeltr/Valuecreation`, dépôt du porteur du projet : voir `docs/references/reprise-valuecreation.md`.

## Complémentaires, évalués en E8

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

## Résultats d'E8, essais du 30 décembre 2026

Machine d'essai : 4 processeurs, sans carte graphique. Licences relues dans chaque dépôt.

| Outil | Décision | Mesure ou motif |
|---|---|---|
| **GLiNER2**, masquage des noms | **Intégré, en option** | Sur 30 phrases isolées citant 43 noms rares : les règles seules en laissent passer 28, avec GLiNER2 aucun. Rien de masqué à tort dans les 76 documents de `negoce`, une ville masquée pour rien dans 10 phrases pièges. 0,2 s par phrase, sans carte graphique |
| GLiNER2, lecture de factures | Écarté | Sur 24 factures en huit mises en page : au mieux 6 lues sans faute, contre 21 pour Qwen3-4B. Très rapide (0,2 s contre 15 s), bon sur les dates, mais il confond total, hors taxes et TVA. L'essai a surtout amélioré la solution de base : l'extracteur signale maintenant un fournisseur qui est notre propre entreprise ou un code. Il passe de 15 à 21 factures justes, et de 7 erreurs non signalées à aucune |
| GLiNER2, tri des messages | Écarté | 25 messages bien classés sur 40, contre 36 pour Qwen3-4B. Bien plus rapide (0,2 s contre 2,5 s), mais trop d'erreurs |
| **TimesFM 2.5** | Écarté | Erreur moyenne de 11,9 %, contre 17,6 % pour la tendance linéaire et **13,1 % pour une formule « saison + tendance »** de dix lignes. Sur le total annuel : 8,0 % contre 8,2 %. La formule est retenue (`execution/agents/previsions.py`) ; un modèle de 900 Mo ne se justifie pas |
| TimesFM 3.0 | Interdit | Le code est sous Apache 2.0, mais les **poids** sont sous une licence non commerciale |
| ScaleDown | Écarté sans essai | Le module n'est qu'un client de l'API de ScaleDown : il envoie les textes à un tiers, ce que la règle 11 interdit pour des données confidentielles |
| Auto-Ontology | Écarté sans essai | Il lit le schéma d'une base SQL et demande quatre modèles servis à part. Aucune base à lire aujourd'hui : les PME fournissent des exports de fichiers. À revoir si un pilote ouvre l'accès à la base de son ERP |
| LangWatch | Écarté sans essai | Fait pour suivre des équipes de développement ; les fonctions d'entreprise (connexion unique, rôles, audit) demandent une licence payante. Nos tables donnent déjà coût, durée et taux d'acceptation par étape |
| Agent Memory | Écarté sans essai | Conçu pour la mémoire d'assistants de programmation. Notre table `memoire` est cloisonnée par entreprise, et un test le prouve |
| Company Brain | Écarté sans essai | Produit arrêté par son éditeur, puis publié. Il demande une clé d'API Supermemory, Slack et Cloudflare : les données sortiraient |
| AgenticOS | Écarté pour l'instant | Projet très actif, mais c'est une plateforme complète (une dizaine de services), qui remplacerait notre moteur au lieu de le compléter. Le confort de validation se juge avec de vrais valideurs : à revoir au premier pilote |
| ZeroAuthy | Écarté | Version 1.0 toute récente, qui imite l'API d'Auth0, dont nous n'avons pas besoin. Keycloak reste le choix d'E9 : licence Apache 2.0 relue |

« Sans essai » veut dire que l'outil n'a pas été installé : un motif éliminatoire suffisait.

**Limites de ces essais.** Les 24 factures, les 40 messages et les 43 noms ont été écrits pour l'occasion, avec des noms choisis pour être difficiles. Les 120 séries mensuelles viennent du concours de prévision M3 ; on ne peut pas exclure que TimesFM les ait vues à l'entraînement, ce qui l'avantagerait.

**PyTorch.** L'installation standard embarque quinze bibliothèques NVIDIA propriétaires, exclues par la règle 12. Il faut la version processeur (voir le README). GLiNER2 n'est donc pas dans les dépendances du projet.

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
| Jev | Le lien pointe vers un site (typesafe.ai), sans dépôt | Traité comme propriétaire. La vérification des sorties passe par `coeur/modeles` et les contrôles des agents |
| MCP Pennylane | Aucun dépôt dans la source | À rechercher en E8 si une PME pilote utilise ce logiciel |
| Poids des modèles | Lue en E8 : GLiNER2 et TimesFM 2.5 sous Apache 2.0 ; TimesFM 3.0 non commerciale | Relire la licence des poids à chaque changement de version |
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
| ROME 4.0 (France Travail) | 60 517 liens entre métiers et savoir-faire, en français | **Admise le 30 décembre 2026** : Licence Ouverte, sans compte | Version 63 ; relu chaque trimestre |
| Commande publique (DECP) | Marchés gagnés, par SIREN | **Admise le 30 décembre 2026** : Licence Ouverte 2.0. Remplace le BOAMP, qui ne donne pas le SIRET du gagnant de façon fiable | Montants souvent plafonds |
| Eurostat | Activité, prix, défaillances par secteur en France | **Admise le 30 décembre 2026** : réutilisation commerciale autorisée, source à citer. Remplace l'API de l'INSEE, qui demande un compte | — |
| Base adresse nationale | Adresse d'un site | **Admise le 30 décembre 2026** : Licence Ouverte 2.0 | — |
| Offres d'emploi (France Travail) | Offres par activité et commune | Compte obligatoire (401 constaté) : reste candidate | Créer un compte sur francetravail.io, puis lire les conditions |
| Sources canadiennes | Voir `sources-canada.md` | Admises le 30 décembre 2026, sauf le registre du Québec : **non commercial**, donc réservé à l'usage académique | — |
| O\*NET | 18 838 tâches détaillées par occupation (version 31.1) | **Admise le 29 décembre 2026** : CC BY 4.0, mention obligatoire de l'USDOL/ETA | En anglais : à traduire avant usage dans un entretien |
| APQC PCF | Classification des processus | Site fermé aux accès automatiques, conditions non lues : reste candidate. Les processus types de l'extension de secteur suffisent aujourd'hui | À télécharger à la main, puis lire la licence |

Le registre des sources externes et son contrôle d'admission sont décrits dans `docs/references/intelligence-externe.md`.

## Règle d'ajout d'un outil

Avant d'ajouter une dépendance :

1. Lire son fichier de licence, pas seulement l'étiquette affichée par GitHub.
2. Si c'est un modèle, lire aussi la licence des poids.
3. L'inscrire dans ce fichier avec la date de vérification.
4. Prévoir un repli.
