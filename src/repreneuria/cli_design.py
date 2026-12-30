"""Commandes `repreneuria design` : du diagnostic au scoring."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer

from repreneuria.cli_ontologie import DONNEES_TEST, Cible, est_de_test, ouvrir_entreprise
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.modeles.tables import JournalAppels
from repreneuria.coeur.organisation.tables import Capacite, Moat
from repreneuria.design_orga import essai
from repreneuria.design_orga.dossier import Atelier

app = typer.Typer(no_args_is_help=True, help="Design organisationnel, en cinq sous-étapes.")
DOSSIERS = Path("dossiers")
Brouillon = Annotated[bool, typer.Option(help="Accepte des faits que personne n'a validés.")]


def _sortie(cible: str) -> Path:
    """Le dossier d'un pilote reste hors du dépôt : `dossiers/` est ignoré par git."""
    if est_de_test(cible):
        return DONNEES_TEST / cible / "rapports/design"
    return DOSSIERS / cible


@contextmanager
def _atelier(cible: str, brouillon: bool) -> Iterator[Atelier]:
    with ouvrir_entreprise(cible) as (session, depot):
        yield Atelier(session, depot, _sortie(cible), brouillon)


def _client(atelier: Atelier, reponses: Path | None = None) -> ClientModele:
    client = ClientModele.depuis_environnement(JournalAppels(atelier.session, atelier.depot))
    if reponses:
        client.enregistrer_dans(reponses)
    return client


@app.command("diagnostic")
def diagnostic(cible: Cible, brouillon: Brouillon = False) -> None:
    """Cinq notes et sept constats au plus, avec leurs faits."""
    with _atelier(cible, brouillon) as atelier:
        resultat = atelier.diagnostic()
    for c in resultat.constats:
        typer.echo(f"- {c.titre}")
    typer.echo(f"Écrit dans {_sortie(cible)}/diagnostic.md")


@app.command("capacites")
def capacites(cible: Cible, brouillon: Brouillon = False) -> None:
    """Carte des capacités, classe et maturité."""
    with _atelier(cible, brouillon) as atelier:
        resultat = atelier.capacites(_client(atelier))
    for c in resultat:
        typer.echo(f"{c.classe:15} maturité {c.actuelle}, cible {c.cible}  {c.nom}")
    typer.echo(f"Écrit dans {_sortie(cible)}/capacites.md")


@app.command("taches")
def taches(cible: Cible, brouillon: Brouillon = False) -> None:
    """Temps, coût et attributs de chaque tâche."""
    with _atelier(cible, brouillon) as atelier:
        nombre = atelier.taches(_client(atelier))
    typer.echo(f"{nombre} tâches classées, à valider. Écrit dans {_sortie(cible)}/taches.md")


@app.command("structure")
def structure(cible: Cible, brouillon: Brouillon = False) -> None:
    """Options notées, rôles cibles, droits de décision, transition."""
    with _atelier(cible, brouillon) as atelier:
        resultat = atelier.structure()
    typer.echo(f"Option recommandée : {resultat.retenue.nom.lower()}")
    typer.echo(f"Écrit dans {_sortie(cible)}/structure-cible.md")


@app.command("scoring")
def scoring(cible: Cible, brouillon: Brouillon = False) -> None:
    """Où placer les agents, combien cela rapporte, et le MOIC recalculé."""
    with _atelier(cible, brouillon) as atelier:
        resultat = atelier.scoring()
    typer.echo(f"{len(resultat.sops)} SOPs candidates. Écrit dans {_sortie(cible)}/scoring.md")


@app.command("tout")
def tout(
    cible: Cible,
    brouillon: Brouillon = False,
    enregistrer_reponses: Annotated[
        Path | None, typer.Option(help="Garde les réponses du modèle (test seulement).")
    ] = None,
) -> None:
    """Enchaîne les cinq sous-étapes. Sans --brouillon, s'arrête au premier fait à valider."""
    if enregistrer_reponses and not est_de_test(cible):
        raise typer.BadParameter("Réservé à une entreprise de test.")
    with _atelier(cible, brouillon) as atelier:
        atelier.tout(_client(atelier, enregistrer_reponses))
    typer.echo(f"Dossier écrit dans {_sortie(cible)}")


@app.command("relire-essai")
def relire_essai(cible: Cible) -> None:
    """Simule les validations humaines d'E5 sur une entreprise de test."""
    if not est_de_test(cible):
        raise typer.BadParameter("Réservé à une entreprise de test : un pilote se relit vraiment.")
    dossier = DONNEES_TEST / cible
    with ouvrir_entreprise(cible) as (_, depot):
        if not depot.lister(Moat):
            essai.poser_moats(depot, dossier / "moats.yaml")
            typer.echo("MOATs posés")
        verite = json.loads((dossier / "verite.json").read_text("utf-8"))
        if depot.lister(Capacite, ["propose"]):
            part = essai.relire_capacites(depot, verite)
            typer.echo(f"Capacités relues. Rattachements justes du modèle : {part:.0%}")
        accord = essai.relire_notations(depot, verite)
    if accord.taches:
        detail = ", ".join(f"{a} {n:.0%}" for a, n in accord.par_attribut.items())
        typer.echo(f"{accord.taches} tâches relues. Catégories justes du modèle : {detail}")
        typer.echo(f"Même mode recommandé avant et après correction : {accord.meme_mode:.0%}")
