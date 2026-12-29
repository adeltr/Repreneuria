"""Simulation : le résolveur, après application des hypothèses et des leviers validés.

Limite reprise de l'origine : les leviers sur une même métrique s'appliquent l'un après
l'autre, sans interaction modélisée. Tout rapport le mentionne.
"""

from collections.abc import Iterable

from repreneuria.coeur.domaine.modeles import Levier, Metrique, ResultatDeScenario, Scenario
from repreneuria.coeur.moteur.erreurs import ErreurMoteur, LevierNonValide, ValeurManquante
from repreneuria.coeur.moteur.resolveur import par_code, resoudre


def _entree(index: dict[str, Metrique], code: str, demandeur: str) -> Metrique:
    metrique = index.get(code)
    if metrique is None:
        raise ErreurMoteur(f"{demandeur} vise une métrique absente : {code}")
    if metrique.est_calculee:
        raise ErreurMoteur(f"{demandeur} vise une métrique calculée : {code}")
    return metrique


def simuler(
    scenario: Scenario, metriques: Iterable[Metrique], leviers: Iterable[Levier]
) -> list[ResultatDeScenario]:
    index = par_code(metriques)
    leviers_par_id = {levier.id: levier for levier in leviers}

    for hypothese in scenario.hypotheses:
        cible = _entree(index, hypothese.code_metrique, "L'hypothèse")
        index[cible.code] = cible.model_copy(update={"valeur": hypothese.valeur})

    for application in scenario.leviers:
        levier = leviers_par_id.get(application.levier_id)
        if levier is None:
            raise ErreurMoteur(f"Levier inconnu : {application.levier_id}")
        if levier.statut != "valide":
            raise LevierNonValide(
                f"Levier « {levier.libelle} » non validé par un analyste : simulation refusée"
            )
        cible = _entree(index, levier.code_metrique, f"Le levier « {levier.libelle} »")
        if cible.valeur is None:
            raise ValeurManquante(
                f"Valeur manquante : {cible.code} (visée par le levier « {levier.libelle} »)"
            )
        valeur = (
            cible.valeur * (1 + application.delta)
            if application.type_delta == "percent"
            else cible.valeur + application.delta
        )
        index[cible.code] = cible.model_copy(update={"valeur": valeur})

    return [
        ResultatDeScenario(scenario_id=scenario.id, code_metrique=code, valeur=valeur)
        for code, valeur in resoudre(index.values()).items()
    ]
