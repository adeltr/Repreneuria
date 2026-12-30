"""Accès à PostgreSQL."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, event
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


# Rôles PostgreSQL sans connexion propre. Ni l'un ni l'autre ne possède les tables : la sécurité
# au niveau des lignes s'applique donc à eux, quel que soit l'utilisateur qui se connecte.
ROLE_ENTREPRISE = "repreneuria_entreprise"  # données d'une seule entreprise
ROLE_ACCES = "repreneuria_acces"  # comptes, sessions, liste des entreprises
_OPTION = "repreneuria_contexte"


def moteur_entreprise(moteur: Engine, entreprise_id: UUID) -> Engine:
    """Même réserve de connexions, mais la base ne montre que cette entreprise."""
    contexte = (ROLE_ENTREPRISE, "repreneuria.entreprise_id", str(entreprise_id))
    return cast(Engine, moteur.execution_options(**{_OPTION: contexte}))


def moteur_acces(moteur: Engine, organisation_id: UUID | None = None) -> Engine:
    """Tables de comptes. Sans organisation : seulement pendant la connexion."""
    contexte = (ROLE_ACCES, "repreneuria.organisation_id", str(organisation_id or ""))
    return cast(Engine, moteur.execution_options(**{_OPTION: contexte}))


@event.listens_for(Engine, "begin")
def _poser_le_contexte(connexion: Connection) -> None:
    """À chaque transaction, et pour elle seule : rien ne reste sur une connexion réutilisée."""
    contexte = connexion.get_execution_options().get(_OPTION)
    if contexte is None:
        return
    role, reglage, valeur = contexte
    connexion.exec_driver_sql("SELECT set_config(%s, %s, true)", (reglage, valeur))
    connexion.exec_driver_sql(f"SET LOCAL ROLE {role}")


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
