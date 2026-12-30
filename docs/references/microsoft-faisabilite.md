# Microsoft : étude de faisabilité (E10.1)

Du 30 décembre 2026. **Faite sur la documentation officielle, sans essai réel** : aucun environnement Microsoft de test n'est disponible. Chaque réponse dit ce qu'il reste à essayer. Le critère « avec des essais réels » d'E10 n'est donc pas atteint.

## Recommandation : adaptateur partiel

Garder notre moteur pour enchaîner les étapes et faire travailler les agents. Se servir de Microsoft là où les salariés sont déjà :

1. **Se connecter** avec le compte Microsoft de l'entreprise (Entra ID, par Keycloak).
2. **Être prévenu et valider dans Teams** : une carte avec la proposition et un lien vers notre page de validation. La correction se fait sur notre page.
3. **Consulter l'ontologie et la mesure dans Fabric**, si l'entreprise l'a déjà.

Ne pas traduire toute la SOP en flux Power Automate avec des agents Copilot Studio, pour l'instant :

- un agent ne rend au flux que du **texte**. Nos contrôles (valeur présente dans le document, liste fermée, chiffre inventé) seraient à réécrire dans chaque flux ;
- la demande d'informations typées à un humain est **en préversion**, et c'est la première personne qui répond qui décide ;
- un flux s'arrête au bout de **30 jours**, attentes comprises. Notre règle d'escalade serait à refaire ;
- l'historique dans Dataverse n'est **pas garanti complet**, alors que notre mesure de la valeur en dépend ;
- chaque SOP existerait en deux versions, à tester deux fois.

À revoir si une PME pilote exige que rien ne tourne hors de Microsoft, ou quand ces limites tombent.

## Coût mensuel estimé

Pour une PME de 150 personnes dont 30 valideurs, avec les volumes des trois SOPs de `negoce` : environ 11 700 appels d'agent par mois. Prix publics hors taxes, en dollars pour Power Platform, en euros pour Fabric (France Centre). **Les prix réels d'un contrat français sont à demander à un revendeur.**

