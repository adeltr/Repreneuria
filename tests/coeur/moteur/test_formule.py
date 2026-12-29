"""Port de `formula.test.ts`, plus le confinement de l'évaluateur maison."""

import pytest

from repreneuria.coeur.moteur.erreurs import ErreurFormule
from repreneuria.coeur.moteur.formule import dependances, evaluer


def test_arithmetique() -> None:
    assert evaluer("REVENUE - COGS - OPEX", {"REVENUE": 120, "COGS": 80, "OPEX": 22}) == 18


def test_puissance() -> None:
    valeurs = {"ARR": 100, "NRR": 1.1, "HOLD_YEARS": 2}
    assert evaluer("ARR * NRR ^ HOLD_YEARS", valeurs) == pytest.approx(121)


def test_priorites() -> None:
    assert evaluer("-2 ^ 2", {}) == -4
    assert evaluer("2 ^ 3 ^ 2", {}) == 512
    assert evaluer("(1 + 2) * 3 - 4 / 2", {}) == 7


def test_dependances() -> None:
    assert dependances("ARR * NRR ^ HOLD_YEARS") == ("ARR", "HOLD_YEARS", "NRR")


@pytest.mark.parametrize("formule", ["A / B", "9 ^ 9 ^ 9", "(-8) ^ 0.5", "B ^ -1"])
def test_resultat_non_fini(formule: str) -> None:
    with pytest.raises(ErreurFormule, match="non fini"):
        evaluer(formule, {"A": 1, "B": 0})


@pytest.mark.parametrize(
    "formule",
    [
        "abs(A)",
        "__import__('os')",
        "A.real",
        "A[0]",
        "A ** 2",
        "A // 2",
        "A if A else A",
        "A and A",
        "1j",
        "True",
        "[A]",
        "A, A",
        "A # x",
        "lambda: A",
        "",
        "A +",
        "(" * 400 + "A" + ")" * 400,
        "+" * 1001,
    ],
)
def test_refuse_tout_le_reste(formule: str) -> None:
    with pytest.raises(ErreurFormule):
        evaluer(formule, {"A": 1.0})


def test_nom_inconnu() -> None:
    with pytest.raises(ErreurFormule, match="B"):
        evaluer("A + B", {"A": 1})
