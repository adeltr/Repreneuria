"""Une erreur attendue s'affiche en clair, sans trace Python."""

from collections.abc import Iterator
from contextlib import contextmanager

import typer
from sqlalchemy.exc import SQLAlchemyError

from repreneuria.avant_rachat.screening import LeviersNonValides
from repreneuria.coeur import bdd
from repreneuria.coeur.modeles.client import ErreurModele
from repreneuria.donnees.externe.client import ErreurSource
from repreneuria.donnees.externe.registre import SourceRefusee


@contextmanager
def erreurs_lisibles() -> Iterator[None]:
    """Une erreur attendue s'affiche en clair, sans trace Python."""
    try:
        yield
    except (
        bdd.ConfigurationManquante,
        ErreurModele,
        ErreurSource,
        LeviersNonValides,
        SourceRefusee,
        ValueError,
        LookupError,
        OSError,
    ) as erreur:
        typer.echo(f"Erreur : {erreur}", err=True)
        raise typer.Exit(1) from erreur
    except SQLAlchemyError as erreur:
        typer.echo(f"Erreur de base de données : {str(erreur).splitlines()[0]}", err=True)
        raise typer.Exit(1) from erreur
