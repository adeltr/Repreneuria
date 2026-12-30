"""La prévision vient du code : elle suit la saison et amortit la tendance."""

import pytest

from repreneuria.execution.agents.previsions import SerieTropCourte, prevoir

SAISON = [80, 90, 100, 110, 120, 130, 100, 60, 110, 120, 100, 80]


def test_une_saison_stable_se_repete() -> None:
    assert prevoir([float(x) for x in SAISON * 3]) == pytest.approx(SAISON, rel=0.02)


def test_la_tendance_est_amortie() -> None:
    croissance = [100 * 1.01**i for i in range(36)]
    prevue = prevoir(croissance)[-1]
    assert croissance[-1] < prevue < 100 * 1.01**47


@pytest.mark.parametrize("serie", [[1.0] * 23, [1.0] * 30 + [0.0]])
def test_refuse_une_serie_insuffisante(serie: list[float]) -> None:
    with pytest.raises(SerieTropCourte):
        prevoir(serie)
