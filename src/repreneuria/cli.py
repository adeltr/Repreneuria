"""Ligne de commande `repreneuria`."""

from typing import Annotated

import typer

from repreneuria import __version__
from repreneuria.coeur import bdd

app = typer.Typer(no_args_is_help=True, help="Reprise de PME et transformation par l'IA.")
app_bdd = typer.Typer(no_args_is_help=True, help="Base de données.")
app.add_typer(app_bdd, name="bdd")


def _afficher_version(valeur: bool) -> None:
    if valeur:
        typer.echo(f"repreneuria {__version__}")
        raise typer.Exit


@app.callback()
def principal(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_afficher_version, is_eager=True, help="Version."),
    ] = False,
) -> None:
    """Point d'entrée commun à toutes les commandes."""


@app_bdd.command("migrer")
def bdd_migrer() -> None:
    """Applique les migrations à la base désignée par DATABASE_URL."""
    try:
        bdd.migrer()
    except bdd.ConfigurationManquante as erreur:
        typer.echo(str(erreur), err=True)
        raise typer.Exit(1) from erreur
    typer.echo("Migrations appliquées.")
