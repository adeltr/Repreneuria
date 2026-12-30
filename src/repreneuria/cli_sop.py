"""Commandes `repreneuria sop` : écrire, contrôler, lister."""

from pathlib import Path
from typing import Annotated

import typer

from repreneuria.cli_ontologie import DONNEES_TEST, Cible, est_de_test, ouvrir_entreprise
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.modeles.tables import JournalAppels
from repreneuria.design_orga.dossier import Atelier
from repreneuria.erreurs_cli import erreurs_lisibles
from repreneuria.sops.production import produire
from repreneuria.sops.registre import RegistreSops, SopInvalide, lire_strict, references
from repreneuria.sops.schema import FicheAgent, lire_fiche
from repreneuria.sops.validation import ReferencesSop, controler

app = typer.Typer(no_args_is_help=True, help="Procédures exécutables et fiches d'agents.")
DOSSIERS = Path("dossiers")


def _sortie(cible: str) -> Path:
    return (DONNEES_TEST if est_de_test(cible) else DOSSIERS) / cible / "sops"


@app.command("valider")
def valider(
    fichier: Path,
    entreprise: Annotated[
        str | None, typer.Option(help="Contrôle aussi rôles, outils et tâches de l'entreprise.")
    ] = None,
) -> None:
    """Contrôle un fichier de SOP et dit quoi corriger."""
    with erreurs_lisibles():
        sop = lire_strict(fichier.read_text("utf-8"))
        dossier = fichier.parent / "agents"
        fiches: dict[str, FicheAgent] | None = None
        if dossier.is_dir():
            fiches = {f.agent: f for f in map(lire_fiche, sorted(dossier.glob("*.yaml")))}
        refs = ReferencesSop()
        if entreprise:
            with ouvrir_entreprise(entreprise) as (_, depot):
                refs = references(depot)
        if problemes := controler(sop, refs, fiches):
            raise SopInvalide(problemes)
    typer.echo(f"SOP « {sop.sop} » : {len(sop.etapes)} étapes, aucun problème")


@app.command("ecrire")
def ecrire(
    cible: Cible,
    nombre: Annotated[int | None, typer.Option(min=1, max=10)] = None,
    processus: Annotated[str | None, typer.Option(help="Ce processus seul.")] = None,
    avec_modele: Annotated[
        bool, typer.Option(help="Laisse un modèle ajouter une précision à chaque consigne.")
    ] = False,
) -> None:
    """Écrit en brouillon les SOPs les mieux classées, leurs fiches et le processus actuel."""
    with ouvrir_entreprise(cible) as (session, depot):
        atelier = Atelier(session, depot, _sortie(cible).parent)
        client = (
            ClientModele.depuis_environnement(JournalAppels(session, depot))
            if avec_modele
            else None
        )
        productions = produire(atelier, client, _sortie(cible), nombre, processus)
    for x in productions:
        sop = x.ecrite.sop
        valeur = f"{sop.valeur_prevue.gain_net_an_eur['central']:,.0f}".replace(",", "\u202f")
        typer.echo(f"{sop.sop} : {len(sop.etapes)} étapes, {valeur} € par an prévus")
        if x.ecrite.precisions_refusees:
            typer.echo(f"  {x.ecrite.precisions_refusees} précision(s) du modèle refusée(s)")
        for alerte in x.ecrite.alertes:
            typer.echo(f"  À savoir : {alerte}")
        typer.echo(f"  {len(x.actuel.questions)} questions à poser à l'équipe")
    typer.echo(f"Écrit dans {_sortie(cible)}. À relire dans `ontologie revoir {cible}`, page SOPs")


@app.command("lister")
def lister(cible: Cible) -> None:
    """Dernière version de chaque SOP et son statut."""
    with ouvrir_entreprise(cible) as (session, depot):
        for v in RegistreSops(session, depot).dernieres():
            typer.echo(f"{v.nom}, version {v.version} : {v.statut.replace('_', ' ')}")
