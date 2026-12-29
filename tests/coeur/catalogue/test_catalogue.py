"""Port de `catalog.test.ts` : l'intégrité est vérifiée sur des fiches d'essai.

Le catalogue d'origine est vide : aucune de ses 44 fiches n'a encore l'en-tête requis.
"""

from pathlib import Path

import pytest

from repreneuria.coeur.catalogue.catalogue import CatalogueInvalide, construire
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif

FICHE = """---
kind: analysis
id: {id}
part: A
quant: [{quant}]
causes: [{causes}]
levers: [{levers}]
---
# 1 · Portefeuille de contrats

## But
"""


def ecrire(dossier: Path, nom: str, **champs: str) -> None:
    base = {"id": "aero-01", "quant": "WIN_RATE", "causes": "PROGRAM", "levers": "CONTRACT_MIX"}
    (dossier / nom).write_text(FICHE.format(**{**base, **champs}), "utf-8")


def test_references_toutes_dans_le_vocabulaire(tmp_path: Path) -> None:
    ecrire(tmp_path, "01.md")
    ecrire(tmp_path, "02.md", id="aero-02", quant="BACKLOG, WIN_RATE")
    (tmp_path / "03.md").write_text("---\ntags: [x]\n---\n# Sans type\n", "utf-8")
    entrees = construire(tmp_path, "aero")
    assert [e.id for e in entrees] == ["aero-01", "aero-02"]
    assert entrees[0].titre == "Portefeuille de contrats"
    vocabulaire = vocabulaire_actif("aero")
    for e in entrees:
        assert all(map(vocabulaire.est_metrique, e.codes_metriques))
        assert all(map(vocabulaire.est_categorie_cause, e.categories_causes))
        assert all(map(vocabulaire.est_categorie_levier, e.categories_leviers))
        assert (tmp_path / e.chemin).is_file()


@pytest.mark.parametrize(
    ("champ", "terme"), [("quant", "GROSS_CHURN"), ("causes", "METEO"), ("levers", "MAGIE")]
)
def test_reference_hors_vocabulaire(tmp_path: Path, champ: str, terme: str) -> None:
    ecrire(tmp_path, "01.md", **{champ: terme})
    with pytest.raises(CatalogueInvalide, match=terme):
        construire(tmp_path, "aero")


def test_identifiants_uniques(tmp_path: Path) -> None:
    ecrire(tmp_path, "01.md")
    ecrire(tmp_path, "02.md")
    with pytest.raises(CatalogueInvalide, match="double"):
        construire(tmp_path, "aero")


def test_dossier_absent(tmp_path: Path) -> None:
    with pytest.raises(CatalogueInvalide, match="introuvable"):
        construire(tmp_path / "rien", "aero")
