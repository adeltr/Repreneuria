"""Gabarits disponibles par secteur."""

from collections.abc import Mapping

from repreneuria.coeur.gabarits import aero, distribution, generique, saas
from repreneuria.coeur.gabarits.commun import Gabarit

GABARITS: Mapping[str, Gabarit] = {
    gabarit.secteur: gabarit
    for gabarit in (generique.GABARIT, saas.GABARIT, aero.GABARIT, distribution.GABARIT)
}


def gabarit_du_secteur(secteur: str) -> Gabarit:
    if secteur not in GABARITS:
        raise ValueError(f"Aucun gabarit pour le secteur : {secteur}")
    return GABARITS[secteur]
