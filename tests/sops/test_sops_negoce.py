"""E6 de bout en bout sur `negoce` : écriture, revue dans la page web, versions."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere
from repreneuria.apres_rachat.remplissage import remplir
from repreneuria.apres_rachat.revue.app import creer_app
from repreneuria.apres_rachat.revue.essai import relire
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.design_orga import essai
from repreneuria.design_orga.dossier import Atelier
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test
from repreneuria.sops.production import produire
from repreneuria.sops.registre import RegistreSops, references
from repreneuria.sops.schema import lire_fiche, lire_sop
from repreneuria.sops.validation import controler

RACINE = Path(__file__).parents[2]
NEGOCE = RACINE / "donnees_test/negoce"
ORIGINE = {"origin": "http://testserver"}
NOMS = {
    "traiter-les-commandes",
    "payer-les-fournisseurs",
    "traiter-les-reclamations-et-les-retours",
}


def client(fichier: str) -> ClientModele:
    reponses = json.loads((NEGOCE / fichier).read_text("utf-8"))
    return ClientModele(TransportFactice(reponses), "factice", lambda _: None)


@pytest.fixture(scope="module")
def ecrites(moteur: Engine, tmp_path_factory: pytest.TempPathFactory) -> tuple[UUID, Path]:
    sortie = tmp_path_factory.mktemp("sops")
    verite = json.loads((NEGOCE / "verite.json").read_text("utf-8"))
    with Session(moteur) as session:
        identifiant, _, _ = charger_entreprise_de_test(session, NEGOCE)
        depot = Depot(session, identifiant)
        remplir(session, depot, client("reponses_modele.json"), AnnuaireEphemere())
        relire(session, depot, verite)
        essai.poser_moats(depot, NEGOCE / "moats.yaml")
        atelier, modele = Atelier(session, depot, sortie / "design"), client("reponses_design.json")
        atelier.capacites(modele)
        essai.relire_capacites(depot, verite)
        atelier.taches(modele)
        essai.relire_notations(depot, verite)
        produire(atelier, None, sortie / "sops")
        session.commit()
    return identifiant, sortie / "sops"


def test_fichiers_du_depot_a_jour(ecrites: tuple[UUID, Path]) -> None:
    """Sinon : `repreneuria sop ecrire negoce`."""
    produits = {
        str(p.relative_to(ecrites[1])): p.read_text("utf-8") for p in ecrites[1].rglob("*.yaml")
    }
    dossier = NEGOCE / "sops"
    gardes = {str(p.relative_to(dossier)): p.read_text("utf-8") for p in dossier.rglob("*.yaml")}
    assert produits == gardes
    assert {f"{n}.yaml" for n in NOMS} | {f"{n}.actuel.yaml" for n in NOMS} <= set(gardes)


def test_criteres_d_acceptation(moteur: Engine, ecrites: tuple[UUID, Path]) -> None:
    fiches = {f.agent: f for f in map(lire_fiche, (NEGOCE / "sops/agents").glob("*.yaml"))}
    assert all(f.fiche_source for f in fiches.values())
    with Session(moteur) as session:
        refs = references(Depot(session, ecrites[0]))
    for nom in NOMS:
        sop = lire_sop(NEGOCE / f"sops/{nom}.yaml")
        assert controler(sop, refs, fiches) == []
        assert sop.valeur_prevue.gain_net_an_eur["central"] > 0
        assert sop.volumes is not None
        assert sop.volumes.validation_an_h > 0
        for e in sop.etapes:
            assert e.type != "agent" or e.type_agent
            assert not e.exterieur or (e.autonomie or 0) <= 1


def test_aucun_moteur_d_execution_importe() -> None:
    interdits = re.compile(r"^\s*(?:from|import) (langgraph|langchain|azure|msal|microsoft)", re.M)
    for p in (RACINE / "src/repreneuria/sops").rglob("*.py"):
        assert not interdits.search(p.read_text("utf-8")), p


@pytest.fixture
def web(moteur: Engine, ecrites: tuple[UUID, Path]) -> Iterator[TestClient]:
    with TestClient(creer_app(moteur, ecrites[0]), follow_redirects=False) as c:
        yield c


def test_revue_modification_et_validation(
    moteur: Engine, ecrites: tuple[UUID, Path], web: TestClient
) -> None:
    def version(nom: str) -> tuple[UUID, int, str, str]:
        with Session(moteur) as session:
            registre = RegistreSops(session, Depot(session, ecrites[0]))
            v = next(v for v in registre.dernieres() if v.nom == nom)
            return v.id, v.version, v.statut, v.contenu

    nom = "payer-les-fournisseurs"
    ancienne, _, statut, contenu = version(nom)
    assert statut == "brouillon"
    assert "Payer les fournisseurs" in web.get(f"/sops/{ancienne}").text
    assert web.get("/sops").status_code == 200

    def envoyer(cible: UUID, action: str, texte: str) -> int:
        donnees = {"auteur": "Relecteur", "action": action, "contenu": texte}
        return web.post(f"/sops/{cible}", data=donnees, headers=ORIGINE).status_code

    # Valider un texte modifié à l'écran est refusé : c'est la version enregistrée qui compte.
    assert envoyer(ancienne, "valider", contenu.replace("13000", "9000")) == 400
    assert envoyer(ancienne, "enregistrer", "sop: [") == 400
    assert envoyer(ancienne, "enregistrer", contenu.replace("13000", "9000")) == 303
    nouvelle, numero, statut, modifie = version(nom)
    assert (numero, statut) == (2, "brouillon")
    assert "montant > 9000" in modifie
    assert envoyer(ancienne, "valider", contenu) == 400  # dépassée
    assert envoyer(nouvelle, "valider", modifie) == 303
    assert version(nom)[2] == "validee"

    # Un brouillon qui a un problème s'enregistre, mais ne se valide pas.
    casse = modifie.replace("role:direction-financiere", "role:personne")
    assert envoyer(nouvelle, "enregistrer", casse) == 303
    derniere = version(nom)
    assert "Rôle inconnu" in web.get(f"/sops/{derniere[0]}").text
    assert envoyer(derniere[0], "valider", derniere[3]) == 400
