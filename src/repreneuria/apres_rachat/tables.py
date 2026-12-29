"""Ce qui précède un fait : passages lus, observations tirées de chaque source, contradictions."""

from typing import Any, ClassVar, Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise

TypeObservation = Literal["tache", "rattachement", "outil", "processus", "constat", "personne"]
StatutContradiction = Literal["ouverte", "tranchee"]


class Passage(DansEntreprise, Base):
    """Extrait d'un document, déjà pseudonymisé. C'est lui qu'une source désigne."""

    __tablename__ = "passage"
    LIENS: ClassVar[dict[str, str]] = {"document_id": "document"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "document_id", "rang", name="uq_passage_rang")
    ]

    document_id: Mapped[UUID]
    rang: Mapped[int]
    repere: Mapped[str]
    texte: Mapped[str]
    lu: Mapped[bool] = mapped_column(default=False)  # l'extraction reprend où elle s'est arrêtée
    rejets: Mapped[int] = mapped_column(default=0)  # éléments du modèle absents du passage


class Observation(DansEntreprise, Base):
    """Ce qu'une seule source affirme. Le rapprochement en tire des faits proposés."""

    __tablename__ = "observation"
    REGLES: ClassVar[list[Any]] = [
        CheckConstraint("confiance BETWEEN 0 AND 1", name="observation_confiance_borne")
    ]

    type: Mapped[str] = mapped_column(index=True)
    contenu: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source: Mapped[str]
    citation: Mapped[str]
    confiance: Mapped[float]
    # Le fait qu'elle appuie, une fois rapprochée
    entite: Mapped[str | None]
    fait_id: Mapped[UUID | None] = mapped_column(index=True)


class Contradiction(DansEntreprise, Base):
    __tablename__ = "contradiction"

    type: Mapped[str]
    objet: Mapped[str]
    # [{"valeur": texte, "source": source}, …], côte à côte
    versions: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    entite: Mapped[str | None]
    fait_id: Mapped[UUID | None]
    statut: Mapped[str] = mapped_column(default="ouverte")
    decision: Mapped[str | None]
    auteur: Mapped[str | None]
