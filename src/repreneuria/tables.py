"""Déclare toutes les tables du projet : à importer avant de lire `Base.metadata`."""

from repreneuria.coeur.modeles import tables as modeles
from repreneuria.coeur.organisation import tables as organisation
from repreneuria.donnees.pilote import tables as pilote
from repreneuria.donnees.reel import metiers
from repreneuria.donnees.systemes import tables as systemes

__all__ = ["metiers", "modeles", "organisation", "pilote", "systemes"]
