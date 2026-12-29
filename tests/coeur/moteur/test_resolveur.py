"""Port de `resolver.test.ts`."""

from uuid import UUID

import pytest

from repreneuria.coeur.domaine.modeles import Metrique
from repreneuria.coeur.moteur.erreurs import ErreurMoteur, ValeurManquante
from repreneuria.coeur.moteur.resolveur import resoudre


def m(code: str, valeur: float | None, formule: str | None = None) -> Metrique:
    return Metrique(
        id=code,
        entreprise_id=UUID(int=1),
        code=code,
        libelle=code,
        unite="currency",
        formule=formule,
        valeur=valeur,
    )


def test_metriques_enchainees() -> None:
    valeurs = resoudre(
        [
            m("ARR", 100),
            m("GROSS_CHURN", 0.12),
            m("EXPANSION_RATE", 0.07),
            m("HOLD_YEARS", 4),
            m("ARR_EXIT", None, "ARR * NRR ^ HOLD_YEARS"),
            m("NRR", None, "1 + EXPANSION_RATE - GROSS_CHURN"),
        ]
    )
    assert valeurs["NRR"] == pytest.approx(0.95, abs=1e-10)
    assert valeurs["ARR_EXIT"] == pytest.approx(100 * 0.95**4, abs=1e-6)


def test_dependance_sans_valeur() -> None:
    with pytest.raises(ValeurManquante, match=r"EXPANSION_RATE \(demandée par NRR\)"):
        resoudre([m("NRR", None, "1 + EXPANSION_RATE - GROSS_CHURN")])


def test_code_en_double() -> None:
    with pytest.raises(ErreurMoteur, match="double"):
        resoudre([m("ARR", 1), m("ARR", 2)])
