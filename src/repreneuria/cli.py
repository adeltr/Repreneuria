"""Ligne de commande `repreneuria`."""

from typing import Annotated

import typer

from repreneuria import __version__

app = typer.Typer(
    no_args_is_help=True, help="Reprise de PME et transformation par l'IA."
)


def _afficher_version(valeur: bool) -> None:
    if valeur:
        typer.echo(f"repreneuria {__version__}")
        raise typer.Exit


@app.callback()
def principal(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_afficher_version, is_eager=True, help="Version."
        ),
    ] = False,
) -> None:
    """Point d'entrée commun à toutes les commandes."""
