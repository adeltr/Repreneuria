"""Dossier d'une PME pilote."""

from datetime import date
from typing import Any, ClassVar

from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation.tables import DansEntreprise


class DossierPilote(DansEntreprise, Base):
    __tablename__ = "dossier_pilote"
    REGLES: ClassVar[list[Any]] = [UniqueConstraint("code", name="uq_dossier_pilote_code")]

    code: Mapped[str]
    accord_reference: Mapped[str]
    accord_date: Mapped[date]
    correspondance_validee_par: Mapped[str]
