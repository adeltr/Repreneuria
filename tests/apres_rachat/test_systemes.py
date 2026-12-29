"""Indicateurs tirés des exports."""

import pytest

from repreneuria.apres_rachat.systemes import mesurer

FACTURES = [
    {
        "client": f"C{i % 4}",
        "date": f"2024-{1 + i % 12:02d}-01",
        "montant": 100.0,
        "echeance": f"2024-{1 + i % 12:02d}-11",
        "reglee_le": f"2024-{1 + i % 12:02d}-21" if i % 2 else None,
    }
    for i in range(24)
]


def test_mesures_calculees_par_le_code() -> None:
    devis = [
        {"date": "2024-01-04", "demande_le": "2024-01-01", "etat": etat}
        for etat in ("Accepté", "refusé", None, "Gagné")
    ]
    exports = {"factures": FACTURES, "devis": devis, "stocks": [{"valeur": 250}]}
    mesures = {m.nom: m for m in mesurer(exports, 1000)}
    assert mesures["Clients facturés"].valeur == 4
    assert mesures["Part des trois premiers clients"].valeur == pytest.approx(0.75)
    assert mesures["Délai moyen de règlement"].valeur == 20  # les impayés ne comptent pas
    assert mesures["Délai moyen de règlement"].code_metrique == "DSO"
    assert mesures["Retard moyen de règlement"].valeur == 10
    assert mesures["Part des devis acceptés"].valeur == 0.5
    assert mesures["Délai moyen de réponse à une demande de prix"].valeur == 3
    assert mesures["Rotation du stock"].valeur == 4
    # Onze mois d'historique, ramenés à l'année
    assert mesures["Factures par an"].valeur == pytest.approx(24 * 365.25 / 336)


def test_sans_donnees_pas_de_mesure() -> None:
    assert mesurer({}, None) == []
    noms = {m.nom for m in mesurer({"factures": [{**FACTURES[0], "reglee_le": None}]}, None)}
    assert "Délai moyen de règlement" not in noms
