"""SOPs et fiches d'agent en base. Une modification crée une version ; rien n'est réécrit."""

from typing import Any, ClassVar, Literal, get_args

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise

StatutSop = Literal["brouillon", "validee", "en_service", "retiree"]


class SopVersion(DansEntreprise, Base):
    __tablename__ = "sop"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "nom", "version", name="uq_sop_version"),
        CheckConstraint(
            "statut IN (" + ", ".join(f"'{x}'" for x in get_args(StatutSop)) + ")",
            name="sop_statut_connu",
        ),
    ]

    nom: Mapped[str] = mapped_column(index=True)
    version: Mapped[int]
    statut: Mapped[StatutSop] = mapped_column(default="brouillon")
    contenu: Mapped[str]  # YAML neutre
    actuel: Mapped[str | None]  # processus d'aujourd'hui, pour comparer
    auteur: Mapped[str]


class FicheAgentVersion(DansEntreprise, Base):
    __tablename__ = "fiche_agent"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "nom", "version", name="uq_fiche_agent_version")
    ]

    nom: Mapped[str] = mapped_column(index=True)
    version: Mapped[int]
    contenu: Mapped[str]
    auteur: Mapped[str]
