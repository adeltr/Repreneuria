# Référence — modèle de valeur

Ce document définit les calculs partagés par E1.2 (moteur), E3 (estimation avant rachat), E5.5 (scoring après rachat) et E7.4 (mesure). Les trois utilisent le même code, dans `src/repreneuria/coeur/valeur/`.

Tous les paramètres chiffrés ci-dessous sont des valeurs de départ. Ils vivent dans un fichier de configuration et sont recalibrés par la mesure (E7.4). Aucun n'est validé sur un cas réel.

## 1. Du temps à l'euro

Pour une tâche `t` tenue par une personne `p` :

```
heures_an(t, p)   = part_temps(t, p) × heures_travaillees_an(p)
cout_horaire(p)   = cout_charge_an(p) / heures_travaillees_an(p)
cout_an(t)        = Σ_p heures_an(t, p) × cout_horaire(p)
```

`cout_charge_an` est le salaire brut plus les charges patronales. Il se rattache aux comptes 641 et 645 du plan comptable général. Une tâche sous-traitée se rattache aux comptes 604 ou 611 à 628 selon sa nature.

**Contrôle obligatoire** : la somme des `cout_an` des tâches rattachées à un compte égale le montant de ce compte, à 2 % près. Si l'écart est plus grand, le moteur refuse de calculer une valeur et signale ce qui manque.

## 2. Automatisabilité d'une tâche

Six critères, chacun noté de 0 à 1. La note d'une tâche est proposée par un modèle, à partir des attributs de la tâche, puis validée par un humain.

| Critère | 0 | 0,5 | 1 | Poids |
|---|---|---|---|---|
| Structure des entrées | Non structurées, orales | Semi-structurées (mails, PDF) | Structurées | 0,20 |
| Règles | Jugement d'expert | Règles implicites mais stables | Règles explicites | 0,20 |
| Données disponibles | Non | Partiellement | Oui, historisées | 0,20 |
| Tolérance à l'erreur | Nulle (engage la société) | Erreur rattrapable | Erreur sans conséquence | 0,15 |
| Part de relation | La relation est la tâche | Relation en appui | Aucune | 0,15 |
| Part physique | Tâche manuelle | Mixte | Tout sur écran | 0,10 |

```
a(t) = Σ poids_i × note_i
```

Si la part physique vaut 0, `a(t)` est plafonné à 0,2 : seule la partie administrative de la tâche est concernée.

### Mode recommandé

| `a(t)` | Mode | Signification |
|---|---|---|
| < 0,35 | Humain | Pas d'agent |
| 0,35 à 0,70 | Augmenté | L'agent prépare, l'humain fait et décide |
| > 0,70 | Automatisé | L'agent fait, l'humain valide selon le niveau d'autonomie |

Une tâche rattachée à une capacité différenciante ne dépasse pas le mode augmenté, quelle que soit sa note.

### Part de temps libérée

| Mode | Part du temps de la tâche libérée |
|---|---|
| Humain | 0 % |
| Augmenté | 20 % à 40 % |
| Automatisé | 60 % à 85 % (le reste couvre validation et exceptions) |

Les bornes donnent les scénarios bas et haut. Le scénario central prend le milieu.

## 3. Du temps libéré au résultat

Un gain de temps ne devient pas automatiquement du résultat. Le **taux de capture** dit quelle part se retrouve dans l'EBITDA.

| Voie de capture | Condition | Taux de départ |
|---|---|---|
| Sous-traitance évitée | La tâche est aujourd'hui achetée à l'extérieur | 90 % |
| Embauche évitée | L'entreprise croît et aurait dû recruter | 70 % |
| Départ non remplacé | Un départ naturel est prévu sur le poste | 70 % |
| Temps réaffecté à la vente | Le temps libéré va à une activité qui génère du chiffre | 30 % |
| Confort | Aucune des voies ci-dessus | 0 % |

Une tâche n'a qu'une voie de capture. Par défaut, c'est « confort » : la valeur est nulle tant qu'un humain n'a pas choisi une voie. Cette règle évite de promettre des économies qui ne se réaliseront pas.

