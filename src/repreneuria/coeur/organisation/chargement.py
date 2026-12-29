"""Chargement d'une entreprise décrite dans un fichier YAML.

Chaque liste porte le nom de sa table. Une ligne se nomme par `cle` ; une colonne `xxx_id`
s'écrit `xxx` et contient la clé de la ligne visée. Sans précision, une ligne est une
saisie humaine validée.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import ENTITES, Entreprise


class FichierInvalide(ValueError):
    """Le fichier ne décrit pas une entreprise."""


def lire_fichier(chemin: Path) -> dict[str, Any]:
    donnees = yaml.safe_load(chemin.read_text("utf-8"))
    if not isinstance(donnees, dict):
        raise FichierInvalide(f"{chemin} ne contient pas une entreprise")
    return donnees


def charger(session: Session, donnees: Mapping[str, Any]) -> UUID:
    tables = {table.__tablename__: table for table in ENTITES}
    inconnues = set(donnees) - set(tables) - {"entreprise"}
    if inconnues or "entreprise" not in donnees:
        raise FichierInvalide(f"Sections inconnues ou absentes : {sorted(inconnues)}")
    entreprise = Entreprise(**donnees["entreprise"])
    session.add(entreprise)
    session.flush()
    depot = Depot(session, entreprise.id)
    cles: dict[tuple[str, str], UUID] = {}

    for nom, table in tables.items():
        for rang, ligne in enumerate(donnees.get(nom, [])):
            champs = {"source": "saisie", "statut": "valide", **ligne}
            if champs["source"] != "saisie" and "statut" not in ligne:
                champs["statut"] = "propose"
            cle = str(champs.pop("cle", f"#{rang}"))
            for colonne, cible in table.LIENS.items():
                champ = colonne.removesuffix("_id")
                if (reference := champs.pop(champ, None)) is not None:
                    if (cible, str(reference)) not in cles:
                        raise FichierInvalide(f"{nom} {cle} : {cible} inconnu(e) « {reference} »")
                    champs[colonne] = cles[cible, str(reference)]
            if (nom, cle) in cles:
                raise FichierInvalide(f"Clé en double dans {nom} : {cle}")
            try:
                fait = table(**champs)
            except TypeError as erreur:
                raise FichierInvalide(f"{nom} {cle} : {erreur}") from erreur
            cles[nom, cle] = depot.ajouter(fait).id
    return entreprise.id
