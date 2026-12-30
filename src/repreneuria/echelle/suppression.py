"""Efface une entreprise : lignes, fichiers, traces et mémoire. Irréversible."""

import re
import shutil
from pathlib import Path
from uuid import UUID

from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from repreneuria.coeur.bdd import moteur_acces, moteur_entreprise, ouvrir_session
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.donnees.pilote.tables import DossierPilote


class ConfirmationInvalide(ValueError):
    """Le nom retapé n'est pas celui de l'entreprise."""


def supprimer_entreprise(
    moteur: Engine, organisation_id: UUID, entreprise_id: UUID, nom_retape: str, racines: list[Path]
) -> None:
    """`racines` : dossiers qui contiennent un sous-dossier par pilote (`pilotes`, `dossiers`).

    Le journal d'accès reste : il dit qui a fait quoi, sans rien du contenu. Les sauvegardes
    déjà faites gardent l'entreprise jusqu'à leur expiration (`docs/exploitation.md`).
    """
    with ouvrir_session(moteur_acces(moteur, organisation_id)) as s:
        entreprise = s.get(Entreprise, entreprise_id)
        if entreprise is None:
            raise LookupError("Entreprise introuvable")
        if nom_retape.strip() != entreprise.nom:
            raise ConfirmationInvalide("Retaper le nom exact de l'entreprise pour la supprimer")
    with Session(moteur_entreprise(moteur, entreprise_id)) as s2:
        codes = list(s2.scalars(select(DossierPilote.code)))
    dossiers = [r / c for r in racines for c in codes if re.fullmatch(r"[a-z0-9_-]+", c)]
    for dossier in dossiers:
        if dossier.is_symlink():
            raise ConfirmationInvalide(f"{dossier} est un lien : le retirer à la main")
    # Les fichiers d'abord : si l'un résiste, l'entreprise est encore là et l'on recommence.
    for dossier in dossiers:
        if dossier.is_dir():
            shutil.rmtree(dossier)
    with ouvrir_session(moteur_acces(moteur, organisation_id)) as s:
        s.execute(delete(Entreprise).where(Entreprise.id == entreprise_id))
