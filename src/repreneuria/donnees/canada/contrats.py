"""Contrats fédéraux de plus de 10 000 $ (publication proactive), par nom de fournisseur."""

import json
from collections import Counter
from datetime import date

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne

SOURCE = "contrats-canada"
URL = "https://open.canada.ca/data/api/3/action/datastore_search"
RESSOURCE = "fac950c0-00d5-4ec1-a4d3-9cbebf98a305"
PAR_PAGE, LUS_MAXIMUM = 100, 1000


class ContratsFederaux(Modele):
    """Cherchés par nom : un homonyme peut s'y glisser, une autre graphie y échapper."""

    depuis: date
    nombre: int
    complet: bool
    total: float  # dollars canadiens, modifications comprises
    ministeres: int
    noms_trouves: tuple[str, ...]


def lire_contrats(client: ClientExterne, nom: str, depuis: date) -> ContratsFederaux:
    if len(normaliser(nom)) < 4:
        raise ValueError("Nom trop court pour une recherche fiable")
    lus: dict[tuple[str, str], tuple[str, float]] = {}
    recus, total = 0, 1
    while recus < min(total, LUS_MAXIMUM):
        reponse = client.lire_json(
            SOURCE,
            URL,
            {
                "resource_id": RESSOURCE,
                "q": json.dumps({"vendor_name": nom}, ensure_ascii=False),
                "sort": "contract_date desc, _id",
                "limit": PAR_PAGE,
                "offset": recus,
            },
            objet=f"contrats fédéraux de {nom}",
            age_max_jours=30,
        )["result"]
        total, lignes = reponse["total"], reponse["records"]
        if not lignes:
            break
        recus += len(lignes)
        for x in lignes:
            # La recherche accepte les mots dans le désordre : le nom entier doit y être.
            if normaliser(nom) not in normaliser(x["vendor_name"] or ""):
                continue
            if not x["contract_date"] or date.fromisoformat(x["contract_date"][:10]) < depuis:
                continue
            # Une modification reprend le numéro et la valeur totale : garder la plus haute.
            cle = (x["owner_org"], x["procurement_id"] or x["reference_number"])
            valeur = float(x["contract_value"] or 0)
            if cle not in lus or valeur > lus[cle][1]:
                lus[cle] = (x["vendor_name"], valeur)
    graphies = Counter(n for n, _ in lus.values())
    return ContratsFederaux(
        depuis=depuis,
        nombre=len(lus),
        complet=recus >= total,
        total=round(sum(v for _, v in lus.values()), 2),
        ministeres=len({ministere for ministere, _ in lus}),
        noms_trouves=tuple(n for n, _ in graphies.most_common(5)),
    )
