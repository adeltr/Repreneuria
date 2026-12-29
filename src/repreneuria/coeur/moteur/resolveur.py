"""Calcul de toutes les métriques, dans l'ordre de leurs dépendances."""

from collections.abc import Iterable

from repreneuria.coeur.domaine.modeles import Metrique
from repreneuria.coeur.moteur.erreurs import ErreurMoteur, ValeurManquante
from repreneuria.coeur.moteur.formule import dependances, evaluer
from repreneuria.coeur.moteur.graphe import trier


def par_code(metriques: Iterable[Metrique]) -> dict[str, Metrique]:
    index: dict[str, Metrique] = {}
    for metrique in metriques:
        if metrique.code in index:
            raise ErreurMoteur(f"Métrique en double : {metrique.code}")
        index[metrique.code] = metrique
    return index


def resoudre(metriques: Iterable[Metrique]) -> dict[str, float]:
    index = par_code(metriques)
    liens = {code: dependances(m.formule) if m.formule else () for code, m in index.items()}
    valeurs: dict[str, float] = {}
    for code in trier(liens):
        metrique = index.get(code)
        if metrique is None:
            continue  # signalée par la métrique qui la demande
        if metrique.formule is None:
            if metrique.valeur is not None:
                valeurs[code] = metrique.valeur
            continue
        for dependance in liens[code]:
            if dependance not in valeurs:
                raise ValeurManquante(f"Valeur manquante : {dependance} (demandée par {code})")
        valeurs[code] = evaluer(metrique.formule, valeurs)
    return valeurs
