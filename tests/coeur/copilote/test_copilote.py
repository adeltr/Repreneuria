"""Port de `proposal.test.ts`, `ingest.test.ts` et `proxy.test.ts`."""

import json
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from repreneuria.coeur.catalogue.catalogue import RefAnalyse
from repreneuria.coeur.copilote.ingestion import ingerer
from repreneuria.coeur.copilote.invite import construire_consigne, demander_proposition
from repreneuria.coeur.copilote.proposition import assainir
from repreneuria.coeur.vocabulaire.registre import HorsVocabulaire, vocabulaire_actif

SAAS = vocabulaire_actif("saas")
LEVIER: dict[str, Any] = {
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
}
CAUSE = {
    "noeud_id": "n1",
    "description": "Accueil des clients trop lent",
    "categorie": "COMMERCIAL",
    "severite": "elevee",
}


def test_retire_les_resultats_glisses() -> None:
    propre = assainir(
        {"leviers": [LEVIER], "resultats_scenario": [{"code_metrique": "MOIC", "valeur": 9}]}, SAAS
    )
    assert "resultats_scenario" not in propre.model_dump()
    assert len(propre.leviers) == 1


@pytest.mark.parametrize(
    "brut",
    [
        {"leviers": [{**LEVIER, "moic": 3.2}]},
        {"leviers": [{**LEVIER, "statut": "valide"}]},
        {"moic": 3.2},
        {"leviers": [{**LEVIER, "delta_attendu": float("nan")}]},
    ],
)
def test_rejette_tout_autre_champ_ou_nombre_invalide(brut: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        assainir(brut, SAAS)


def test_rejette_un_levier_sans_base_de_confiance() -> None:
    sans = {k: v for k, v in LEVIER.items() if k != "base_confiance"}
    with pytest.raises(ValidationError, match="base_confiance"):
        assainir({"leviers": [sans]}, SAAS)


def test_rejette_le_hors_vocabulaire() -> None:
    for champs in (
        {"categorie": "MULTIPLE_EXPANSION"},
        {"code_metrique": "DOSX"},
        {"code_metrique": "EXIT_MULTIPLE"},
    ):
        with pytest.raises(HorsVocabulaire):
            assainir({"leviers": [{**LEVIER, **champs}]}, SAAS)
    with pytest.raises(HorsVocabulaire):
        assainir({"leviers": [LEVIER]}, vocabulaire_actif("generic"))
    with pytest.raises(HorsVocabulaire):
        assainir({"causes": [{**CAUSE, "categorie": "GEOPOLITICAL"}]}, SAAS)


def test_ingestion_toujours_en_hypothese() -> None:
    ids = iter(["a", "b"])
    proposition = assainir({"leviers": [LEVIER], "causes": [CAUSE]}, SAAS)
    leviers, causes = ingerer(proposition, lambda: next(ids), lambda: date(2026, 1, 2))
    assert (leviers[0].id, leviers[0].source, leviers[0].statut) == ("a", "modele", "hypothese")
    assert (causes[0].source, causes[0].cree_le) == ("modele", date(2026, 1, 2))


def test_consigne_porte_le_vocabulaire_actif() -> None:
    saas = construire_consigne("saas")
    for terme in ("RETENTION", "GROSS_CHURN", "base_confiance"):
        assert terme in saas
    assert "EXIT_MULTIPLE" not in saas
    assert "RETENTION" not in construire_consigne("generic")
    analyse = RefAnalyse(id="saas-01", titre="Attrition", partie="A", chemin="x.md")
    assert "saas-01 : Attrition" in construire_consigne("saas", [analyse])


def test_demander_assainit_la_reponse() -> None:
    reponse = json.dumps({"leviers": [], "resultats_scenario": [{"valeur": 9}]})
    assert demander_proposition("saas", "analyse", lambda c, d: reponse).leviers == ()
