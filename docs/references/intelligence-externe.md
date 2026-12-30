# Référence — intelligence externe et API publiques

Ce document fonde E2.2 (registre et connecteurs), E3.2 (intelligence avant rachat) et l'usage des sources externes par les agents en E7.

## 1. Le principe

Les comptes d'une entreprise ne disent rien de son marché, de ses concurrents ou de sa zone. Des sources publiques gratuites comblent une partie de ce manque, **dès le tout début**, avant même la data room.

Le dépôt `public-apis/public-apis` recense plusieurs centaines d'API publiques classées par catégorie. Il sert d'**annuaire pour découvrir des sources**, pas de garantie.

## 2. Ce qu'est et n'est pas l'annuaire Public APIs

- La liste est sous licence MIT. **Chaque API a ses propres conditions d'utilisation**, indépendantes de cette licence.
- Les entrées sont proposées par la communauté. Certaines sont des services officiels, d'autres des projets personnels hébergés sans garantie de durée.
- L'annuaire indique pour chaque API : authentification, HTTPS, CORS. Il ne dit rien de la fiabilité, des limites de débit ni du droit d'usage commercial.

Conséquence : une API ne s'utilise qu'après inscription au registre (section 4). **À source équivalente, on prend toujours la source officielle** (administration, banque centrale, institut statistique) plutôt qu'un service tiers qui la reconditionne.

## 3. Catégories utiles de l'annuaire

Sur la cinquantaine de catégories, dix servent le projet.

| Catégorie de l'annuaire | Usage dans Repreneuria |
|---|---|
| Business | Fiches d'entreprises, registres européens |
| Government | Données administratives, marchés publics |
| Open Data | Portails de données ouvertes |
| Finance | Taux, indices |
| Currency Exchange | Taux de change, pour les PME qui achètent ou vendent hors zone euro |
| Geocoding | Adresses, zones de chalandise, tournées |
| Jobs | Offres d'emploi : signal de croissance ou de tension |
| News | Actualité d'une entreprise ou d'un secteur |
| Data Validation | Validation de TVA, d'IBAN, d'adresse électronique |
| Weather, Calendar | Jours fériés, météo : planification des interventions de terrain |

Les autres catégories (animaux, jeux, musique, cryptomonnaies…) sont hors sujet.

## 4. Le registre des sources

Fichier `donnees/externe/registre.yaml`. Une source absente du registre ne peut pas être appelée : le client HTTP des connecteurs le refuse.

```yaml
- id: base-adresse-nationale
  nom: Base adresse nationale
  editeur: État français
  officielle: true
  url_documentation: https://adresse.data.gouv.fr
  usage: [geocodage, verification-adresse]
  authentification: aucune
  conditions:
    usage_commercial: a_verifier      # oui | non | a_verifier
    licence: a_verifier
    limite_debit: a_verifier
  donnees_envoyees: adresse postale   # ce qu'on transmet à la source
  donnees_personnelles: non
  verifiee_le: null                   # date de lecture des conditions
  statut: candidate                   # candidate | admise | academique | refusee
  repli: aucun
```

### Contrôle d'admission

Une source passe de `candidate` à `admise` quand les six points sont vérifiés et datés :

1. Les conditions d'utilisation autorisent l'usage commercial.
2. La licence des données autorise la réutilisation, et dit quelle mention de source afficher.
3. La limite de débit est connue et suffisante.
4. L'éditeur est identifié ; pour un service tiers, sa pérennité est jugée acceptable ou un repli existe.
5. Ce qu'on envoie à la source est acceptable : aucune donnée personnelle de salarié, aucune donnée confidentielle d'une cible.
6. Un essai réel a renvoyé des données correctes.

### Règle de confidentialité

Interroger une API sur une entreprise révèle à son éditeur qu'on s'y intéresse. Pour une cible en cours de négociation, on n'interroge que des sources officielles, ou des jeux de données téléchargés en entier et consultés en local.

## 5. Sources candidates

Liste de départ. L'état réel est dans `registre.yaml` : `repreneuria externe sources`. Bilan au 30 décembre 2026 dans `outils-et-licences.md`, et `sources-canada.md` pour le Canada.

