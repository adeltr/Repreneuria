"""Offres du Guichet-Emplois : tension et salaires d'un métier. L'employeur n'y est pas nommé."""

import csv
import io
from pathlib import Path
from statistics import median

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource

SOURCE = "guichet-emplois"
URL = "https://open.canada.ca/data/api/3/action/package_show"
JEU = "ea639e28-c0fc-48bf-b5dd-b8899bd43072"
_CNP, _METIER = "Code CNP 2021", "Code CNP21 nom"


class MarcheDuTravail(Modele):
    cnp: str
    metier: str
    province: str | None
    offres: int
    postes: int
    salaire_horaire_median: float | None  # milieu de la fourchette, dollars canadiens
    salaires_lus: int


def dernier_fichier(client: ClientExterne) -> Path:
    """Le mois le plus récent, en français. Le jeu les liste du plus récent au plus ancien."""
    jeu = client.lire_json(SOURCE, URL, {"id": JEU}, objet="offres d'emploi", age_max_jours=20)
    adresse = next((r["url"] for r in jeu["result"]["resources"] if "-fr-" in r["url"]), None)
    if adresse is None:
        raise ErreurSource(f"{SOURCE} : aucun fichier en français")
    return client.telecharger(SOURCE, adresse, objet="offres d'emploi du mois")


def _nombre(texte: str | None) -> float | None:
    try:
        return float((texte or "").replace(",", ".").replace("\u00a0", "").replace(" ", ""))
    except ValueError:
        return None


def marche(fichier: Path, cnp: str, province: str | None = None) -> MarcheDuTravail:
    """`cnp` : code national de profession 2021, à cinq chiffres."""
    if not cnp.isdigit() or len(cnp) != 5:
        raise ValueError(f"Code CNP 2021 invalide : {cnp!r}")
    offres = postes = 0
    metier, salaires = "", []
    with io.TextIOWrapper(fichier.open("rb"), "utf-16") as flux:
        for x in csv.DictReader(flux, delimiter="\t"):
            if (x[_CNP] or "").strip().zfill(5) != cnp:
                continue
            if province and (x["Provinces/Territoires"] or "").strip() != province:
                continue
            offres += 1
            postes += int(_nombre(x["Nombre de postes vacants"]) or 1)
            metier = metier or (x[_METIER] or "").strip()
            bas, haut = _nombre(x["Salaire Minimum"]), _nombre(x["Salaire Maximum"])
            if bas and "heure" in (x["Salaire par"] or "").lower():
                salaires.append((bas + max(haut or bas, bas)) / 2)
    return MarcheDuTravail(
        cnp=cnp,
        metier=metier,
        province=province,
        offres=offres,
        postes=postes,
        salaire_horaire_median=round(median(salaires), 2) if salaires else None,
        salaires_lus=len(salaires),
    )
