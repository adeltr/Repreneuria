"""ROME 4.0 : métiers et savoir-faire en français (France Travail, Licence Ouverte).

Sert à nommer une tâche avec des mots du métier et à rapprocher un intitulé de poste d'un métier.
"""

import csv
import io
import re
import zipfile
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.textes import normaliser, ressemblance
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.reel.metiers import TacheReference

SOURCE = "rome"
URL = "https://api.francetravail.fr/api-nomenclatureemploi/v1/open-data/csv"
SEUIL = 0.7
_BLOC_COMPETENCES, _SAVOIR_FAIRE = "5", "1"


class MetierProche(Modele):
    code: str
    metier: str
    appellation: str
    proximite: float


def _table(fichier: Path, nom: str) -> Iterator[dict[str, str]]:
    """Le numéro de version fait partie du nom des fichiers : il change chaque trimestre."""
    motif = re.compile(rf"unix_{nom}_v\d+_utf8\.csv")
    with zipfile.ZipFile(fichier) as archive:
        trouve = next((n for n in archive.namelist() if motif.fullmatch(n)), None)
        if trouve is None:
            raise ErreurSource(f"{SOURCE} : table absente, {nom}")
        with archive.open(trouve) as flux:
            yield from csv.DictReader(io.TextIOWrapper(flux, "utf-8-sig"))


def telecharger(client: ClientExterne) -> Path:
    return client.telecharger(SOURCE, URL, objet="ROME complet", age_max_jours=90)


def _version(fichier: Path) -> str:
    with zipfile.ZipFile(fichier) as archive:
        trouve = re.search(r"\d+", archive.read("version.txt").decode("utf-8", "replace"))
    return trouve[0] if trouve else "inconnue"


def charger_rome(session: Session, fichier: Path) -> int:
    """Remplace les savoir-faire du ROME ; rend leur nombre."""
    metiers = {x["code_rome"]: x["libelle_rome"] for x in _table(fichier, "referentiel_code_rome")}
    savoirs = {x["code_ogr"]: x for x in _table(fichier, "referentiel_competence")}
    coeur = {
        (x["code_rome"], x["code_ogr"])
        for x in _table(fichier, "coherence_item")
        if x["coeur_metier"] == "Principale"
    }
    version = _version(fichier)
    lignes = [
        {
            "referentiel": SOURCE,
            "version": version,
            "code_metier": x["code_rome"],
            "metier": metiers[x["code_rome"]],
            # Le même savoir-faire sert à plusieurs métiers.
            "code_tache": f"{x['code_rome']}-{x['code_ogr']}",
            "libelle": savoirs[x["code_ogr"]]["libelle_competence"],
            "type_tache": "coeur" if (x["code_rome"], x["code_ogr"]) in coeur else "secondaire",
        }
        for x in _table(fichier, "liens_rome_referentiels")
        if x["code_compo_bloc"] == _BLOC_COMPETENCES
        and x["code_rubrique"] == _SAVOIR_FAIRE
        and x["code_ogr"] in savoirs
        and x["code_rome"] in metiers
    ]
    if not lignes:
        raise ErreurSource(f"{SOURCE} : référentiel vide")
    session.execute(delete(TacheReference).where(TacheReference.referentiel == SOURCE))
    session.execute(insert(TacheReference), lignes)
    return len(lignes)


def _formes(appellation: str) -> list[str]:
    """« Acheteur / Acheteuse média » donne « Acheteur média » et « Acheteuse média »."""
    masculin, _, feminin = appellation.partition(" / ")
    if not feminin:
        return [masculin]
    mots, suite = masculin.split(), feminin.split()
    return [" ".join([*mots, *suite[len(mots) :]]), feminin]


def metiers_proches(fichier: Path, intitule: str, nombre: int = 3) -> list[MetierProche]:
    """Métiers dont une appellation ressemble à l'intitulé. À confirmer par un humain."""
    noms = {x["code_rome"]: x["libelle_rome"] for x in _table(fichier, "referentiel_code_rome")}
    voulu = normaliser(intitule)
    meilleurs: dict[str, MetierProche] = {}
    for x in _table(fichier, "referentiel_appellation"):
        note = max(
            1.0 if normaliser(f) == voulu else min(ressemblance(intitule, f), 0.99)
            for f in _formes(x["libelle_appellation_court"])
        )
        code = x["code_rome"]
        if note >= SEUIL and (code not in meilleurs or note > meilleurs[code].proximite):
            meilleurs[code] = MetierProche(
                code=code,
                metier=noms.get(code, ""),
                appellation=x["libelle_appellation_court"],
                proximite=round(note, 2),
            )
    return sorted(meilleurs.values(), key=lambda m: (-m.proximite, m.code))[:nombre]
