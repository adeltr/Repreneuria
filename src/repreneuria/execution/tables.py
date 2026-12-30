"""État des exécutions. Une étape, une décision ou une action n'y figure qu'une fois."""

from datetime import datetime
from typing import Any, ClassVar, Literal, get_args
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, LargeBinary, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise

EtatExecution = Literal["en_file", "en_attente", "terminee", "refusee", "en_erreur"]
Genre = Literal["validation", "escalade", "humain", "echantillon"]
StatutDemande = Literal["ouverte", "acceptee", "corrigee", "refusee"]


def _parmi(colonne: str, litteral: object, table: str) -> CheckConstraint:
    liste = ", ".join(f"'{x}'" for x in get_args(litteral))
    return CheckConstraint(f"{colonne} IN ({liste})", name=f"{table}_{colonne}_connu")


class Execution(DansEntreprise, Base):
    """Un dossier traité par une version de SOP."""

    __tablename__ = "execution"
    REGLES: ClassVar[list[Any]] = [
        # Un même dossier n'entre qu'une fois dans une SOP.
        UniqueConstraint("entreprise_id", "sop", "cle_dossier", name="uq_execution_dossier"),
        _parmi("etat", EtatExecution, "execution"),
    ]

    sop: Mapped[str] = mapped_column(index=True)
    version: Mapped[int]
    cle_dossier: Mapped[str]
    etat: Mapped[EtatExecution] = mapped_column(default="en_file", index=True)
    piece: Mapped[dict[str, Any]] = mapped_column(JSONB)
    donnees: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cout_eur: Mapped[float] = mapped_column(default=0)
    erreur: Mapped[str | None]
    debut: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExecutionEtape(DansEntreprise, Base):
    __tablename__ = "execution_etape"
    LIENS: ClassVar[dict[str, str]] = {"execution_id": "execution"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "execution_id", "etape", name="uq_execution_etape")
    ]

    execution_id: Mapped[UUID] = mapped_column(index=True)
    etape: Mapped[str]
    type_agent: Mapped[str | None]
    niveau: Mapped[int | None]
    entree: Mapped[dict[str, Any]] = mapped_column(JSONB)
    sortie: Mapped[dict[str, Any]] = mapped_column(JSONB)
    signalements: Mapped[list[str]] = mapped_column(JSONB)
    duree_s: Mapped[float]
    jetons: Mapped[int]
    cout_eur: Mapped[float]


class PointReprise(DansEntreprise, Base):
    """Dernier état connu d'un workflow en attente (points de reprise de LangGraph)."""

    __tablename__ = "point_reprise"
    LIENS: ClassVar[dict[str, str]] = {"execution_id": "execution"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "execution_id", name="uq_point_reprise")
    ]

    execution_id: Mapped[UUID]
    format: Mapped[str]
    contenu: Mapped[bytes] = mapped_column(LargeBinary)


class ActionFaite(DansEntreprise, Base):
    """Boîte d'envoi : l'action est écrite ici, dans la transaction de l'étape. Un connecteur
    réel la relève ensuite. Une reprise ne peut donc ni la perdre ni la doubler."""

    __tablename__ = "action_faite"
    LIENS: ClassVar[dict[str, str]] = {"execution_id": "execution"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "execution_id", "etape", name="uq_action_faite")
    ]

    execution_id: Mapped[UUID] = mapped_column(index=True)
    etape: Mapped[str]
    outil: Mapped[str]
    action: Mapped[str]
    contenu: Mapped[dict[str, Any]] = mapped_column(JSONB)


class DemandeValidation(DansEntreprise, Base):
    __tablename__ = "demande_validation"
    LIENS: ClassVar[dict[str, str]] = {"execution_id": "execution"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "execution_id", "etape", name="uq_demande_validation"),
        _parmi("genre", Genre, "demande"),
        _parmi("statut", StatutDemande, "demande"),
    ]

    execution_id: Mapped[UUID] = mapped_column(index=True)
    sop: Mapped[str] = mapped_column(index=True)
    etape: Mapped[str]
    genre: Mapped[Genre]
    role: Mapped[str] = mapped_column(index=True)
    motifs: Mapped[list[str]] = mapped_column(JSONB)
    proposition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    contexte: Mapped[dict[str, Any]] = mapped_column(JSONB)
    champs: Mapped[dict[str, str]] = mapped_column(JSONB)  # ce que l'humain peut corriger
    echeance: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    relances: Mapped[int] = mapped_column(default=0)
    statut: Mapped[StatutDemande] = mapped_column(default="ouverte", index=True)
    auteur: Mapped[str | None]
    motif_decision: Mapped[str | None]
    correction: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    minutes: Mapped[float | None]  # temps passé, mesuré à l'écran ou simulé
    decidee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NiveauAutonomie(DansEntreprise, Base):
    """Niveau en vigueur d'une étape, quand il diffère de la SOP. Le dernier compte."""

    __tablename__ = "niveau_autonomie"

    sop: Mapped[str] = mapped_column(index=True)
    etape: Mapped[str]
    niveau: Mapped[int]
    motif: Mapped[str]
    auteur: Mapped[str]


class Pause(DansEntreprise, Base):
    """Arrêt d'urgence. `sop` vide : tous les agents de l'entreprise."""

    __tablename__ = "pause_agents"

    sop: Mapped[str | None]
    motif: Mapped[str]
    auteur: Mapped[str]
    levee_par: Mapped[str | None]


class Suppleance(DansEntreprise, Base):
    __tablename__ = "suppleance"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "role", name="uq_suppleance_role")
    ]

    role: Mapped[str]
    suppleant: Mapped[str]
    auteur: Mapped[str]


class Memoire(DansEntreprise, Base):
    """Corrections reçues par un agent. Jamais lue par une autre entreprise."""

    __tablename__ = "memoire"

    agent: Mapped[str] = mapped_column(index=True)
    champ: Mapped[str]
    propose: Mapped[str]
    corrige: Mapped[str]


class Evenement(DansEntreprise, Base):
    """Fin d'une SOP, pièce reçue, alerte d'un veilleur : ce qui peut en déclencher une autre."""

    __tablename__ = "evenement"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "nom", "cle", name="uq_evenement")
    ]

    nom: Mapped[str] = mapped_column(index=True)
    cle: Mapped[str]
    contenu: Mapped[dict[str, Any]] = mapped_column(JSONB)
    traite: Mapped[bool] = mapped_column(default=False, index=True)
