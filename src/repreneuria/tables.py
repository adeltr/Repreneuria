"""Déclare toutes les tables du projet : à importer avant de lire `Base.metadata`."""

import repreneuria.apres_rachat.tables  # noqa: F401
from repreneuria.coeur.modeles import tables as modeles
from repreneuria.coeur.organisation import tables as organisation
from repreneuria.design_orga import tables as design
from repreneuria.donnees.pilote import tables as pilote
from repreneuria.donnees.reel import metiers
from repreneuria.donnees.systemes import tables as systemes
from repreneuria.echelle import tables as echelle
from repreneuria.execution import tables as execution
from repreneuria.sops import tables as sops

__all__ = [
    "design",
    "echelle",
    "execution",
    "metiers",
    "modeles",
    "organisation",
    "pilote",
    "sops",
    "systemes",
]
