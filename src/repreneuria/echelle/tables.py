"""Comptes, droits et traces d'accès. Hors de portée du code métier : un rôle à part en base."""

from datetime import datetime
from typing import Any, ClassVar, Literal, get_args
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise

RoleAcces = Literal["proprietaire", "analyste", "valideur", "lecteur"]
RoleOrganisation = Literal["proprietaire", "analyste"]


def _role_connu(colonne: str, litteral: object, table: str) -> CheckConstraint:
    liste = ", ".join(f"'{x}'" for x in get_args(litteral))
    return CheckConstraint(f"{colonne} IN ({liste})", name=f"{table}_{colonne}_connu")


class Utilisateur(Base):
    """Invité par courriel, lié au service d'identité ensuite. Aucun mot de passe."""

    __tablename__ = "utilisateur"
    __table_args__ = (
        UniqueConstraint("emetteur", "sujet", name="uq_utilisateur_identite"),
        _role_connu("role_organisation", RoleOrganisation, "utilisateur"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organisation_id: Mapped[UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    courriel: Mapped[str] = mapped_column(unique=True)  # en minuscules
    nom: Mapped[str]
    emetteur: Mapped[str | None]
    sujet: Mapped[str | None]
    # Vaut pour toutes les entreprises de l'organisation. Vide : les seules lignes de `membre`.
    role_organisation: Mapped[RoleOrganisation | None]
    actif: Mapped[bool] = mapped_column(default=True)
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Membre(DansEntreprise, Base):
    __tablename__ = "membre"
    LIENS: ClassVar[dict[str, str]] = {"unite_id": "unite"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "utilisateur_id", name="uq_membre"),
        _role_connu("role", RoleAcces, "membre"),
    ]

    utilisateur_id: Mapped[UUID] = mapped_column(
        ForeignKey("utilisateur.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[RoleAcces]
    # Un valideur ne voit que les demandes adressées à ce rôle de l'entreprise (`role:comptable`)
    role_metier: Mapped[str | None]
    # Un analyste peut être limité à une unité
    unite_id: Mapped[UUID | None]


class SessionWeb(Base):
    """Seule l'empreinte du jeton est gardée : lire cette table ne permet pas de se connecter."""

    __tablename__ = "session_web"

    empreinte: Mapped[str] = mapped_column(primary_key=True)
    utilisateur_id: Mapped[UUID] = mapped_column(
        ForeignKey("utilisateur.id", ondelete="CASCADE"), index=True
    )
    entreprise_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entreprise.id", ondelete="SET NULL")
    )
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fin_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # jamais prolongée


class ConnexionEnCours(Base):
    """Entre le départ vers le service d'identité et le retour. À usage unique."""

    __tablename__ = "connexion_en_cours"

    empreinte: Mapped[str] = mapped_column(primary_key=True)
    nonce: Mapped[str]
    verificateur: Mapped[str]
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class JournalAcces(Base):
    """Qui a consulté ou modifié quoi. Reste après la suppression d'une entreprise."""

    __tablename__ = "journal_acces"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organisation_id: Mapped[UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    utilisateur: Mapped[str]
    entreprise: Mapped[UUID | None]  # sans clé étrangère, voulu
    methode: Mapped[str]
    chemin: Mapped[str]
    statut: Mapped[int]
    le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp(), index=True
    )


class Rapport(DansEntreprise, Base):
    __tablename__ = "rapport"

    titre: Mapped[str]
    contenu: Mapped[str]  # Markdown
    auteur: Mapped[str]
