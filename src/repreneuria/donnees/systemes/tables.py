"""Ce qu'une entreprise nous remet : exports de systèmes et documents, avant toute analyse."""

from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise


class ImportSysteme(DansEntreprise, Base):
    """Journal d'import : quoi, quand, par qui, depuis quel fichier."""

    __tablename__ = "import_systeme"

    type: Mapped[str]
    systeme: Mapped[str | None]  # logiciel d'où vient l'export
    fichier: Mapped[str]
    empreinte: Mapped[str]
    importe_par: Mapped[str]
    lignes_lues: Mapped[int]
    lignes_importees: Mapped[int]
    # Numéro de ligne et motif seulement : jamais le contenu rejeté.
    rejets: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class Enregistrement(DansEntreprise, Base):
    """Ligne d'un export, réduite aux champs mis en correspondance."""

    __tablename__ = "enregistrement"
    LIENS: ClassVar[dict[str, str]] = {"import_id": "import_systeme"}

    import_id: Mapped[UUID]
    type: Mapped[str] = mapped_column(index=True)
    rang: Mapped[int]  # parmi les lignes importées du fichier
    donnees: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Document(DansEntreprise, Base):
    __tablename__ = "document"
    REGLES: ClassVar[list[Any]] = [UniqueConstraint("entreprise_id", "nom", name="uq_document_nom")]

    nom: Mapped[str]
    type: Mapped[str]
    empreinte: Mapped[str]
    texte: Mapped[str]
