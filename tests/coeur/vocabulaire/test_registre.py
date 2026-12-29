"""Port de `registry.test.ts` et `context.test.ts`, étendu à la distribution."""

import pytest

from repreneuria.coeur.vocabulaire.registre import (
    EXTENSIONS,
    HorsVocabulaire,
    contexte_jsonld,
    vocabulaire_actif,
)

SAAS, AERO, GENERIC = (vocabulaire_actif(s) for s in ("saas", "aero", "generic"))


def test_saas_est_socle_plus_extension() -> None:
    assert {"EBITDA_EXIT", "GROSS_CHURN"} <= set(SAAS.metriques)
    assert {"PRICING", "RETENTION"} <= set(SAAS.categories_leviers)


def test_generic_sans_terme_saas() -> None:
    assert "GROSS_CHURN" not in GENERIC.metriques


def test_controles_sur_le_vocabulaire_actif() -> None:
    assert SAAS.est_categorie_levier("RETENTION")
    assert not GENERIC.est_categorie_levier("RETENTION")
    assert not SAAS.est_categorie_levier("SYNERGY_MAGIC")


def test_chaque_metrique_saas_a_une_unite() -> None:
    assert all(meta.unite for meta in SAAS.metriques.values())


def test_aero_est_socle_plus_extension() -> None:
    attendues = {"EBITDA_EXIT", "BOOK_TO_BILL", "REVENUE_EXIT", "EBITDA_MARGIN_EXIT"}
    assert attendues <= set(AERO.metriques)
    assert {"PRICING", "PROGRAM_EXECUTION", "CONTRACT_MIX"} <= set(AERO.categories_leviers)


def test_causes_aero() -> None:
    for cause in ("COMMERCIAL", "GEOPOLITICAL", "REGULATORY", "PROGRAM"):
        assert AERO.est_categorie_cause(cause)


def test_generic_sans_terme_aero() -> None:
    assert "BOOK_TO_BILL" not in GENERIC.metriques
    assert not GENERIC.est_categorie_cause("GEOPOLITICAL")


def test_chaque_metrique_aero_a_une_unite() -> None:
    assert all(meta.unite for meta in AERO.metriques.values())


@pytest.mark.parametrize("secteur", EXTENSIONS)
def test_chaque_metrique_a_un_identifiant_jsonld(secteur: str) -> None:
    assert set(vocabulaire_actif(secteur).metriques) <= set(contexte_jsonld())


def test_espace_de_noms() -> None:
    assert contexte_jsonld()["vcc"] == "https://vcc.dev/ontology#"


def test_contrat_organisation_de_la_distribution() -> None:
    extension = vocabulaire_actif("distribution").extension
    for champ in ("processus", "capacites", "roles", "outils", "sources_externes"):
        assert getattr(extension, champ), champ


def test_secteur_inconnu() -> None:
    with pytest.raises(HorsVocabulaire, match="chimie"):
        vocabulaire_actif("chimie")
