"""Annonces légales d'une entreprise (BODACC)."""

from collections.abc import Collection
from datetime import date
from typing import Any, Literal, get_args

from pydantic import ValidationError

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.reel.entreprises import controler_siren

SOURCE = "bodacc"
URL = (
    "https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "annonces-commerciales/records"
)
PAR_PAGE = 100
Famille = Literal[
    "collective", "conciliation", "vente", "modification", "radiation", "creation", "dpc"
]


class Annonce(Modele):
    """Le détail nominatif de l'annonce n'est pas repris : l'adresse y renvoie."""

    id: str
    parue_le: date
    famille: str
    libelle: str
    tribunal: str | None
    adresse: str | None


def _annonce(brut: dict[str, Any]) -> Annonce:
    try:
        return Annonce(
            id=brut["id"],
            parue_le=brut["dateparution"],
            famille=brut["familleavis"],
            libelle=brut["familleavis_lib"],
            tribunal=brut.get("tribunal"),
            adresse=brut.get("url_complete"),
        )
    except (KeyError, ValidationError) as erreur:
        raise ErreurSource(f"{SOURCE} : format inattendu") from erreur


def lister_annonces(
    client: ClientExterne, siren: str, familles: Collection[Famille] = ()
) -> list[Annonce]:
    """De la plus récente à la plus ancienne."""
    siren = controler_siren(siren)
    if inconnues := set(familles) - set(get_args(Famille)):
        raise ValueError(f"Familles d'annonces inconnues : {sorted(inconnues)}")
    filtre = f'registre like "{siren}"'
    if familles:
        filtre += " and familleavis in (" + ", ".join(f'"{f}"' for f in sorted(familles)) + ")"
    annonces: list[Annonce] = []
    while True:
        reponse = client.lire_json(
            SOURCE,
            URL,
            {
                "where": filtre,
                "order_by": "dateparution desc, id",
                "limit": PAR_PAGE,
                "offset": len(annonces),
            },
            objet=f"annonces {siren}",
        )
        lot = [_annonce(b) for b in reponse["results"]]
        annonces += lot
        if not lot or len(annonces) >= reponse["total_count"]:
            return annonces
