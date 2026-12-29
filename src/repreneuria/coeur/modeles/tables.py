"""Trace des appels aux modèles, par entreprise."""

from sqlalchemy.orm import Mapped, Session

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.modeles.client import Appel
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import DansEntreprise


class AppelModele(DansEntreprise, Base):
    __tablename__ = "appel_modele"

    modele: Mapped[str]
    etape: Mapped[str]
    duree_s: Mapped[float]
    jetons_entree: Mapped[int]
    jetons_sortie: Mapped[int]
    reussi: Mapped[bool]


class JournalAppels:
    """Journal à passer au client : chaque appel devient une ligne `appel_modele`."""

    def __init__(self, session: Session, depot: Depot) -> None:
        self._session = session
        self._entreprise_id = depot.entreprise_id

    def __call__(self, appel: Appel) -> None:
        self._session.add(AppelModele(entreprise_id=self._entreprise_id, **appel.model_dump()))
        self._session.flush()
