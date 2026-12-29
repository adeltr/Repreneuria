"""Tri topologique des dépendances."""

from collections.abc import Iterable, Mapping

from repreneuria.coeur.moteur.erreurs import CycleDetecte


def trier(liens: Mapping[str, Iterable[str]]) -> list[str]:
    """Place chaque nœud après ses dépendances. Un cycle lève une erreur avec son chemin."""
    ordre: list[str] = []
    termines: set[str] = set()

    def visiter(noeud: str, chemin: tuple[str, ...]) -> None:
        if noeud in termines:
            return
        if noeud in chemin:
            cycle = " -> ".join((*chemin[chemin.index(noeud) :], noeud))
            raise CycleDetecte(f"Cycle de dépendances : {cycle}")
        for dependance in liens.get(noeud, ()):
            visiter(dependance, (*chemin, noeud))
        termines.add(noeud)
        ordre.append(noeud)

    for noeud in liens:
        visiter(noeud, ())
    return ordre
