"""Le détecteur de noms est facultatif : il complète les règles, sans les remplacer."""

from pathlib import Path

import pytest

from repreneuria.apres_rachat.ingestion.detecteur import blocs, depuis_environnement
from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere, Masque
from repreneuria.coeur.bdd import ConfigurationManquante


class Faux:
    def __init__(self, *noms: str) -> None:
        self._noms = list(noms)

    def noms(self, texte: str) -> list[str]:
        return [n for n in self._noms if n in texte]


def masquer(texte: str, *noms: str) -> str:
    m = Masque(AnnuaireEphemere(), Faux(*noms) if noms else None, ["Préparateur de commandes"])
    m.apprendre(texte)
    return m.masquer(texte)


def test_un_nom_rare_que_les_regles_ne_voient_pas() -> None:
    texte = "Rappeler Quillard avant midi."
    assert "Quillard" in masquer(texte)  # la limite des règles seules
    assert "Quillard" not in masquer(texte, "Quillard")


def test_les_regles_restent_quand_le_detecteur_ne_voit_rien() -> None:
    assert "Verdenac" not in masquer("Voir Mme Verdenac.", "Absent")


@pytest.mark.parametrize("mot", ["Préparateur", "C0001", "Direction Commerciale"])
def test_metiers_codes_et_services_gardes(mot: str) -> None:
    texte = f"{mot} : à revoir."
    assert masquer(texte, mot) == texte


def test_decoupe_sans_rien_perdre() -> None:
    texte = "Une ligne courte.\n" * 200 + "mot " * 900
    morceaux = blocs(texte)
    assert "".join(morceaux).split() == texte.split()
    assert max(map(len, morceaux)) <= 1200


def test_configuration(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("DETECTEUR_NOMS", raising=False)
    assert depuis_environnement() is None
    monkeypatch.setenv("DETECTEUR_NOMS", str(tmp_path / "absent"))
    with pytest.raises(ConfigurationManquante, match="introuvable"):
        depuis_environnement()
    monkeypatch.setenv("DETECTEUR_NOMS", str(tmp_path))
    with pytest.raises(ConfigurationManquante, match="pas installé"):
        depuis_environnement()
