"""Tâches de référence par métier (O*NET), chargées une fois pour toutes les entreprises.

Mention obligatoire : ce projet utilise des informations de la base O*NET 31.1 du
Département du travail des États-Unis (USDOL/ETA), sous licence CC BY 4.0. O*NET est une
marque de l'USDOL/ETA.
"""

import csv
import io

from sqlalchemy import UniqueConstraint, delete, insert, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource

SOURCE = "onet"
VERSION = "31.1"
URL = "https://www.onetcenter.org/dl_files/database/db_31_1_csv/task_statements.csv"


class TacheReference(Base):
    """Commune à toutes les entreprises : un référentiel ne porte pas d'`entreprise_id`."""

    __tablename__ = "tache_reference"
    __table_args__ = (UniqueConstraint("referentiel", "code_tache"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    referentiel: Mapped[str]
    version: Mapped[str]
    code_metier: Mapped[str] = mapped_column(index=True)
    metier: Mapped[str]
    code_tache: Mapped[str]
    libelle: Mapped[str]
    type_tache: Mapped[str | None]


def charger_onet(session: Session, client: ClientExterne) -> int:
    """Remplace les tâches O*NET par celles de la version courante ; rend leur nombre."""
    texte = client.lire_texte(SOURCE, URL, objet=f"tâches O*NET {VERSION}")
    lecteur = csv.DictReader(io.StringIO(texte.lstrip("\ufeff")))
    try:
        lignes = [
            {
                "referentiel": SOURCE,
                "version": VERSION,
                "code_metier": x["O*NET-SOC Code"],
                "metier": x["Title"],
                "code_tache": x["Task ID"],
                "libelle": x["Task"],
                "type_tache": x["Task Type"] or None,
            }
            for x in lecteur
        ]
    except KeyError as erreur:
        raise ErreurSource(f"{SOURCE} : colonne absente {erreur}") from erreur
    if not lignes:
        raise ErreurSource(f"{SOURCE} : référentiel vide")
    session.execute(delete(TacheReference).where(TacheReference.referentiel == SOURCE))
    session.execute(insert(TacheReference), lignes)
    return len(lignes)


def taches_du_metier(session: Session, code_onet: str) -> list[TacheReference]:
    requete = select(TacheReference).where(
        TacheReference.referentiel == SOURCE, TacheReference.code_metier == code_onet
    )
    return list(session.scalars(requete.order_by(TacheReference.id)))
