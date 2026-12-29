"""Fiches d'entreprises et recherche de pairs (API Recherche d'entreprises)."""

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

from pydantic import ValidationError

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource

SOURCE = "recherche-entreprises"
URL = "https://recherche-entreprises.api.gouv.fr/search"
PAR_PAGE = 25
# Codes INSEE des tranches d'effectif : 100 à 199, puis 200 à 249 salariés.
TRANCHES_CIBLES = ("22", "31")


class SirenInvalide(ValueError):
    """Le numéro n'a pas 9 chiffres."""


def controler_siren(siren: str) -> str:
    compact = re.sub(r"\s", "", siren)
    if not re.fullmatch(r"[0-9]{9}", compact):
        raise SirenInvalide(f"SIREN invalide : {siren!r}")
    return compact


class Dirigeant(Modele):
    """Sans nom : une personne physique n'est décrite que par sa fonction."""

    qualite: str | None
    siren: str | None  # société dirigeante, le cas échéant


class ChiffresPublies(Modele):
    exercice: int
    chiffre_affaires: float | None
    resultat_net: float | None


class Fiche(Modele):
    siren: str
    nom: str
    code_naf: str | None
    categorie: str | None  # INSEE, groupe compris : PME, ETI ou GE
    tranche_effectif: str | None
    cree_le: date | None
    fermee_le: date | None
    est_active: bool
    departement: str | None
    commune: str | None
    latitude: float | None
    longitude: float | None
    etablissements_ouverts: int
    dirigeants: tuple[Dirigeant, ...]
    chiffres: tuple[ChiffresPublies, ...]


def _fiche(brut: dict[str, Any]) -> Fiche:
    # Une donnée que l'entreprise a choisi de masquer vaut « [PROTÉGÉ] ».
    siege = {
        c: None if isinstance(v, str) and v.startswith("[") else v
        for c, v in (brut.get("siege") or {}).items()
    }
    try:
        return Fiche(
            siren=brut["siren"],
            nom=brut.get("nom_raison_sociale") or brut["nom_complet"],
            code_naf=brut.get("activite_principale"),
            categorie=brut.get("categorie_entreprise"),
            tranche_effectif=brut.get("tranche_effectif_salarie"),
            cree_le=brut.get("date_creation"),
            fermee_le=brut.get("date_fermeture"),
            est_active=brut.get("etat_administratif") == "A",
            departement=siege.get("departement"),
            commune=siege.get("libelle_commune"),
            latitude=siege.get("latitude"),
            longitude=siege.get("longitude"),
            etablissements_ouverts=brut.get("nombre_etablissements_ouverts") or 0,
            dirigeants=tuple(
                Dirigeant(qualite=d.get("qualite"), siren=d.get("siren"))
                for d in brut.get("dirigeants") or ()
            ),
            chiffres=tuple(
                ChiffresPublies(
                    exercice=int(annee),
                    chiffre_affaires=valeurs.get("ca"),
                    resultat_net=valeurs.get("resultat_net"),
                )
                for annee, valeurs in sorted((brut.get("finances") or {}).items())
            ),
        )
    except (KeyError, ValidationError) as erreur:
        raise ErreurSource(f"{SOURCE} : format inattendu") from erreur


def lire_fiche(client: ClientExterne, siren: str) -> Fiche:
    siren = controler_siren(siren)
    reponse = client.lire_json(SOURCE, URL, {"q": siren}, objet=f"fiche {siren}")
    for brut in reponse.get("results", []):
        if brut.get("siren") == siren:
            return _fiche(brut)
    raise ErreurSource(f"Aucune entreprise diffusible pour le SIREN {siren}")


def _lister(
    client: ClientExterne, parametres: dict[str, str | int], objet: str, pages_max: int
) -> tuple[int, list[Fiche]]:
    fiches: dict[str, Fiche] = {}
    page, pages, total = 1, 1, 0
    while page <= min(pages, pages_max):
        reponse = client.lire_json(
            SOURCE, URL, {**parametres, "per_page": PAR_PAGE, "page": page}, objet=objet
        )
        pages, total = reponse["total_pages"], reponse["total_results"]
        fiches |= {f.siren: f for f in map(_fiche, reponse["results"])}
        page += 1
    return total, list(fiches.values())


def lister_pairs(
    client: ClientExterne,
    code_naf: str,
    tranches: Iterable[str] = TRANCHES_CIBLES,
    departement: str | None = None,
) -> list[Fiche]:
    """Entreprises actives de même activité et de même taille."""
    parametres: dict[str, str | int] = {
        "activite_principale": code_naf,
        "tranche_effectif_salarie": ",".join(tranches),
        "etat_administratif": "A",
    }
    if departement:
        parametres["departement"] = departement
    return _lister(client, parametres, f"pairs {code_naf}", pages_max=400)[1]


def lister_activite_locale(
    client: ClientExterne, code_naf: str, departement: str, actives: bool, pages_max: int = 20
) -> tuple[int, list[Fiche]]:
    """Nombre d'entreprises de toute taille, et leurs fiches (500 au plus)."""
    parametres: dict[str, str | int] = {
        "activite_principale": code_naf,
        "departement": departement,
        "etat_administratif": "A" if actives else "C",
    }
    return _lister(client, parametres, f"marché {code_naf} {departement}", pages_max)
