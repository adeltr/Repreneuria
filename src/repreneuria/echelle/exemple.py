"""`negoce` menée jusqu'aux SOPs avec les réponses enregistrées : de quoi visiter l'application.

Les relectures y sont simulées. Jamais pour une entreprise réelle."""

import json
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere
from repreneuria.apres_rachat.remplissage import remplir
from repreneuria.apres_rachat.revue.essai import relire
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.design_orga import essai
from repreneuria.design_orga.dossier import Atelier
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test
from repreneuria.echelle.tables import Rapport
from repreneuria.sops.production import produire

AUTEUR = "exemple simulé"
# Quatrième du classement depuis la facture électronique, mais la seule essayée de bout en bout.
EN_PLUS = "Payer les fournisseurs"


def _client(fichier: Path) -> ClientModele:
    reponses = json.loads(fichier.read_text("utf-8"))
    return ClientModele(TransportFactice(reponses), "factice", lambda _: None)


def preparer_exemple(session: Session, dossier: Path, sortie: Path) -> UUID:
    verite = json.loads((dossier / "verite.json").read_text("utf-8"))
    identifiant, _, _ = charger_entreprise_de_test(session, dossier)
    depot = Depot(session, identifiant)
    remplir(session, depot, _client(dossier / "reponses_modele.json"), AnnuaireEphemere())
    relire(session, depot, verite)
    essai.poser_moats(depot, dossier / "moats.yaml")
    atelier = Atelier(session, depot, sortie / "design")
    modele = _client(dossier / "reponses_design.json")
    atelier.capacites(modele)
    essai.relire_capacites(depot, verite)
    atelier.taches(modele)
    essai.relire_notations(depot, verite)
    produire(atelier, None, sortie / "sops")
    produire(atelier, None, sortie / "sops", processus=EN_PLUS)
    return identifiant


def joindre_rapports(session: Session, entreprise_id: UUID, dossier: Path) -> None:
    for titre, fichier in (
        ("Synthèse du design organisationnel", "design/synthese.md"),
        ("Où placer les agents", "design/scoring.md"),
        ("Screening", "screening.md"),
    ):
        session.add(
            Rapport(
                entreprise_id=entreprise_id,
                titre=titre,
                contenu=(dossier / "rapports" / fichier).read_text("utf-8"),
                auteur=AUTEUR,
            )
        )
