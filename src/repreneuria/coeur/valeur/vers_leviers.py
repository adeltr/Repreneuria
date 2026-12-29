"""Conversion de la valeur des tâches en leviers du moteur de scénarios.

Un levier regroupe les tâches d'un même processus qui pèsent sur la même métrique. Les
tâches dont la voie de capture est confirmée forment un levier `valide` ; les autres
forment un levier `hypothese`, que le moteur refuse. Aucun MOIC n'est calculé ici.
"""

from collections import defaultdict
from collections.abc import Iterable

from repreneuria.coeur.domaine.modeles import Levier
from repreneuria.coeur.domaine.types import Effort, StatutLevier
from repreneuria.coeur.valeur.controle import groupe_de_comptes
from repreneuria.coeur.valeur.leviers import LevierDeclare, refuser_double_compte
from repreneuria.coeur.valeur.parametres import NomScenario, Parametres
from repreneuria.coeur.valeur.valeur import ValeurTache, Valorisation

CATEGORIE_PAR_METRIQUE = {"OPEX": "COST_OPS", "COGS": "COST_PROCUREMENT"}


def montee_en_charge(duree_annees: float, parametres: Parametres) -> float:
    """Part du gain annuel atteinte à la sortie."""
    annees = int(duree_annees)
    if annees < 1:
        return 0.0
    return parametres.montee_en_charge[min(annees, len(parametres.montee_en_charge)) - 1]


def _metrique(valeur: ValeurTache, parametres: Parametres) -> str:
    compte = groupe_de_comptes(valeur.tache.compte or "", parametres)[0]
    for prefixe, metrique in parametres.metrique_par_prefixe.items():
        if compte.startswith(prefixe):
            return metrique
    raise ValueError(f"Aucune métrique pour le compte {compte} ({valeur.tache.libelle})")


def _effort(taches: list[ValeurTache], parametres: Parametres) -> Effort:
    jours = sum(t.tache.effort_jours or 0 for t in taches)
    if any(t.tache.effort_jours is None for t in taches) or jours > parametres.effort_jours.moyen:
        return "eleve"
    return "faible" if jours <= parametres.effort_jours.faible else "moyen"


def _detail(valeur: ValeurTache, scenario: NomScenario, parametres: Parametres) -> str:
    montants = valeur.potentiel[scenario]
    assert valeur.mode is not None
    libere = parametres.part_liberee[valeur.mode][scenario]
    capture = parametres.taux_capture[valeur.tache.voie_capture][scenario]
    return (
        f"{valeur.tache.libelle} : {valeur.cout_an:.0f} € x {libere:.3g} libéré x {capture:.3g} "
        f"({valeur.tache.voie_capture}) - {montants.cout_fonctionnement:.0f} € "
        f"= {montants.valeur_nette:.0f} €"
    )


def leviers_des_taches(
    valorisation: Valorisation, scenario: NomScenario, duree: float, parametres: Parametres
) -> list[Levier]:
    groupes: dict[tuple[str, str, StatutLevier], list[ValeurTache]] = defaultdict(list)
    for valeur in valorisation.taches:
        if valeur.potentiel[scenario].gain_brut <= 0:
            continue
        # Du temps rendu à la vente ne vaut que par le chiffre d'affaires qu'il produit :
        # il reste une hypothèse jusqu'à sa mesure.
        compte = valeur.est_comptee and valeur.tache.voie_capture != "reaffectation_vente"
        statut: StatutLevier = "valide" if compte else "hypothese"
        processus = valeur.tache.processus or "Sans processus"
        groupes[processus, _metrique(valeur, parametres), statut].append(valeur)

    facteur = montee_en_charge(duree, parametres)
    leviers = []
    for (processus, metrique, statut), taches in groupes.items():
        nette = sum(t.potentiel[scenario].valeur_nette for t in taches)
        details = " ; ".join(_detail(t, scenario, parametres) for t in taches)
        leviers.append(
            Levier(
                id=f"taches:{processus}:{metrique}:{statut}",
                noeud_id=metrique,
                libelle=f"{processus} : temps libéré par les agents",
                mecanisme=f"{len(taches)} tâche(s) reprises ou assistées par des agents",
                categorie=CATEGORIE_PAR_METRIQUE[metrique],
                code_metrique=metrique,
                delta_attendu=-nette * facteur,
                type_delta="absolute",
                delai_impact_jours=parametres.delai_impact_jours,
                effort=_effort(taches, parametres),
                confiance=min(t.tache.confiance for t in taches),
                base_confiance=f"{details}. Montée en charge : {facteur:.0%}.",
                source="analyste",
                statut=statut,
            )
        )
    return leviers


def leviers_declares(
    declares: Iterable[LevierDeclare],
    valorisation: Valorisation,
    duree: float,
    parametres: Parametres,
) -> list[Levier]:
    declares = list(declares)
    refuser_double_compte(declares, valorisation)
    facteur = montee_en_charge(duree, parametres)
    return [
        Levier(
            id=f"declare:{d.cle}",
            noeud_id=d.METRIQUE,
            libelle=d.libelle,
            mecanisme=type(d).__name__,
            categorie=d.CATEGORIE,
            code_metrique=d.METRIQUE,
            delta_attendu=d.delta() * facteur,
            type_delta=d.TYPE_DELTA,
            delai_impact_jours=parametres.delai_impact_jours,
            effort="moyen",
            confiance=d.confiance,
            base_confiance=f"{d.origine_chiffres}. Montée en charge : {facteur:.0%}.",
            source="analyste",
            statut="valide" if d.confirme and d.EST_COMPTABLE else "hypothese",
        )
        for d in declares
    ]
