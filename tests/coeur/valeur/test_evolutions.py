"""Un travail qui disparaît sans agent ne se compte pas dans le gain des agents."""

from uuid import uuid4

import pytest

from repreneuria.coeur.valeur.donnees import (
    AffectationValeur,
    CompteValeur,
    DonneesValeur,
    RoleValeur,
    TacheValeur,
)
from repreneuria.coeur.valeur.parametres import SCENARIOS, Marche, Notes, parametres_de_depart
from repreneuria.coeur.valeur.valeur import ValeurTache, valoriser

P = parametres_de_depart()
NOTES = Notes(
    structure_entrees=1,
    regles=1,
    donnees_disponibles=1,
    tolerance_erreur=1,
    part_relation=1,
    part_physique=1,
)


def calculer(libelle: str, marche: Marche = "france") -> ValeurTache:
    role, tache = uuid4(), uuid4()
    return valoriser(
        DonneesValeur(
            marche=marche,
            roles=(
                RoleValeur(
                    id=role,
                    intitule="Comptable",
                    effectif=1,
                    cout_charge_moyen_an=40_000,
                    heures_an=1600,
                ),
            ),
            comptes=(CompteValeur(numero="641", montant=40_000),),
            taches=(
                TacheValeur(
                    id=tache,
                    libelle=libelle,
                    compte="641",
                    frequence_an=10_000,
                    notes=NOTES,
                    voie_capture="embauche_evitee",
                    capture_confirmee=True,
                ),
            ),
            affectations=(
                AffectationValeur(tache_id=tache, part_temps=1, role_id=role, effectif_concerne=1),
            ),
        ),
        P,
    ).taches[0]


def test_seul_le_reste_du_travail_compte() -> None:
    touchee = calculer("Saisir les factures fournisseurs")
    entiere = calculer("Saisir les factures fournisseurs", "canada")
    assert touchee.evolution is not None
    assert entiere.evolution is None
    parts = touchee.evolution.part_sans_agent
    for s in SCENARIOS:
        attendu = (1 - parts[s]) * entiere.montants(s).valeur_nette
        assert touchee.montants(s).valeur_nette == pytest.approx(attendu)
        assert touchee.montants(s).valeur_nette < entiere.montants(s).valeur_nette
    assert touchee.cout_an == entiere.cout_an  # le coût d'aujourd'hui, lui, ne change pas


@pytest.mark.parametrize(
    ("libelle", "concernee"),
    [
        ("Saisir les factures fournisseurs", True),
        ("Enregistrer une facture d'achat", True),
        ("Numériser les factures des fournisseurs", True),
        ("Rapprocher factures et réceptions", False),
        ("Émettre les factures", False),
        ("Saisir les commandes fournisseurs", False),
    ],
)
def test_taches_concernees(libelle: str, concernee: bool) -> None:
    assert P.evolutions[0].concerne(libelle, "france") is concernee