```
gain_brut(t)   = cout_an(t) × part_liberee(t) × taux_capture(t)
cout_run(t)    = cout_modeles(t) + cout_supervision(t) + cout_outils(t)
valeur_nette(t) = gain_brut(t) − cout_run(t)
```

- `cout_modeles` : nombre d'exécutions par an × coût moyen par exécution. Estimé avant E7, mesuré ensuite.
- `cout_supervision` : temps de validation humaine × coût horaire du valideur.
- `cout_outils` : licences ou hébergement, répartis entre les tâches.

### Priorité

```
priorite(t) = valeur_nette(t) × (1 − risque(t)) / effort(t)
```

- `risque` de 0 à 1 : conséquence d'une erreur et exposition réglementaire.
- `effort` en jours de mise en place : écriture de la SOP, connexion aux outils, période de validation.

## 4. Estimation avant rachat (E3)

Avant le rachat, les tâches ne sont pas connues. L'estimation part de la structure des charges et d'un profil de secteur.

```
potentiel(secteur) = Σ_metier part_masse_salariale(metier) × a_moyen(metier) × part_liberee × taux_capture_prudent
```

- La répartition de la masse salariale par métier vient d'un profil de secteur (ROME, O\*NET), ajusté avec ce que la data room donne.
- `a_moyen(metier)` est la moyenne des notes des tâches de référence du métier.
- `taux_capture_prudent` : 40 % par défaut avant rachat.

L'estimation est toujours donnée en trois scénarios et affichée comme une hypothèse.

## 5. MOIC

Modèle de rachat simplifié, sur un horizon `n` (5 ans par défaut).

```
prix               = EBITDA_retraite × multiple_entree
fonds_propres      = prix + frais − dette
EBITDA_sortie      = EBITDA_retraite × (1 + croissance)^n + gain_IA_annee_n − perte_dependance
valeur_sortie      = EBITDA_sortie × multiple_sortie
dette_nette_sortie = dette − remboursements_cumules − tresorerie_accumulee
MOIC               = (valeur_sortie − dette_nette_sortie) / fonds_propres
```

- `gain_IA_annee_n` : somme des `valeur_nette` avec une montée en charge sur 3 ans (30 %, 70 %, 100 %).
- `perte_dependance` : part de marge perdue au départ du cédant, tirée du score de dépendance (section 6).
- `multiple_sortie` est égal au multiple d'entrée par défaut. Ne jamais supposer une hausse du multiple dans le scénario central.

Le rapport sépare trois sources de MOIC : désendettement, croissance, gain IA. Cela montre quelle part de la thèse repose sur l'IA.

### EBITDA retraité

Retraitements appliqués, chacun listé et justifié dans le rapport :

- rémunération du dirigeant ramenée à un niveau de marché ;
- charges et produits exceptionnels retirés ;
- loyers versés à une société du dirigeant ramenés au prix de marché ;
- charges personnelles passées dans l'entreprise retirées.

Les comptes publics ne permettent qu'une partie de ces retraitements. Ceux qui demandent la data room sont marqués « à confirmer ».

## 6. Score de dépendance au dirigeant

De 0 (aucune dépendance) à 100.

| Critère | Mesure | Poids |
|---|---|---|
| Concentration clients | Part du chiffre d'affaires des 3 premiers clients | 25 |
| Relation commerciale | Part des clients suivis par le dirigeant lui-même | 25 |
| Revenu récurrent | Part du chiffre d'affaires sous contrat ou répété (compte à rebours : plus il y en a, moins il y a de dépendance) | 15 |
| Savoir non écrit | Part des processus sans procédure | 15 |
| Personne unique | Part des tâches que seul le dirigeant sait faire | 10 |
| Équipe d'encadrement | Existence d'un second capable de tenir l'entreprise | 10 |

Avant rachat, les critères sans donnée reçoivent la valeur prudente (dépendance forte) et sont marqués « à confirmer en data room ».

```
perte_dependance = marge_brute × part_exposee × (score / 100) × taux_de_perte
```

`taux_de_perte` : 30 % par défaut. C'est le paramètre le moins fondé du modèle ; il doit être ajusté par le repreneur dossier par dossier.

## 7. MOATs

Chaque MOAT reçoit une note de 0 à 3 et les faits qui la fondent.

