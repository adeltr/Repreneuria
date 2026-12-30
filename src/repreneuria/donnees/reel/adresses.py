"""Adresse d'un site d'entreprise, et sa commune. Jamais l'adresse d'une personne."""

from typing import Any

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne

SOURCE = "base-adresse-nationale"
URL = "https://data.geopf.fr/geocodage/search"
SCORE_MINIMUM = 0.5  # en dessous, l'adresse trouvée n'est sans doute pas la bonne


class Adresse(Modele):
    libelle: str
    code_commune: str
    commune: str
    latitude: float
    longitude: float
    score: float


def geocoder(client: ClientExterne, texte: str) -> Adresse | None:
    """La meilleure correspondance, ou None si elle est trop douteuse."""
    reponse = client.lire_json(SOURCE, URL, {"q": texte, "limit": 1}, objet="adresse d'un site")
    trouves: list[dict[str, Any]] = reponse.get("features", [])
    if not trouves or trouves[0]["properties"]["score"] < SCORE_MINIMUM:
        return None
    p, (longitude, latitude) = trouves[0]["properties"], trouves[0]["geometry"]["coordinates"]
    return Adresse(
        libelle=p["label"],
        code_commune=p["citycode"],
        commune=p["city"],
        latitude=latitude,
        longitude=longitude,
        score=p["score"],
    )
