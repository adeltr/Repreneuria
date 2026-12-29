"""Port de `graph.test.ts`."""

import pytest

from repreneuria.coeur.moteur.erreurs import CycleDetecte
from repreneuria.coeur.moteur.graphe import trier


def test_dependances_avant_dependants() -> None:
    ordre = trier({"MOIC": ["EQUITY_EXIT", "EQUITY_ENTRY"], "EQUITY_EXIT": [], "EQUITY_ENTRY": []})
    assert ordre[-1] == "MOIC"


def test_cycle_avec_son_chemin() -> None:
    with pytest.raises(CycleDetecte, match="A -> B -> A"):
        trier({"A": ["B"], "B": ["A"]})
