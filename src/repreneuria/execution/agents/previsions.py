"""Prévision d'une série mensuelle : tendance amortie et saison, sans modèle.

Comparée le 30 décembre 2026 à TimesFM 2.5 sur 120 séries réelles : voir
`docs/references/outils-et-licences.md`.
"""

from collections.abc import Sequence
from math import exp, log
from statistics import fmean, linear_regression

MOIS_MINIMUM = 24  # deux années : sans elles, une saison ne se distingue pas du hasard
MOIS_LUS = 48
AMORTI = 0.5  # une tendance passée ne se prolonge jamais entièrement


class SerieTropCourte(ValueError):
    """Moins de deux ans de mois, ou une valeur nulle ou négative."""


def prevoir(serie: Sequence[float], mois: int = 12) -> list[float]:
    """Les `mois` suivants. `serie` : un total par mois, du plus ancien au plus récent."""
    if len(serie) < MOIS_MINIMUM or min(serie) <= 0:
        raise SerieTropCourte(f"Il faut {MOIS_MINIMUM} mois de valeurs positives")
    y = [log(x) for x in serie[-MOIS_LUS:]]
    n = len(y)
    pente, origine = linear_regression(range(n), y)
    ecarts = [v - origine - pente * i for i, v in enumerate(y)]
    saison = [fmean(ecarts[j] for j in range(n) if j % 12 == i) for i in range(12)]
    niveau = fmean(y[i] - saison[i % 12] for i in range(n - 6, n))
    return [exp(niveau + AMORTI * pente * (k + 1) + saison[(n + k) % 12]) for k in range(mois)]
