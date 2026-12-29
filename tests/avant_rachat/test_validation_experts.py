"""Confrontation à des chiffres publiés par des tiers (docs/references/validation-experts.md)."""

import pytest

from repreneuria.avant_rachat.parametres import parametres_screening
from repreneuria.coeur.gabarits.generique import GABARIT
from tests.coeur.outils import ENTREPRISE, jouer


def test_le_moteur_retrouve_le_multiple_de_l_etude_ey() -> None:
    """France Invest / EY, 232 LBO cédés entre 2019 et 2024.

    Entrée 8,8x, sortie 12,1x, valeur d'entreprise de 100 à 273, dette de 3,6x l'EBE qui
    augmente de 49 %. L'étude mesure des titres passés de 100 à 359.
    """
    ebe_entree, ebe_sortie = 100 / 8.8, 273 / 12.1
    dette = 3.6 * ebe_entree
    metriques = GABARIT.instancier(
        ENTREPRISE,
        {
            "REVENUE": ebe_entree,
            "COGS": 0,
            "OPEX": 0,
            "REVENUE_GROWTH": ebe_sortie / ebe_entree - 1,
            "OPEX_GROWTH": 0,
            "DSO": 0,
            "DIO": 0,
            "DPO": 0,
            "ENTRY_MULTIPLE": 8.8,
            "EXIT_MULTIPLE": 12.1,
            "HOLD_YEARS": 1,
            "NET_DEBT_ENTRY": dette,
            "FCF_ANNUAL": -0.49 * dette,
        },
    )
    assert jouer(metriques)["MOIC"] == pytest.approx(3.59, abs=0.03)


def test_multiple_par_defaut_dans_la_pratique_des_petites_operations() -> None:
    """6,2x à l'entrée sous 50 M€ (EY) ; 5,9x pour C2AI, distributeur racheté en 2025."""
    c2ai = (8_700 - 272) / 1_423
    assert c2ai == pytest.approx(5.92, abs=0.01)
    assert abs(parametres_screening().multiple - 6.2) < 0.5
    assert abs(parametres_screening().multiple - c2ai) < 0.5
