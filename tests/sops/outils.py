"""`negoce` menée jusqu'aux SOPs, avec les réponses de modèle enregistrées."""

import json
from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere
from repreneuria.apres_rachat.remplissage import remplir
from repreneuria.apres_rachat.revue.essai import relire
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.design_orga import essai
from repreneuria.design_orga.dossier import Atelier
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test
from repreneuria.sops.production import produire

NEGOCE = Path(__file__).parents[2] / "donnees_test/negoce"


def client(fichier: str) -> ClientModele:
    reponses = json.loads((NEGOCE / fichier).read_text("utf-8"))
    return ClientModele(TransportFactice(reponses), "factice", lambda _: None)


def preparer_negoce(moteur: Engine, sortie: Path) -> UUID:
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
    return identifiant
