"""Part d'un gain de temps qui se retrouve dans le résultat."""

from repreneuria.coeur.valeur.donnees import TacheValeur
from repreneuria.coeur.valeur.parametres import NomScenario, Parametres


def taux(tache: TacheValeur, scenario: NomScenario, parametres: Parametres) -> float:
    return parametres.taux_capture[tache.voie_capture][scenario]


def est_comptee(tache: TacheValeur) -> bool:
    """Sans confirmation humaine, un gain de temps ne vaut rien."""
    return tache.capture_confirmee
