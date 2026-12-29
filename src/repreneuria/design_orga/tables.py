"""Notation d'une tâche : ses attributs, l'agent qui lui conviendrait, la voie de capture."""

from typing import Any, ClassVar, Literal, get_args
from uuid import UUID

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation import valeurs as v
from repreneuria.coeur.organisation.tables import Fait

TypeAgent = Literal[
    "extracteur",
    "classeur",
    "rapprocheur",
    "redacteur",
    "analyste",
    "veilleur",
    "coordinateur",
    "verificateur",
]
Service = Literal[
    "prospection",
    "devis",
    "administration_des_ventes",
    "comptes_clients",
    "achats",
    "service_client",
    "comptabilite_fournisseurs",
    "recouvrement",
    "tresorerie_et_pilotage",
    "ressources_humaines",
    "conformite",
    "direction",
]


def _parmi(colonne: str, litteral: object) -> CheckConstraint:
    liste = ", ".join(f"'{x}'" for x in get_args(litteral))
    return CheckConstraint(f"{colonne} IN ({liste})", name=f"notation_{colonne}_connu")


class NotationTache(Fait, Base):
    """Une fois validée, elle s'applique à la tâche. La voie de capture se confirme à part."""

    __tablename__ = "notation_tache"
    LIENS: ClassVar[dict[str, str]] = {"tache_id": "tache"}
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "tache_id", name="uq_notation_tache"),
        _parmi("entrees", v.Entrees),
        _parmi("regles", v.Regles),
        _parmi("nature", v.Nature),
        _parmi("tolerance_erreur", v.ToleranceErreur),
        _parmi("donnees_disponibles", v.DonneesDisponibles),
        _parmi("voie_capture", v.VoieCapture),
        _parmi("type_agent", TypeAgent),
        _parmi("service", Service),
    ]

    tache_id: Mapped[UUID]
    entrees: Mapped[v.Entrees]
    regles: Mapped[v.Regles]
    nature: Mapped[v.Nature]
    tolerance_erreur: Mapped[v.ToleranceErreur]
    donnees_disponibles: Mapped[v.DonneesDisponibles]
    type_agent: Mapped[TypeAgent | None]
    service: Mapped[Service | None]
    voie_capture: Mapped[v.VoieCapture] = mapped_column(default="confort")
    capture_confirmee: Mapped[bool] = mapped_column(default=False)
    justification: Mapped[str]
