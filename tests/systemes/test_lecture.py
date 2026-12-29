from datetime import date
from pathlib import Path
from typing import Any

import pytest

from repreneuria.donnees.systemes.correspondance import Export
from repreneuria.donnees.systemes.lecture import ExportIllisible, en_date, en_nombre, lire_export

COLONNES = {"numero": "N°", "client": "Client", "date": "Date", "montant": "HT"}


def export(**champs: Any) -> Export:
    base = {"fichier": "c.csv", "type": "commandes", "colonnes": COLONNES}
    return Export.model_validate({**base, **champs})


def test_lignes_valides_et_rejetees(tmp_path: Path) -> None:
    (tmp_path / "c.csv").write_bytes(
        (
            "N°;Client;Date;HT;Commentaire\n"
            "C1;Société é;03/02/2025;1 200,50;à rappeler\n"
            "C1;K7;03/02/2025;80;\n"
            "C3;K8;31/02/2025;80;\n"
            "C4;;04/02/2025;80;\n"
            "\n"
            "C5;K9;05/02/2025;abc;\n"
        ).encode("cp1252")
    )
    lecture = lire_export(tmp_path, export())
    attendue = {
        "numero": "C1",
        "client": "Société é",
        "date": date(2025, 2, 3),
        "montant": 1200.5,
    }
    assert lecture.lignes == (attendue,)
    assert [(r.ligne, r.motif) for r in lecture.rejets] == [
        (3, "numero : en double"),
        (4, "date : date illisible"),
        (5, "client : valeur absente"),
        (7, "montant : nombre illisible"),
    ]


def test_colonne_absente_ou_en_double(tmp_path: Path) -> None:
    (tmp_path / "c.csv").write_text("N°,Client,Client,Date\n", "utf-8")
    with pytest.raises(ExportIllisible, match="« Client » en double"):
        lire_export(tmp_path, export())
    (tmp_path / "c.csv").write_text("N°,Client,Date\n", "utf-8")
    with pytest.raises(ExportIllisible, match="« HT » absente"):
        lire_export(tmp_path, export())


@pytest.mark.parametrize(
    ("champs", "message"),
    [
        ({"fichier": "../c.csv"}, "dossier"),
        ({"colonnes": {"numero": "N°"}}, "manquants"),
        ({"colonnes": {**COLONNES, "salaire": "S"}}, "inconnus"),
    ],
)
def test_correspondance_invalide(champs: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        export(**champs)


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("1 234,56", 1234.56),
        ("1\u202f234,56 €", 1234.56),
        ("1.234,56", 1234.56),
        ("1234.56", 1234.56),
        ("(12,00)", -12),
        ("12,00-", -12),
        ("-3", -3),
    ],
)
def test_nombres(texte: str, attendu: float) -> None:
    assert en_nombre(texte) == attendu


@pytest.mark.parametrize("texte", ["", "abc", "nan", "inf", "1,2,3", "٣", "1e5"])
def test_nombres_refuses(texte: str) -> None:
    with pytest.raises(ValueError, match="illisible"):
        en_nombre(texte)


def test_dates() -> None:
    assert en_date("03/02/2025") == en_date("2025-02-03") == date(2025, 2, 3)
