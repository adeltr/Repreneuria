"""E5 de bout en bout sur `negoce`, avec les réponses enregistrées de Qwen3-4B."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere
from repreneuria.apres_rachat.remplissage import remplir
from repreneuria.apres_rachat.revue.essai import relire
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Capacite, Decision, Tache
from repreneuria.design_orga import essai
from repreneuria.design_orga.dossier import Atelier
from repreneuria.design_orga.tables import NotationTache
from repreneuria.design_orga.vue import FaitsNonValides
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test

NEGOCE = Path(__file__).parents[2] / "donnees_test/negoce"
LIVRABLES = {
    "synthese.md",
    "diagnostic.md",
    "capacites.md",
    "taches.md",
    "structure-cible.md",
    "scoring.md",
}


def client(fichier: str) -> ClientModele:
    reponses = json.loads((NEGOCE / fichier).read_text("utf-8"))
    return ClientModele(TransportFactice(reponses), "factice", lambda _: None)


@pytest.fixture(scope="module")
def verite() -> dict[str, Any]:
    contenu: dict[str, Any] = json.loads((NEGOCE / "verite.json").read_text("utf-8"))
    return contenu


@pytest.fixture(scope="module")
def textes(
    moteur: Engine, tmp_path_factory: pytest.TempPathFactory, verite: dict[str, Any]
) -> dict[str, str]:
    """Joue tout le parcours, en contrôlant au passage que chaque étape attend sa validation."""
    sortie = tmp_path_factory.mktemp("design")
    with Session(moteur) as session:
        identifiant, _, _ = charger_entreprise_de_test(session, NEGOCE)
        depot = Depot(session, identifiant)
        remplir(session, depot, client("reponses_modele.json"), AnnuaireEphemere())
        modele = client("reponses_design.json")
        atelier = Atelier(session, depot, sortie)

        with pytest.raises(FaitsNonValides, match="À valider d'abord"):
            atelier.diagnostic()
        relire(session, depot, verite)
        with pytest.raises(ValueError, match="Aucun MOAT noté"):
            atelier.capacites(modele)
        essai.poser_moats(depot, NEGOCE / "moats.yaml")
        atelier.capacites(modele)
        with pytest.raises(FaitsNonValides, match="capacite"):
            atelier.taches(modele)
        essai.relire_capacites(depot, verite)
        with pytest.raises(ValueError, match="Aucune tâche classée"):
            atelier.scoring()
        assert atelier.taches(modele) == 89
        with pytest.raises(FaitsNonValides, match="notation tache"):
            atelier.structure()

        # Un brouillon passe, mais ne montre aucune valeur : rien n'est confirmé.
        brouillon = Atelier(session, depot, sortie / "brouillon", brouillon=True)
        brouillon.tout(modele)
        texte = (sortie / "brouillon/scoring.md").read_text("utf-8")
        assert "**Brouillon**" in texte
        lignes = texte.split("## Tâches par priorité")[1].split("Restent entièrement")[0]
        assert "k€" not in lignes
        assert "| Temps | 0 k€ | 0 k€ | 0 k€ |" in texte

        essai.relire_notations(depot, verite)
        atelier.tout(modele)
        assert depot.lister(Decision)
        assert len(depot.lister(NotationTache, ["valide"])) == 89
        differenciantes = [c for c in depot.lister(Capacite) if c.classe == "differenciante"]
        assert 3 <= len(differenciantes) <= 6
        assert all(c.moat_id for c in differenciantes)
        confirmees = [t for t in depot.lister(Tache, ["valide"]) if t.capture_confirmee]
        assert confirmees
    return {p.name: p.read_text("utf-8") for p in sortie.glob("*.md")}


def test_tous_les_livrables(textes: dict[str, str]) -> None:
    assert set(textes) == LIVRABLES
    # Moins de 30 pages, à 500 mots par page
    assert sum(len(t.split()) for t in textes.values()) < 15_000
    assert len(textes["synthese.md"].split()) < 1_000
    assert all("## À valider" in t for nom, t in textes.items() if nom != "synthese.md")


def test_le_dossier_du_depot_est_a_jour(textes: dict[str, str]) -> None:
    """Sinon : rejouer les commandes de docs/etapes/E5-design-organisationnel.md."""
    for nom, texte in textes.items():
        assert (NEGOCE / "rapports/design" / nom).read_text("utf-8") == texte, nom


@pytest.mark.parametrize(
    ("defaut", "preuve"),
    [
        ("D1", "suivre les trois premiers clients (30 % de son temps), soit 23 %"),
        ("D2", "aucun prix n'a bougé"),
        ("D3", "36 subordonnés directs"),
        ("D4", "7 processus écrits sur 21"),
        ("D5", "retapées dans l'ERP"),
        ("D6", "22 jours de retard"),
        ("D7", "chaque service veut ses chiffres"),
        ("D8", "négocié séparément avec le même fournisseur"),
        ("D9", "Valider les remises exceptionnelles : 700 fois par an"),
        ("D10", "Le chef de dépôt est seul à savoir les construire"),
    ],
)
def test_defauts_volontaires_retrouves(textes: dict[str, str], defaut: str, preuve: str) -> None:
    constats = textes["diagnostic.md"].split("## Notes par dimension")[0]
    assert preuve in constats, defaut
    assert len(re.findall(r"^### \d", constats, re.M)) <= 7


def test_scoring_explique_l_ecart(textes: dict[str, str]) -> None:
    scoring = textes["scoring.md"]
    for attendu in (
        "Estimation d'avant rachat",
        "Dépendance mesurée, gain IA inchangé",
        "Avant rachat, le gain IA était estimé à",
        "| Trésorerie, une seule fois |",
        "Non compté",
    ):
        assert attendu in scoring
    # Une capacité différenciante garde un humain : jamais automatisée
    ligne = next(x for x in scoring.splitlines() if x.startswith("| Calculer les prix de vente |"))
    assert "| assisté |" in ligne
    sans_valeur = [x for x in scoring.splitlines() if "| à confirmer |" in x]
    assert sans_valeur
    assert not any("k€" in x for x in sans_valeur)


def test_structure_complete(textes: dict[str, str]) -> None:
    cible = textes["structure-cible.md"]
    assert "pour le comité social et économique" in cible
    assert "Nommer 3 chefs d'équipe" in cible
    assert "À déléguer sous un plafond" in cible