| MOAT | Indices dans les comptes | Indices en data room |
|---|---|---|
| Coûts de changement | Faible rotation du chiffre d'affaires | Ancienneté des clients, contrats |
| Échelle locale | Marge supérieure à la médiane du secteur | Part de marché locale |
| Réglementaire | — | Agréments, habilitations, cartes professionnelles |
| Marque et réputation | Marge brute stable | Part de clients venus par recommandation |
| Savoir-faire | Productivité par salarié | Ancienneté, procédés |
| Emplacement, actifs | Immobilisations | Baux, exclusivités |
| **Données** | Non visible dans les comptes | Voir grille ci-dessous |

### MOAT de données

Six critères notés de 0 à 3.

| Critère | Question |
|---|---|
| Exclusivité | Un concurrent peut-il obtenir les mêmes données |
| Profondeur | Combien d'années d'historique |
| Structure | Les données sont-elles dans une base, ou dans des fichiers et des têtes |
| Fraîcheur | Sont-elles alimentées en continu |
| Utilité IA | Servent-elles directement un cas d'usage chiffré dans le scoring |
| Droits | L'entreprise a-t-elle le droit de les exploiter (contrats, données personnelles) |

Un MOAT de données ne compte que si « utilité IA » et « droits » valent au moins 2. Des données abondantes mais inexploitables ne protègent rien.

## 8. Recalibrage par la mesure

E7.4 enregistre, pour chaque tâche confiée à un agent :

- le temps humain réellement passé (validation, correction, exceptions) ;
- le coût réel des modèles ;
- le taux d'acceptation sans correction.

Chaque mois, le moteur compare prévu et réalisé. Les écarts mettent à jour `part_liberee` et `cout_run` par type de tâche. Les nouvelles valeurs servent aux estimations suivantes, avant comme après rachat.

## 9. Leviers autres que le temps

Les sections 1 à 3 chiffrent le temps économisé. Les agents créent de la valeur par d'autres voies, décrites dans `docs/references/agents.md`, section 5. Chacune a sa formule et sa règle de prudence.

### Leviers de coût

```
gain_sous_traitance = montant_achete_an × part_reprise
gain_erreurs        = (avoirs_an + cout_reprises_an) × part_evitee
gain_financier      = penalites_evitees_an + escomptes_obtenus_an
```

Comptés dans le scénario central si l'historique chiffré existe dans les comptes ou la base de gestion. `part_evitee` démarre à une valeur prudente et se recalibre par la mesure.

### Leviers de trésorerie

```
tresorerie_liberee_clients = chiffre_affaires_an / 365 × jours_de_reglement_gagnes
tresorerie_liberee_stock   = stock_moyen × part_de_stock_reduite
```

Ces montants n'entrent pas dans l'EBITDA. Ils réduisent `dette_nette_sortie` dans le calcul du MOIC, une seule fois. Le gain récurrent se limite aux intérêts économisés.

### Leviers de chiffre d'affaires

```
gain_delai_reponse = devis_an × hausse_taux_transformation × panier_moyen × taux_marge_brute
gain_couverture    = dossiers_non_relances_an × taux_de_succes_relance × valeur_moyenne × taux_marge_brute
```

**Hors scénario central.** Ils sont affichés dans une ligne séparée, « potentiel non compté », et n'entrent dans le central qu'après mesure réelle sur l'entreprise. Le scénario haut peut les inclure, en le disant.

### Dépendance au dirigeant

Quand une SOP en service reprend des tâches que seul le dirigeant savait faire, les critères « savoir non écrit » et « personne unique » du score (section 6) baissent. Le score recalculé réduit `perte_dependance`. C'est un gain de risque, affiché séparément du gain d'EBITDA.

### Éviter le double compte

Un même effet ne se compte qu'une fois. Si une relance plus rapide réduit le temps de la comptable et accélère l'encaissement, le temps va en EBITDA par la voie de capture, et l'encaissement va en trésorerie. Le moteur refuse qu'un même levier soit déclaré par deux SOPs sur les mêmes tâches.

### Décomposition affichée

Tout rapport de valeur sépare cinq lignes : temps, autres coûts, trésorerie, chiffre d'affaires non compté, réduction du risque de dépendance.
