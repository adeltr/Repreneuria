"""Commandes `repreneuria execution` : essai simulé, validation, tableau de bord."""

import re
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from sqlalchemy import select
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.revue.app import creer_app
from repreneuria.cli_ontologie import Cible, est_de_test, ouvrir_entreprise
from repreneuria.coeur import bdd
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.valeur.parametres import SCENARIOS, parametres_de_depart
from repreneuria.design_orga.dossier import Atelier as AtelierDesign
from repreneuria.execution.essai.pieces import GENERATEURS, Dossier
from repreneuria.execution.essai.simulation import (
    AUTEUR,
    ModeleSimule,
    connecteurs,
    vider_la_file,
)
from repreneuria.execution.mesure.service import (
    mesurer_etapes,
    proposer_recalibrage,
    signaler_erreur_grave,
    valeur_realisee,
)
from repreneuria.execution.moteur.lanceur import (
    Atelier,
    deposer,
    etats,
    remettre_en_file,
    traiter,
    version_active,
)
from repreneuria.execution.tables import Execution
from repreneuria.execution.validation.pages import brancher
from repreneuria.execution.validation.service import arreter, relancer_les_retards, reprendre
from repreneuria.sops.registre import RegistreSops
from repreneuria.sops.schema import lire_sop

app = typer.Typer(no_args_is_help=True, help="Faire tourner les SOPs, sous contrôle humain.")
Sop = Annotated[str, typer.Argument(help="Nom de la SOP, par exemple payer-les-fournisseurs.")]
GRAINE = 7


def _reserver_a_l_essai(cible: str) -> None:
    if not est_de_test(cible):
        raise typer.BadParameter(
            "Seule une entreprise de test s'exécute : aucun connecteur réel n'existe encore."
        )


def _dossiers(nom: str, nombre: int) -> dict[str, Dossier]:
    if nom not in GENERATEURS:
        raise typer.BadParameter(f"SOP sans dossiers d'essai. Au choix : {', '.join(GENERATEURS)}")
    return {d.cle: d for d in GENERATEURS[nom](nombre, GRAINE)}


def _deja_deposes(session: Session, depot: Depot) -> dict[str, Dossier]:
    """Recrée les dossiers déjà en base : le générateur est stable."""
    connus: dict[str, Dossier] = {}
    for nom in GENERATEURS:
        cles = session.scalars(
            select(Execution.cle_dossier).where(
                Execution.entreprise_id == depot.entreprise_id, Execution.sop == nom
            )
        )
        rangs = [int(m[1]) for c in cles if (m := re.search(rf"-{GRAINE}-(\d+)$", c))]
        if rangs:
            connus |= _dossiers(nom, max(rangs) + 1)
    return connus


def _atelier(depot: Depot, dossiers: dict[str, Dossier], erreurs: float) -> Atelier:
    return Atelier(
        bdd.creer_moteur(),
        depot.entreprise_id,
        connecteurs(dossiers),
        ModeleSimule(dossiers, erreurs),
        "simule",
    )


@app.command("essayer")
def essayer(
    cible: Cible,
    sop: Sop,
    nombre: Annotated[int, typer.Option(min=1, max=20_000)] = 60,
    erreurs: Annotated[float, typer.Option(min=0, max=1, help="Part d'erreurs du modèle.")] = 0.03,
    laisser: Annotated[
        bool, typer.Option(help="Laisse les demandes ouvertes, pour les trancher à l'écran.")
    ] = False,
) -> None:
    """Fait tourner une SOP sur des dossiers inventés, avec un modèle et un valideur simulés."""
    _reserver_a_l_essai(cible)
    nouveaux = _dossiers(sop, nombre)
    with ouvrir_entreprise(cible) as (session, depot):
        registre = RegistreSops(session, depot)
        for v in registre.dernieres():
            if v.nom == sop and v.statut == "brouillon":
                registre.valider(v, AUTEUR)
        ajouts = deposer(
            session, depot.entreprise_id, sop, [(c, d.piece) for c, d in nouveaux.items()]
        )
        session.commit()
        dossiers = _deja_deposes(session, depot)
        atelier = _atelier(depot, dossiers, erreurs)
        try:
            traiter(atelier, sop)
            decisions = 0 if laisser else vider_la_file(atelier, session, dossiers, sop)
            bilan = etats(session, depot.entreprise_id, sop)
        finally:
            atelier.moteur.dispose()
    typer.echo(f"{ajouts} dossiers ajoutés, {decisions} décisions simulées")
    typer.echo(", ".join(f"{n} {e.replace('_', ' ')}" for e, n in sorted(bilan.items())))
    typer.echo("Essai simulé : il éprouve la mécanique, il ne prouve aucun gain.")


