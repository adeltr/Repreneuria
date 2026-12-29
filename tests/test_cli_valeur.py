"""Bout en bout sur l'entreprise d'essai : chargement, valeur, leviers, MOIC."""

import re
from pathlib import Path
from uuid import UUID

import pytest
import yaml
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from repreneuria.cli import app
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Role, Tache

FICHIER = Path(__file__).parent / "donnees/entreprise_essai.yaml"


@pytest.fixture(autouse=True)
def _base(url_test: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", url_test)


def lancer(*arguments: str, code: int = 0) -> str:
    resultat = CliRunner().invoke(app, list(arguments))
    assert resultat.exit_code == code, resultat.output
    return resultat.output


@pytest.fixture
def entreprise(moteur: Engine) -> str:
    return lancer("organisation", "charger", str(FICHIER)).strip()


def moics(sortie: str) -> dict[str, float]:
    return {nom.strip(): float(v) for nom, v in re.findall(r"^(.+?)\s+MOIC (\S+)", sortie, re.M)}


def test_le_jeu_d_essai_est_complet(entreprise: str, moteur: Engine) -> None:
    with Session(moteur) as session:
        depot = Depot(session, UUID(entreprise))
        assert (len(depot.lister(Role)), len(depot.lister(Tache))) == (12, 40)


def test_valeur_calculer(entreprise: str) -> None:
    sortie = lancer("valeur", "calculer", entreprise)
    # Saisir les commandes : 0,5 x 8 x 38 000 = 152 000 ; note 0,9
    # 152 000 x 0,725 x 0,7 - (20 000 x 0,05 + 2 000) = 74 140
    ligne = next(x for x in sortie.splitlines() if x.startswith("Saisir les commandes"))
    assert re.search(r"152 000\s+0\.90 automatise .* 74 140 ", ligne)
    # Négocier les prix : note 1, mais capacité différenciante
    assert re.search(r"Négocier les prix.* 1\.00 augmente", sortie)
    # Confirmer les délais : voie seulement proposée
    assert re.search(r"Confirmer les délais.* augmente\s+0\s+0\s+0", sortie)
    assert "[valide] Traiter les commandes" in sortie
    assert "[hypothese] Traiter les commandes" in sortie
    assert "non validés" not in sortie


def test_scenario_simuler(entreprise: str) -> None:
    sortie = lancer("scenario", "simuler", entreprise)
    m = moics(sortie)
    assert m["sans levier"] < m["bas"] < m["central"] < m["haut"]
    # Leviers validés, scénario central :
    #   commandes 74 140
    #   prix      10 x 0,2 x 60 000 = 120 000 x 0,3 x 0,7 - 4 000 x 0,05 = 25 000
    #   achats    4 x 0,4 x 50 000 = 80 000 x 0,725 x 0,7 - 5 000 x 0,1
    #             - 5 000 / 60 x 31,25 = 37 495,83
    gain = 74_140 + 25_000 + (40_600 - 500 - 5000 / 60 * 31.25)
    # 5 ans à 2 % de croissance des charges, multiple 5, 6 000 000 € de fonds propres
    assert m["central"] - m["sans levier"] == pytest.approx(
        gain * 1.02**5 * 5 / 6_000_000, abs=0.0011
    )
    assert "hypothèse, non comptés" in sortie
    assert moics(lancer("scenario", "simuler", entreprise, "--multiple-sortie", "6")) != m


def test_confirmer_une_voie_augmente_le_moic(entreprise: str, moteur: Engine) -> None:
    avant = moics(lancer("scenario", "simuler", entreprise))["central"]
    with Session(moteur) as session:
        taches = Depot(session, UUID(entreprise)).lister(Tache)
        delais = str(next(t.id for t in taches if t.libelle == "Confirmer les délais"))
    commande = ("organisation", "confirmer-capture", entreprise, delais, "embauche_evitee")
    lancer(*commande, "--auteur", "analyste")
    assert moics(lancer("scenario", "simuler", entreprise))["central"] > avant


def test_comptes_incoherents(tmp_path: Path) -> None:
    donnees = yaml.safe_load(FICHIER.read_text("utf-8"))
    donnees["compte"][0]["montant"] = 2_700_000
    fichier = tmp_path / "e.yaml"
    fichier.write_text(yaml.safe_dump(donnees), "utf-8")
    entreprise = lancer("organisation", "charger", str(fichier)).strip()
    assert "641+645" in lancer("valeur", "calculer", entreprise, code=1)


def test_faits_proposes(tmp_path: Path) -> None:
    donnees = yaml.safe_load(FICHIER.read_text("utf-8"))
    donnees["tache"][0] |= {"source": "entretien:1", "confiance": 0.6}
    fichier = tmp_path / "e.yaml"
    fichier.write_text(yaml.safe_dump(donnees), "utf-8")
    entreprise = lancer("organisation", "charger", str(fichier)).strip()
    assert "Temps de P-1" in lancer("valeur", "calculer", entreprise, code=1)
    assert "non validés" in lancer("valeur", "calculer", entreprise, "--inclure-proposes")


def test_entreprise_inconnue() -> None:
    assert "inconnue" in lancer("valeur", "calculer", str(UUID(int=0)), code=1)
