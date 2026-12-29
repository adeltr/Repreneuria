"""Port de `schemas.test.ts`."""

from typing import Any

import pytest
from pydantic import ValidationError

from repreneuria.coeur.domaine.modeles import Levier, ResultatDeScenario
from repreneuria.coeur.vocabulaire.registre import HorsVocabulaire, vocabulaire_actif

BASE: dict[str, Any] = {
    "id": "l1",
    "noeud_id": "n1",
    "libelle": "Réduire l'attrition",
    "mecanisme": "Suivi des clients",
    "categorie": "RETENTION",
    "code_metrique": "GROSS_CHURN",
    "delta_attendu": -0.02,
    "type_delta": "absolute",
    "delai_impact_jours": 90,
    "effort": "moyen",
    "confiance": 0.6,
    "base_confiance": "2 cas en portefeuille",
    "source": "modele",
    "statut": "hypothese",
}


def test_refuse_une_confiance_sans_base() -> None:
    sans = {k: v for k, v in BASE.items() if k != "base_confiance"}
    for donnees in (sans, {**BASE, "base_confiance": ""}, {**BASE, "base_confiance": "  "}):
        with pytest.raises(ValidationError, match="base_confiance"):
            Levier.model_validate(donnees)


def test_accepte_un_levier_fonde() -> None:
    vocabulaire_actif("saas").controler_levier(Levier.model_validate(BASE))


def test_refuse_hors_du_vocabulaire_generic() -> None:
    with pytest.raises(HorsVocabulaire, match="RETENTION"):
        vocabulaire_actif("generic").controler_levier(Levier.model_validate(BASE))


def test_refuse_un_type_de_delta_inconnu() -> None:
    with pytest.raises(ValidationError, match="type_delta"):
        Levier.model_validate({**BASE, "type_delta": "vibes"})


def test_refuse_un_levier_sur_une_hypothese_d_analyste() -> None:
    levier = Levier.model_validate({**BASE, "code_metrique": "EXIT_MULTIPLE"})
    with pytest.raises(HorsVocabulaire, match="analyste"):
        vocabulaire_actif("saas").controler_levier(levier)


def test_un_resultat_vient_toujours_du_moteur() -> None:
    donnees = {"scenario_id": "s", "code_metrique": "MOIC", "valeur": 2.0}
    assert ResultatDeScenario.model_validate(donnees).calcule_par == "moteur"
    with pytest.raises(ValidationError):
        ResultatDeScenario.model_validate({**donnees, "calcule_par": "modele"})
