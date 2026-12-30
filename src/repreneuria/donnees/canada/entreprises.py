"""Sociétés de régime fédéral (Corporations Canada). Une société provinciale n'y figure pas."""

from typing import Any

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource

SOURCE = "corporations-canada"
URL = "https://ised-isde.canada.ca/cc/lgcy/api/corporations/{numero}.json"


class SocieteFederale(Modele):
    """Les administrateurs et l'adresse complète ne sont pas repris."""

    numero: str
    nom: str
    statut: str
    loi: str
    province: str | None
    ville: str | None
    dernier_rapport_annuel: int | None


def _courant(liste: list[dict[str, Any]], cle: str) -> dict[str, Any]:
    fiches = [x[cle] for x in liste if cle in x]
    return next((f for f in fiches if f.get("current")), fiches[0] if fiches else {})


def lire_societe(client: ClientExterne, numero: str) -> SocieteFederale:
    """`numero` : numéro de société, ou numéro d'entreprise à neuf chiffres."""
    numero = numero.replace(" ", "")
    if not numero.isdigit() or len(numero) > 9:
        raise ValueError(f"Numéro de société invalide : {numero!r}")
    reponse = client.lire_json(
        SOURCE,
        URL.format(numero=numero),
        {"lang": "fra"},
        objet=f"société {numero}",
        age_max_jours=30,
    )
    # Une paire (anglais, français) ; pour un numéro inconnu, deux phrases.
    brut = next((x for x in reponse if isinstance(x, dict)), None)
    if brut is None:
        raise ErreurSource(f"Aucune société fédérale sous le numéro {numero}")
    adresse = _courant(brut.get("adresses", []), "address")
    rapports = [
        int(r["annualReturn"]["yearOfFiling"])
        for r in brut.get("annualReturns", [])
        if str(r.get("annualReturn", {}).get("yearOfFiling", "")).isdigit()
    ]
    return SocieteFederale(
        numero=str(brut["corporationId"]),
        nom=_courant(brut.get("corporationNames", []), "CorporationName").get("name", ""),
        statut=brut["status"],
        loi=brut["act"],
        province=adresse.get("provinceCode"),
        ville=adresse.get("city"),
        dernier_rapport_annuel=max(rapports, default=None),
    )