| Poste | Adaptateur partiel | Adaptateur complet |
|---|---|---|
| Power Automate | 15 $ (une licence Premium pour le propriétaire du flux) à 150 $ (licence Process) | 150 $ (licence Process, jusqu'à 25 flux) |
| Copilot Studio | 0 | 200 à 800 $ : 1 à 4 lots de 25 000 crédits, à 2 à 7 crédits par appel |
| Les 30 valideurs | 0 : répondre à une approbation ne demande pas de licence Premium | 0 |
| Fabric F2, facultatif | 266 € à l'usage en continu, 158 € avec engagement d'un an | 266 € ou 158 € |
| Notre serveur et son modèle | À prévoir | À prévoir pour l'ontologie et la mesure |

- Le coût par appel est une hypothèse : 2 crédits pour une réponse générée, 5 de plus si une action s'y ajoute. Seul un essai le dira.
- Sous la taille F64, chaque lecteur de rapports Power BI a besoin d'une licence Pro, non comptée ici.
- Au-delà de 125 % des crédits achetés, Microsoft **bloque** les agents.

## Les huit questions

| # | Question | Réponse d'après la documentation | À essayer |
|---|---|---|---|
| 1 | Créer un flux par programme ? | **Oui**, par la table `workflow` de Dataverse : la définition et ses connexions sont dans `clientdata`. Le flux naît éteint. L'interface `api.flow.microsoft.com` n'est **pas prise en charge** | Une personne doit-elle créer chaque connexion à la main ? |
| 2 | Créer un agent par programme ? | **Oui**, avec les commandes `pac copilot init`, `push` et `pack`, à partir de fichiers | La stabilité du format, et une consigne générée depuis nos fiches |
| 3 | Un flux récupère-t-il une sortie typée ? | **Non** : « Execute Agent and wait » rend du texte, une liste de textes et un identifiant. Il faudrait demander du JSON et le contrôler. Les agents du nouveau type « Microsoft Copilot » ne s'appellent pas ainsi | La part de réponses mal formées |
| 4 | Une approbation peut-elle rendre une version corrigée ? | L'approbation standard rend un choix et un commentaire. Deux autres voies : « Request for information », **en préversion**, ou une carte Teams avec des champs | Le confort de la carte sur téléphone |
| 5 | Écrire l'ontologie dans Fabric ? | **Oui** : OneLake accepte les outils Azure Storage. Un objet « ontologie » existe, relié aux tables d'un Lakehouse, mais **en préversion** ; son ancienne version s'arrête le 31 mars 2027 | L'export Delta, puis un modèle sémantique |
| 6 | Récupérer l'historique et les coûts ? | Historique : table `FlowRun`, 28 jours par défaut, durée réglable, pertes possibles. Coûts : rapport à **télécharger** dans le centre d'administration ; aucune interface trouvée | Le rapprochement avec nos propres traces |
| 7 | Quelles licences ? | Voir le tableau des coûts | Un devis |
| 8 | Quels connecteurs d'ERP ? | Business Central : connecteur Microsoft, classe Premium. SAP ECC et S/4HANA : connecteur Microsoft, avec une passerelle. SAP Business One et Sage X3 : pas de connecteur Microsoft trouvé, passer par un tiers ou leur interface. Cegid : rien trouvé | Selon l'ERP du pilote |

## Ce qu'il faut pour la suite

- **Ta décision** : partiel, complet ou abandon. La fiche E10 impose de s'arrêter ici.
- **Un environnement de test** : un tenant Microsoft 365 avec Teams et Power Automate. Pour l'adaptateur partiel, ni Copilot Studio ni Fabric ne sont nécessaires au début.

## Sources

Pages officielles lues le 30 décembre 2026 :

- [Créer des flux par le code](https://learn.microsoft.com/en-us/power-automate/manage-flows-with-code)
- [Appeler un agent Copilot Studio](https://learn.microsoft.com/en-us/power-automate/call-copilot-studio-agent)
- [Commandes `pac copilot`](https://learn.microsoft.com/en-us/power-platform/developer/cli/reference/copilot)
- [Approbations standard](https://learn.microsoft.com/en-us/connectors/approvals/) et [« Human in the loop »](https://learn.microsoft.com/en-us/connectors/advancedapprovals/)
- [Limites des flux](https://learn.microsoft.com/en-us/power-automate/limits-and-config) et [historique dans Dataverse](https://learn.microsoft.com/en-us/power-automate/dataverse/cloud-flow-run-metadata)
- [Crédits Copilot](https://learn.microsoft.com/en-us/microsoft-copilot-studio/requirements-messages-management) et [suivi de leur consommation](https://learn.microsoft.com/en-us/power-platform/admin/manage-copilot-studio-messages-capacity)
- [Questions sur les licences Power Automate](https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/faqs)
- Prix : [Power Automate](https://www.microsoft.com/en-us/power-platform/products/power-automate/pricing), [Copilot Studio](https://www.microsoft.com/en-us/microsoft-365-copilot/pricing/copilot-studio), [Fabric, liste Azure](https://prices.azure.com/api/retail/prices)
- [Ontologie Fabric](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview), [OneLake](https://learn.microsoft.com/en-us/fabric/onelake/onelake-access-api), [licences Fabric](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)
- [Connecteur Business Central](https://learn.microsoft.com/en-us/connectors/dynamicssmbsaas/)

Lues en résumé de recherche seulement : les [cartes Teams](https://learn.microsoft.com/en-us/power-automate/create-adaptive-cards), le connecteur [SAP](https://learn.microsoft.com/en-us/power-platform/sap/explore/faqs), et l'absence de connecteur [SAP Business One](https://nordflux.de/en/insights/power-automate-has-no-sap-business-one-connector-what-the-sap-erp-connector-covers), qui vient d'un cabinet tiers.
