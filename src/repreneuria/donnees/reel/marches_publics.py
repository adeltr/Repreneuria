"""Marchés publics gagnés par une entreprise (données essentielles de la commande publique)."""

from collections import Counter
from datetime import date
from typing import Any

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.reel.entreprises import controler_siren

SOURCE = "marches-publics"
URL = (
    "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
    "decp-2022-marches-valides/records"
)
PAR_PAGE, LUS_MAXIMUM = 100, 1000
CHAMPS = "id,acheteur_id,montant,datenotification,dureemois,techniques"


class Marches(Modele):
    """`montant` est souvent un plafond d'accord-cadre, pas un chiffre d'affaires."""

    depuis: date
    nombre: int
    complet: bool  # faux au-delà du nombre lu
    montant_median: float | None
    acheteurs: int
    part_premier_acheteur: float | None  # en nombre de marchés
    dernier: date | None


def lire_marches(client: ClientExterne, siren: str, depuis: date) -> Marches:
    siren = controler_siren(siren)
    titulaire = " or ".join(f'startswith(titulaire_id_{i},"{siren}")' for i in (1, 2, 3))
    filtre = f"({titulaire}) and datenotification>=date'{depuis.isoformat()}'"
    lus: dict[tuple[str, str], dict[str, Any]] = {}
    recus, total = 0, 1
    while recus < min(total, LUS_MAXIMUM):
        reponse = client.lire_json(
            SOURCE,
            URL,
            {
                "select": CHAMPS,
                "where": filtre,
                "order_by": "datenotification desc, id",
                "limit": PAR_PAGE,
                "offset": recus,
            },
            objet=f"marchés {siren}",
            age_max_jours=30,
        )
        total = reponse["total_count"]
        if not reponse["results"]:
            break
        recus += len(reponse["results"])
        # Un même marché est publié par plusieurs plateformes, et à chaque modification.
        for x in reponse["results"]:
            lus.setdefault((str(x["acheteur_id"]), str(x["id"])), x)
    montants = sorted(float(x["montant"]) for x in lus.values() if (x.get("montant") or 0) > 0)
    par_acheteur = Counter(a for a, _ in lus)
    dates = [date.fromisoformat(x["datenotification"]) for x in lus.values()]
    return Marches(
        depuis=depuis,
        nombre=len(lus),
        complet=recus >= total,
        montant_median=montants[len(montants) // 2] if montants else None,
        acheteurs=len(par_acheteur),
        part_premier_acheteur=par_acheteur.most_common(1)[0][1] / len(lus) if lus else None,
        dernier=max(dates, default=None),
    )
