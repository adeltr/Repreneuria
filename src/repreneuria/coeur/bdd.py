"""Accès à PostgreSQL."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

RACINE = Path(__file__).resolve().parents[3]


class Base(DeclarativeBase):
    """Base de toutes les tables."""


class ConfigurationManquante(RuntimeError):
    """Une variable d'environnement obligatoire est absente."""


def url_base() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise ConfigurationManquante("DATABASE_URL n'est pas définie (voir .env.example).")
    return url


def creer_moteur(url: str | None = None) -> Engine:
    return create_engine(url or url_base(), pool_pre_ping=True)


@contextmanager
def ouvrir_session(moteur: Engine) -> Iterator[Session]:
    """Session validée à la sortie, annulée si une erreur survient."""
    with Session(moteur) as session, session.begin():
        yield session


def migrer(url: str | None = None) -> None:
    """Applique toutes les migrations."""
    config = Config(str(RACINE / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", (url or url_base()).replace("%", "%%"))
    command.upgrade(config, "head")
