"""Entrée d'une proposition dans l'analyse : toujours une hypothèse, jamais validée."""

from collections.abc import Callable
from datetime import date

from repreneuria.coeur.copilote.proposition import Proposition
from repreneuria.coeur.domaine.modeles import CauseRacine, Levier


def ingerer(
    proposition: Proposition,
    nouvel_id: Callable[[], str],
    aujourd_hui: Callable[[], date] = date.today,
) -> tuple[list[Levier], list[CauseRacine]]:
    leviers = [
        Levier(**p.model_dump(), id=nouvel_id(), source="modele", statut="hypothese")
        for p in proposition.leviers
    ]
    causes = [
        CauseRacine(**p.model_dump(), id=nouvel_id(), source="modele", cree_le=aujourd_hui())
        for p in proposition.causes
    ]
    return leviers, causes
