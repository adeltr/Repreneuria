"""Relances et trésorerie : des règles et des additions, sans modèle."""

from datetime import date

import pytest

from repreneuria.execution.agents.relances import BLOCAGES, SEQUENCES, decider
from repreneuria.execution.agents.tresorerie import Flux, projeter

LUNDI = date(2026, 1, 5)


def flux(jour: date, montant: float) -> Flux:
    return Flux(date=jour, montant=montant, libelle="x")


def test_une_sequence_complete_sans_double_envoi() -> None:
    """Jour après jour : chaque relance part une fois, à sa date."""
    for nom, attendues in (("devis", [3, 10, 21]), ("impayes", [1, 15])):
        envoyees: list[int] = []
        for jour in range(60):
            action, _ = decider(nom, jour, len(envoyees), {})
            if action == "relancer":
                envoyees.append(jour)
        assert envoyees == attendues


@pytest.mark.parametrize("blocage", BLOCAGES)
@pytest.mark.parametrize("nom", SEQUENCES)
def test_un_blocage_arrete_toute_relance(nom: str, blocage: str) -> None:
    assert decider(nom, 90, 0, {blocage: True})[0] == "escalader"


def test_sequence_inconnue() -> None:
    with pytest.raises(ValueError, match="inconnue"):
        decider("autre", 1, 0, {})


def test_projection() -> None:
    p = projeter(
        1000,
        [
            flux(LUNDI, 200),
            flux(date(2026, 1, 11), -500),  # dimanche : encore la première semaine
            flux(date(2026, 1, 12), -900),
            flux(date(2026, 3, 2), 9999),  # neuvième semaine : hors horizon
        ],
        LUNDI,
        seuil=0,
    )
    assert [s.solde for s in p.semaines] == [700, -200] + [-200] * 6
    assert [s.sous_le_seuil for s in p.semaines[:2]] == [False, True]


def test_un_retard_d_encaissement_ne_compte_pas_mais_un_paiement_reste_du() -> None:
    avant = date(2026, 1, 6)
    p = projeter(1000, [flux(avant, 700), flux(avant, -300)], date(2026, 1, 7), seuil=0)
    assert p.semaines[0].solde == 700
    assert p.en_retard == 700
