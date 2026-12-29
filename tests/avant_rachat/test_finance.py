from datetime import date

import pytest

from repreneuria.avant_rachat.finance import (
    AnalyseFinanciere,
    ComptesInexploitables,
    Retraitement,
    analyser,
    lire_exercice,
)
from tests.avant_rachat.outils import TROIS_ANS, comptes

LU_LE = date(2025, 6, 1)


def analyse(*exercices: object, lu_le: date = LU_LE, **champs: object) -> AnalyseFinanciere:
    return analyser(exercices, "essai", lu_le, 24, **champs)  # type: ignore[arg-type]


def test_soldes_calcules_a_la_main() -> None:
    e = lire_exercice(comptes())
    assert e.marge_brute == 400_000  # 1 000 000 - 580 000 - 20 000
    assert e.valeur_ajoutee == 280_000  # - 120 000
    assert e.ebitda == 100_000  # - 10 000 - 120 000 - 50 000
    assert e.dette_nette == 40_000  # 90 000 + 10 000 - 60 000
    assert e.bfr == 110_000  # 60 000 + 100 000 - 50 000
    assert e.resultat_exceptionnel == -5_000
    assert (e.taux_marge_brute, e.taux_ebitda) == (0.4, 0.1)
    assert e.dso == pytest.approx(36.5)  # 100 000 / 1 000 000 x 365
    assert e.dio == pytest.approx(36.5)  # 60 000 / 600 000 x 365
    assert e.dpo == pytest.approx(30.4167, abs=1e-4)
    assert e.delai_clients_hors_taxe == pytest.approx(30)  # 100 000 / 1,2 / 1 000 000 x 360


def test_production_stockee_immobilisee_et_subventions() -> None:
    e = lire_exercice(comptes(n713=10_000, n72=5_000, n74=2_000))
    assert e.marge_brute == 410_000
    assert e.valeur_ajoutee == 295_000
    assert e.ebitda == 117_000


def test_poste_absent_n_est_pas_zero() -> None:
    sans = comptes()
    sans = sans.model_copy(
        update={"lignes": tuple(x for x in sans.lignes if x.numero_pcg not in ("10", "12"))}
    )
    e = lire_exercice(sans)
    assert (e.resultat_net, e.capitaux_propres) == (None, None)


def test_croissance_et_entreprise_saine_sans_alerte() -> None:
    a = analyse(*reversed(TROIS_ANS))
    assert [e.cloture.year for e in a.exercices] == [2024, 2023, 2022]
    assert a.croissance_annuelle == pytest.approx((1000 / 900) ** 0.5 - 1, abs=1e-3)
    assert a.alertes == ()


@pytest.mark.parametrize(
    ("montants", "alerte"),
    [
        ({"n10": -1}, "Capitaux propres négatifs"),
        ({"n641": 300_000}, "EBITDA négatif"),
        ({"n164": 600_000}, "Dette nette supérieure"),
        ({"n512": 1_000}, "Trésorerie"),
        ({"n607": 650_000}, "marge brute en recul depuis 2022"),
        ({"n411": 200_000}, "Délai clients allongé"),
        ({"n707": 700_000}, "Chiffre d'affaires en recul"),
    ],
)
def test_signaux_d_alerte(montants: dict[str, float], alerte: str) -> None:
    a = analyse(comptes(2024, **montants), comptes(2022))
    assert any(alerte in x.libelle for x in a.alertes)


def test_comptes_anciens() -> None:
    a = analyse(comptes(2021), lu_le=date(2025, 1, 1))
    assert "anciens" in a.alertes[0].libelle


def test_retraitements() -> None:
    ajout = Retraitement(
        libelle="Loyer", montant=12_000, justification="Bail au-dessus du marché", etat="estime"
    )
    a = analyse(comptes(), retraitements_analyste=[ajout])
    assert a.ebitda_retraite == 112_000
    etats = {r.libelle: (r.montant, r.etat) for r in a.retraitements}
    assert etats["Rémunération du dirigeant"] == (None, "a_confirmer")


def test_comptes_inexploitables() -> None:
    with pytest.raises(ComptesInexploitables):
        analyse()
    with pytest.raises(ComptesInexploitables, match="nul"):
        analyse(comptes(n707=0, n706=0))


def test_profil_de_defaillance() -> None:
    """Trois signes sur quatre : perte, EBITDA négatif, fonds propres minces, trésorerie courte."""

    def alertes(**montants: float) -> str:
        a = analyser([comptes(**montants)], "essai", LU_LE, 24)
        return " ".join(x.libelle for x in a.alertes)

    en_perte = {"n641": 300_000, "n12": -100_000}
    assert "tombées en procédure" not in alertes(**en_perte)
    assert "tombées en procédure" in alertes(**en_perte, n10=80_000)
    assert "tombées en procédure" in alertes(**en_perte, n512=1_000)
