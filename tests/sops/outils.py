"""`negoce` menée jusqu'aux SOPs, avec les réponses de modèle enregistrées."""

from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.echelle.exemple import preparer_exemple

NEGOCE = Path(__file__).parents[2] / "donnees_test/negoce"


def preparer_negoce(moteur: Engine, sortie: Path) -> UUID:
    with Session(moteur) as session:
        identifiant = preparer_exemple(session, NEGOCE, sortie)
        session.commit()
    return identifiant
