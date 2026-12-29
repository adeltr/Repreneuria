"""Les tests tournent sur une vraie base PostgreSQL, distincte de celle de développement."""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, make_url, text

from repreneuria.coeur.bdd import creer_moteur, migrer

URL_LOCALE = "postgresql+pg8000://repreneuria:repreneuria@localhost:5432/repreneuria_test"


@pytest.fixture(scope="session")
def url_test() -> str:
    """Crée une base vierge. Le suffixe `_test` protège les autres bases."""
    url = os.environ.get("DATABASE_URL_TEST", URL_LOCALE)
    nom = make_url(url).database or ""
    if not nom.endswith("_test") or not nom.isidentifier():
        raise RuntimeError(f"La base de test doit finir par `_test` : {nom!r}")
    admin = create_engine(make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connexion:
        connexion.execute(text(f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)'))
        connexion.execute(text(f'CREATE DATABASE "{nom}"'))
    admin.dispose()
    migrer(url)
    return url


@pytest.fixture(scope="session")
def moteur(url_test: str) -> Iterator[Engine]:
    moteur = creer_moteur(url_test)
    yield moteur
    moteur.dispose()