@app.command("revoir")
def revoir(cible: Cible, port: Annotated[int, typer.Option(min=1024, max=65535)] = 8000) -> None:
    """Ouvre la revue avec les validations et le tableau de bord, sur cette machine seulement."""
    _reserver_a_l_essai(cible)
    with ouvrir_entreprise(cible) as (session, depot):
        atelier = _atelier(depot, _deja_deposes(session, depot), 0.0)
    revue = creer_app(atelier.moteur, atelier.entreprise_id)
    brancher(revue, atelier, simule=True)
    typer.echo(f"Revue ouverte : http://localhost:{port}/validations (Ctrl+C pour arrêter)")
    uvicorn.run(revue, host="127.0.0.1", port=port, log_level="warning")


@app.command("relancer")
def relancer(cible: Cible) -> None:
    """Relance ou escalade les demandes en retard. N'exécute jamais rien."""
    with ouvrir_entreprise(cible) as (session, depot):
        atelier = _atelier(depot, {}, 0.0)
        comptes = relancer_les_retards(atelier, session)
        atelier.moteur.dispose()
    typer.echo(f"{comptes['relancees']} relancées, {comptes['escaladees']} escaladées")


@app.command("reprendre-erreurs")
def reprendre_erreurs(cible: Cible, sop: Sop) -> None:
    """Remet en file les dossiers tombés en panne."""
    with ouvrir_entreprise(cible) as (session, depot):
        nombre = remettre_en_file(session, depot.entreprise_id, sop)
    typer.echo(f"{nombre} dossiers remis en file")


Auteur = Annotated[str, typer.Option(help="Votre nom.")]
SopFacultative = Annotated[str | None, typer.Option(help="Sans elle : tous les agents.")]


@app.command("arreter")
def arreter_les_agents(
    cible: Cible,
    auteur: Auteur,
    motif: Annotated[str, typer.Option()],
    sop: SopFacultative = None,
) -> None:
    """Arrêt d'urgence d'une SOP ou de tous les agents."""
    with ouvrir_entreprise(cible) as (session, depot):
        arreter(session, depot.entreprise_id, auteur, motif, sop)
    typer.echo(f"À l'arrêt : {sop or 'tous les agents'}")


@app.command("remettre-en-marche")
def remettre_en_marche(cible: Cible, auteur: Auteur, sop: SopFacultative = None) -> None:
    """Lève un arrêt d'urgence."""
    with ouvrir_entreprise(cible) as (session, depot):
        nombre = reprendre(session, depot.entreprise_id, auteur, sop)
    typer.echo("Remis en marche" if nombre else "Aucun arrêt en cours")


@app.command("signaler-erreur")
def signaler_erreur(
    cible: Cible,
    sop: Sop,
    etape: str,
    auteur: Auteur,
    motif: Annotated[str, typer.Option()],
) -> None:
    """Signale une erreur grave : l'étape perd aussitôt un niveau d'autonomie."""
    with ouvrir_entreprise(cible) as (session, depot):
        contenu = lire_sop(version_active(session, depot.entreprise_id, sop).contenu)
        niveau = signaler_erreur_grave(session, depot.entreprise_id, contenu, etape, motif, auteur)
    typer.echo(f"« {etape} » passe au niveau {niveau}")


@app.command("mesurer")
def mesurer(cible: Cible) -> None:
    """Compare valeur prévue et réalisée, et recalcule le MOIC avec les valeurs mesurées."""
    p = parametres_de_depart()
    with ouvrir_entreprise(cible) as (session, depot):
        realise: dict[str, float] = {}
        for v in RegistreSops(session, depot).dernieres():
            if not etats(session, depot.entreprise_id, v.nom):
                continue
            sop = lire_sop(version_active(session, depot.entreprise_id, v.nom).contenu)
            valeur = valeur_realisee(session, depot, sop, p)
            realise[sop.processus] = valeur.annualisee_eur
            r = proposer_recalibrage(mesurer_etapes(session, depot.entreprise_id, sop), valeur, p)
            typer.echo(
                f"{sop.processus}, {valeur.dossiers} dossiers : {valeur.annualisee_eur:.0f} € par "
                f"an mesurés, {valeur.prevue_an_eur:.0f} € prévus. Temps libéré : "
                f"{r['part_liberee_mesuree']:.0%}, supposé {r['part_liberee_actuelle']:.0%}"
            )
        if not realise:
            raise typer.BadParameter("Aucune SOP exécutée : lancer `execution essayer` d'abord")
        comparaison = AtelierDesign(session, depot, Path("dossiers")).moic_realise(realise)
    for s in SCENARIOS:
        typer.echo(f"MOIC {s} : {comparaison.apres[s]:.2f}x")
    if est_de_test(cible):
        typer.echo("Essai simulé : ces valeurs ne prouvent aucun gain.")
