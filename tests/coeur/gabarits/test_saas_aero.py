"""Port de `scenario.test.ts`, `saas.test.ts` et `aero.test.ts`.

Les MOIC de référence ont été produits par l'original TypeScript (Valuecreation, a926582).
"""

import pytest

from repreneuria.coeur.gabarits import aero, saas
from repreneuria.coeur.moteur.erreurs import ErreurMoteur, LevierNonValide
from repreneuria.coeur.moteur.resolveur import resoudre
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from tests.coeur.outils import ENTREPRISE, jouer, levier

SAAS = saas.GABARIT.instancier(
    ENTREPRISE,
    {
        "ARR": 100,
        "GROSS_CHURN": 0.10,
        "EXPANSION_RATE": 0.12,
        "EBITDA_MARGIN": 0.20,
        "ENTRY_MULTIPLE": 8,
        "EXIT_MULTIPLE": 8,
        "HOLD_YEARS": 4,
        "NET_DEBT_ENTRY": 60,
        "FCF_ANNUAL": 8,
    },
)
AERO = aero.GABARIT.instancier(
    ENTREPRISE,
    {
        "REVENUE": 500,
        "EBITDA_MARGIN": 0.12,
        "BOOK_TO_BILL": 1.06,
        "FIXED_PRICE_SHARE": 0.60,
        "COST_OVERRUN_RATE": 0.03,
        "ENTRY_MULTIPLE": 9,
        "EXIT_MULTIPLE": 9,
        "HOLD_YEARS": 5,
        "NET_DEBT_ENTRY": 300,
        "FCF_ANNUAL": 25,
    },
)
ATTRITION = levier("RETENTION", "GROSS_CHURN", -0.02)


def identique(valeur: float) -> object:
    return pytest.approx(valeur, abs=1e-9, rel=0)


def test_moic_identiques_a_l_original() -> None:
    assert jouer(SAAS)["MOIC"] == identique(1.4518914560000002)
    assert jouer(SAAS, ATTRITION)["MOIC"] == identique(1.5917736960000004)
    relatif = levier("RETENTION", "GROSS_CHURN", -0.5, "percent")
    assert jouer(SAAS, relatif)["MOIC"] == identique(1.8172736160000005)
    for multiple, moic in ((7.0, 1.3578019840000004), (9.0, 1.8257454080000004)):
        resultat = jouer(SAAS, ATTRITION, hypotheses={"EXIT_MULTIPLE": multiple})
        assert resultat["MOIC"] == identique(moic)
    assert jouer(AERO)["MOIC"] == identique(1.8301897504933335)
    depassement = levier("PROGRAM_EXECUTION", "COST_OVERRUN_RATE", -0.015)
    assert jouer(AERO, depassement)["MOIC"] == identique(2.056015316713334)
    contrats = levier("CONTRACT_MIX", "FIXED_PRICE_SHARE", -0.15)
    assert jouer(AERO, contrats)["MOIC"] == identique(1.9431025336033334)


def test_refuse_un_levier_non_valide() -> None:
    with pytest.raises(LevierNonValide, match="non validé"):
        jouer(SAAS, levier("RETENTION", "GROSS_CHURN", -0.02, statut="hypothese"))


def test_refuse_de_viser_une_metrique_calculee_ou_absente() -> None:
    with pytest.raises(ErreurMoteur, match="calculée : NRR"):
        jouer(SAAS, levier("RETENTION", "NRR", 0.1))
    with pytest.raises(ErreurMoteur, match="absente : DSO"):
        jouer(SAAS, levier("WC_DSO", "DSO", -5))
    with pytest.raises(ErreurMoteur, match="calculée : MOIC"):
        jouer(SAAS, hypotheses={"MOIC": 3})


def test_attrition_se_propage() -> None:
    resultat = jouer(SAAS, ATTRITION)
    assert resultat["NRR"] == pytest.approx(1.04, abs=1e-10)
    assert resultat["ARR_EXIT"] == pytest.approx(100 * 1.04**4, abs=1e-4)


def test_delta_relatif() -> None:
    resultat = jouer(SAAS, levier("RETENTION", "GROSS_CHURN", -0.5, "percent"))
    assert resultat["GROSS_CHURN"] == pytest.approx(0.05, abs=1e-10)


def test_sensibilite_au_multiple_de_sortie() -> None:
    m7, m8, m9 = (
        jouer(SAAS, ATTRITION, hypotheses={"EXIT_MULTIPLE": x})["MOIC"] for x in (7, 8, 9)
    )
    assert m7 < m8 < m9


def test_chaine_saas() -> None:
    v = resoudre(SAAS)
    assert v["NRR"] == pytest.approx(1.02, abs=1e-10)
    assert v["ARR_EXIT"] == pytest.approx(100 * 1.02**4, abs=1e-4)
    assert v["EBITDA_EXIT"] == pytest.approx(v["ARR_EXIT"] * 0.2)
    assert v["EQUITY_ENTRY"] == pytest.approx(100)
    assert v["MOIC"] == pytest.approx((v["EBITDA_EXIT"] * 8 - 28) / 100)


def test_codes_saas_dans_le_vocabulaire() -> None:
    assert {m.code for m in SAAS} <= set(vocabulaire_actif("saas").metriques)


def test_chaine_aero() -> None:
    v = resoudre(AERO)
    ca_sortie = 500 * 1.06**5
    assert v["REVENUE_EXIT"] == pytest.approx(ca_sortie, abs=1e-4)
    assert v["EBITDA_MARGIN_EXIT"] == pytest.approx(0.102, abs=1e-10)
    assert v["EBITDA_ENTRY"] == pytest.approx(60)
    assert v["EBITDA_EXIT"] == pytest.approx(ca_sortie * 0.102, abs=1e-4)
    assert v["EQUITY_ENTRY"] == pytest.approx(240)
    assert v["MOIC"] == pytest.approx((ca_sortie * 0.102 * 9 - 175) / 240, abs=1e-4)


def test_codes_aero_dans_le_vocabulaire() -> None:
    assert {m.code for m in AERO} <= set(vocabulaire_actif("aero").metriques)


def test_levier_depassements() -> None:
    resultat = jouer(AERO, levier("PROGRAM_EXECUTION", "COST_OVERRUN_RATE", -0.015))
    assert resultat["EBITDA_MARGIN_EXIT"] == pytest.approx(0.111, abs=1e-6)
    assert resultat["EBITDA_EXIT"] == pytest.approx(500 * 1.06**5 * 0.111, abs=1e-4)


def test_levier_mix_de_contrats() -> None:
    resultat = jouer(AERO, levier("CONTRACT_MIX", "FIXED_PRICE_SHARE", -0.15))
    assert resultat["EBITDA_MARGIN_EXIT"] == pytest.approx(0.1065, abs=1e-6)
