"""Port de `base.test.ts`."""

import pytest

from repreneuria.coeur.vocabulaire import socle


@pytest.mark.parametrize(
    "code",
    [
        "EBITDA_ENTRY",
        "EBITDA_EXIT",
        "ENTRY_MULTIPLE",
        "EXIT_MULTIPLE",
        "NET_DEBT_ENTRY",
        "NET_DEBT_EXIT",
        "EQUITY_ENTRY",
        "EQUITY_EXIT",
        "MOIC",
        "HOLD_YEARS",
        "FCF_ANNUAL",
    ],
)
def test_couvre_le_pont_en_deux_points(code: str) -> None:
    assert code in socle.METRIQUES


def test_chaque_code_a_une_unite() -> None:
    assert len(socle.METRIQUES) == 21
    assert all(meta.unite in socle.UNITES for meta in socle.METRIQUES.values())


def test_expansion_de_multiple_n_est_pas_un_levier() -> None:
    assert "MULTIPLE_EXPANSION" not in socle.CATEGORIES_LEVIERS


def test_types_de_delta() -> None:
    assert socle.TYPES_DELTA == ("absolute", "percent")