| Besoin | Source candidate | Officielle | Vue dans l'annuaire |
|---|---|---|---|
| Fiche d'entreprise, établissements | API Recherche d'entreprises, SIRENE | Oui | Non vérifié |
| Comptes annuels | INPI | Oui | Non vérifié |
| Procédures collectives, cessions | BODACC | Oui | Non vérifié |
| Validation de TVA intracommunautaire | VIES (Commission européenne) | Oui | Via des services tiers |
| Adresses et géocodage | Base adresse nationale | Oui | Oui |
| Communes, départements, population | API Géo | Oui | Oui |
| Marchés publics | BOAMP, TED | Oui | TED via un service tiers |
| Offres d'emploi | France Travail | Oui | Non vérifié |
| Indices sectoriels, démographie d'entreprises | INSEE | Oui | Non vérifié |
| Statistiques européennes | Eurostat | Oui | Non vérifié |
| Taux d'intérêt, taux de change | Banque centrale européenne, Banque de France | Oui | Via des services tiers |
| Transactions immobilières | Demandes de valeurs foncières | Oui | Non vérifié |
| Jours fériés | API du calendrier de l'État | Oui | Non vérifié |
| Météo | Open-Meteo | Non | Non vérifié |
| Actualité | À choisir dans la catégorie News | Non | Oui |

L'annuaire contient aussi des services tiers qui regroupent des données françaises d'entreprises. Ils ne sont retenus qu'en repli d'une source officielle indisponible.

## 6. Usage avant rachat (E3.2)

Cinq analyses, chacune produisant des faits datés et sourcés pour le rapport de screening.

### 6.1 Identité et situation légale

- Statut, date de création, établissements, dirigeants et leurs autres mandats.
- Procédures collectives passées ou en cours, sur la cible et sur les autres sociétés du dirigeant.
- Signal d'alerte : changement récent de dirigeant, transfert de siège, radiation d'établissements.

### 6.2 Comparaison aux pairs

C'est l'usage le plus utile.

- Sélectionner les entreprises de même code d'activité et de 100 à 250 salariés, en France. À cette taille, la comparaison est nationale ; la région ne sert que pour les activités locales.
- Charger leurs comptes publics et calculer médiane et quartiles : marge, productivité par salarié, délais de règlement, charges de personnel sur valeur ajoutée.
- Situer la cible dans cette distribution.

Une marge durablement au-dessus de la médiane est un indice de MOAT. Une productivité en dessous est un indice de potentiel de gain. Les comptes confidentiels manquent à l'échantillon : le rapport donne la taille de l'échantillon et le signale.

### 6.3 Marché local et concurrence

- Géocoder la cible et ses établissements.
- Compter les concurrents de même activité dans la zone ; suivre créations et fermetures sur 5 ans.
- Densité rapportée à la population ou au nombre d'entreprises de la zone, selon que la clientèle est faite de particuliers ou de professionnels.

### 6.4 Signaux d'activité

- Offres d'emploi de la cible et de ses concurrents : recrute-t-on, sur quels postes. Des offres répétées sur un même poste signalent une difficulté à garder les gens.
- Marchés publics gagnés : part de clients publics, récurrence, dates de fin.
- Actualité : litiges, changements de fournisseurs, annonces.

### 6.5 Conjoncture

- Indice de chiffre d'affaires du secteur : la cible fait-elle mieux ou moins bien que son marché.
- Niveau des taux : il entre dans le coût de la dette du modèle de MOIC.

### Ce que ces analyses alimentent

| Analyse | Alimente |
|---|---|
| Situation légale | Signaux d'alerte du rapport |
| Comparaison aux pairs | MOATs (échelle locale, marque), potentiel IA, EBITDA retraité |
| Marché local | MOAT d'emplacement, hypothèse de croissance |
| Signaux d'activité | Score de dépendance (clients publics, rotation du personnel), hypothèse de croissance |
| Conjoncture | Hypothèses du MOIC |

## 7. Usage après rachat et en exécution

- **Ontologie (E4)** : vérifier et enrichir les fiches clients et fournisseurs de la base de gestion (existence, activité, adresse).
- **Agents (E7)** : les Veilleurs et Vérificateurs appellent les sources admises. Voir `docs/references/agents.md`, section 7.

## 8. Limites

- Ces sources décrivent l'extérieur de l'entreprise. Elles ne remplacent ni la data room ni les entretiens.
- Les données publiques ont un décalage : les comptes paraissent plusieurs mois après la clôture.
- Une entreprise de 100 à 250 salariés laisse plus de traces qu'une petite structure (offres d'emploi, marchés publics, presse locale), mais elles restent inégales selon le secteur. L'absence de signal n'est pas un signal.
- La comparaison aux pairs dépend du nombre d'entreprises comparables : à cette taille, un secteur étroit peut n'en compter que quelques dizaines en France.
- La couverture est française. Une cible active à l'étranger demande d'autres sources.
