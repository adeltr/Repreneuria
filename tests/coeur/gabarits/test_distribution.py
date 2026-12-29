import pytest

from repreneuria.coeur.gabarits.commun import EntreesInvalides
from repreneuria.coeur.gabarits.distribution import GABARIT
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from tests.coeur.outils import ENTREPRISE, jouer, levier

ENTREES: dict[str, float] = {
    "REVENUE": 36500,
    "COGS": 25550,
    "OPEX": 8950,
    "REVENUE_GROWTH": 0,
    "OPEX_GROWTH": 0,
    "DSO": 60,
    "DIO": 50,
    "DPO": 40,
    "ENTRY_MULTIPLE": 5,
    "EXIT_MULTIPLE": 5,
    "HOLD_YEARS": 5,
    "NET_DEBT_ENTRY": 4000,
    "FCF_ANNUAL": 500,
}
METRIQUES = GABARIT.instancier(ENTREPRISE, ENTREES)


def test_pont_calcule_a_la_main() -> None:
    v = jouer(METRIQUES)
    assert v["EBITDA_ENTRY"] == 2000  # 36 500 - 25 550 - 8 950
    assert v["WORKING_CAPITAL"] == pytest.approx(6000 + 3500 - 2800)
    assert v["EQUITY_ENTRY"] == 6000  # 2 000 x 5 - 4 000
    assert v["NET_DEBT_EXIT"] == pytest.approx(1500)
    assert v["MOIC"] == pytest.approx(8500 / 6000)


def test_un_gain_de_cout_ne_change_pas_le_prix_d_entree() -> None:
    v = jouer(METRIQUES, levier("COST_OPS", "OPEX", -300))
    assert v["EQUITY_ENTRY"] == 6000
    assert v["EBITDA_EXIT"] == pytest.approx(2300)
    assert v["MOIC"] == pytest.approx((2300 * 5 - 1500) / 6000)


def test_dix_jours_de_dso_liberent_de_la_tresorerie_pas_de_l_ebitda() -> None:
    v = jouer(METRIQUES, levier("WC_DSO", "DSO", -10))
    assert v["EBITDA_EXIT"] == pytest.approx(2000)
    assert v["NET_DEBT_EXIT"] == pytest.approx(500)  # 36 500 / 365 x 10 = 1 000


def test_codes_dans_le_vocabulaire() -> None:
    assert {m.code for m in METRIQUES} <= set(vocabulaire_actif("distribution").metriques)


def test_entrees_manquantes_ou_inconnues() -> None:
    with pytest.raises(EntreesInvalides, match=r"\['OPEX'\].*\['BIDON'\]"):
        autres = {k: v for k, v in ENTREES.items() if k != "OPEX"}
        GABARIT.instancier(ENTREPRISE, {**autres, "BIDON": 1})
