# Référence — outils et licences

Règle : seules les licences MIT, Apache 2.0 et BSD sont admises, parce que le produit sera hébergé pour des tiers et vendu.

## Ce qui a été vérifié

Le fichier de licence de chaque dépôt a été lu sur GitHub le 17 novembre 2026. La qualité, l'activité et le bon fonctionnement des projets n'ont **pas** été vérifiés. Chaque outil passe un essai court à l'étape où il entre.

## Retenus

| Outil | Dépôt | Licence | Usage | Étape | Repli si l'essai échoue |
|---|---|---|---|---|---|
| GLiNER2 | `fastino-ai/GLiNER2` | Apache 2.0 | Extraction d'entités dans les documents | E4 | Extraction par LLM avec sortie typée |
| ScaleDown | `scaledown-team/langchain-scaledown` | MIT | Classer, extraire, résumer à bas coût | E4 | LLM généraliste |
| Auto-Ontology | `NVIDIA/auto-ontology` | Apache 2.0 | Lire le schéma d'une base et proposer des faits | E4 | Lecture du schéma SQL par script, puis LLM |
| TimesFM | `google-research/timesfm` | Apache 2.0 | Prévoir les séries financières | E3 | Tendance linéaire sur 3 ans |
| Agency Agents | `msitarzewski/agency-agents` | MIT | Fiches d'agents à adapter : plus de 230 annoncées, une trentaine utiles à une PME, en anglais et pour un contexte américain | E6 | Fiches écrites à la main |
| Public APIs | `public-apis/public-apis` | MIT pour la liste | Annuaire pour découvrir des sources externes. Chaque API a ses propres conditions | E2 | Sources officielles connues |
| LangGraph | `langchain-ai/langgraph` | MIT | Workflows avec reprise après arrêt | E7 | Aucun : outil établi |
| PydanticAI | `pydantic/pydantic-ai` | MIT | Agents à sorties typées | E7 | Aucun : outil établi |
| AgenticOS | `vstorm-co/agenticos` | Apache 2.0 | Espace partagé humains et agents | E7 | File de validation maison (prévue par défaut) |
| Agent Memory | `rohitg00/agentmemory` | Apache 2.0 | Mémoire persistante des agents | E7 | Table `memoire` dans PostgreSQL |
| Company Brain | `supermemoryai/company-brain` | Apache 2.0 | Mémoire d'entreprise | E7 | L'ontologie sert de mémoire |
| LangWatch | `langwatch/langwatch` | Apache 2.0 | Traces et évaluations | E7 | Table `trace` dans PostgreSQL |
| ZeroAuthy | `occupysaas/zeroauthy` | Apache 2.0 | Authentification auto-hébergée | E9 | Keycloak (Apache 2.0) |
| Chatwoot | `chatwoot/chatwoot` | MIT hors dossier `enterprise/` | Support client, si une SOP le demande | Optionnel | — |

ZeroAuthy est en aperçu 1.0 d'après sa description. Le réévaluer en E9 avant de l'adopter.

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
| MCP Pennylane | Aucun dépôt dans la source | À rechercher en E4 si un connecteur comptable est voulu |
| Poids des modèles | Seule la licence du code a été lue | Vérifier la licence des poids de GLiNER2, ScaleDown et TimesFM sur leur page de publication avant usage |
| LLM open source | Non choisi | À choisir en E1.3 ; la licence des poids doit autoriser l'usage commercial |

## Sources de données

| Source | Contenu | Accès | À vérifier en E2 |
|---|---|---|---|
| INPI | Comptes annuels déposés | Données ouvertes, compte gratuit | Format exact et conditions de réutilisation ; les petites entreprises peuvent déposer avec confidentialité |
| API Recherche d'entreprises | Fiche d'entreprise, quelques chiffres | Ouverte, sans clé | Limites de débit |
| SIRENE (INSEE) | Établissements, effectifs par tranche, code d'activité | Ouverte, clé gratuite | — |
| BODACC | Annonces légales, dont cessions | Données ouvertes | — |
| ROME 4.0 (France Travail) | Métiers, compétences, activités | Données ouvertes | Licence de réutilisation |
| O\*NET | Tâches détaillées par occupation | Téléchargement libre | Licence (CC BY 4.0 d'après mes informations) |
| APQC PCF | Classification des processus | Téléchargement après inscription | Conditions de réutilisation dans un produit commercial |

Le registre des sources externes et son contrôle d'admission sont décrits dans `docs/references/intelligence-externe.md`.

## Règle d'ajout d'un outil

Avant d'ajouter une dépendance :

1. Lire son fichier de licence, pas seulement l'étiquette affichée par GitHub.
2. Si c'est un modèle, lire aussi la licence des poids.
3. L'inscrire dans ce fichier avec la date de vérification.
4. Prévoir un repli.
