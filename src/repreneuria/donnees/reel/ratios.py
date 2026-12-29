"""Ratios publiés par entreprise, et position dans la distribution de ses pairs."""

import statistics
from collections.abc import Iterable, Mapping
from datetime import date
from itertools import batched
from typing import Any

from pydantic import ValidationError

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.reel.entreprises import controler_siren

SOURCE = "ratios-inpi"
URL = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/ratios_inpi_bce/records"
PAR_PAGE = 100
# Au plus 9 exercices par entreprise : un lot tient largement dans la pagination.
PAR_LOT = 20

CHAMPS: Mapping[str, str] = {
    "chiffre_affaires": "chiffre_d_affaires",
    "marge_brute": "marge_brute",
    "ebe": "ebe",
    "resultat_net": "resultat_net",
    "delai_clients_jours": "credit_clients_jours",
    "delai_fournisseurs_jours": "credit_fournisseurs_jours",
    "rotation_stocks_jours": "rotation_des_stocks_jours",
    "autonomie_financiere": "autonomie_financiere",
}


class Ratios(Modele):
    siren: str
    cloture: date
    chiffre_affaires: float | None
    marge_brute: float | None
    ebe: float | None
    resultat_net: float | None
    delai_clients_jours: float | None
    delai_fournisseurs_jours: float | None
    rotation_stocks_jours: float | None
    autonomie_financiere: float | None

    def part_du_ca(self, champ: str) -> float | None:
        valeur, ca = getattr(self, champ), self.chiffre_affaires
        return None if valeur is None or not ca or ca <= 0 else valeur / ca


class Distribution(Modele):
    indicateur: str
    effectif: int
    premier_quartile: float
    mediane: float
    troisieme_quartile: float


def _ratios(brut: dict[str, Any]) -> Ratios:
    try:
        valeurs = {champ: brut[colonne] for champ, colonne in CHAMPS.items()}
        return Ratios(siren=brut["siren"], cloture=brut["date_cloture_exercice"], **valeurs)
    except (KeyError, ValidationError) as erreur:
        raise ErreurSource(f"{SOURCE} : format inattendu") from erreur


def lire_ratios(client: ClientExterne, sirens: Iterable[str]) -> list[Ratios]:
    """Tous les exercices complets et publics de ces entreprises, du plus récent au plus ancien."""
    ratios: list[Ratios] = []
    for lot in batched(sorted({controler_siren(s) for s in sirens}), PAR_LOT):
        liste = ", ".join(f'"{s}"' for s in lot)
        lus = 0
        while True:
            reponse = client.lire_json(
                SOURCE,
                URL,
                {
                    "where": f'siren in ({liste}) and type_bilan="C" and confidentiality="Public"',
                    "order_by": "date_cloture_exercice desc, siren",
                    "limit": PAR_PAGE,
                    "offset": lus,
                },
                objet=f"ratios de {len(lot)} entreprise(s)",
            )
            ratios += [_ratios(b) for b in reponse["results"]]
            lus += len(reponse["results"])
            if not reponse["results"] or lus >= reponse["total_count"]:
                break
    return sorted(ratios, key=lambda r: r.cloture, reverse=True)


def comparer(ratios: Iterable[Ratios], depuis: date) -> list[Distribution]:
    """Médiane et quartiles du dernier exercice de chaque entreprise clos après `depuis`."""
    derniers: dict[str, Ratios] = {}
    for r in sorted(ratios, key=lambda r: r.cloture):
        if r.cloture >= depuis:
            derniers[r.siren] = r
    indicateurs = {
        "Taux de marge brute": [r.part_du_ca("marge_brute") for r in derniers.values()],
        "Taux d'EBE": [r.part_du_ca("ebe") for r in derniers.values()],
        "Délai clients (jours)": [r.delai_clients_jours for r in derniers.values()],
        "Délai fournisseurs (jours)": [r.delai_fournisseurs_jours for r in derniers.values()],
        "Rotation des stocks (jours)": [r.rotation_stocks_jours for r in derniers.values()],
    }
    resultats = []
    for nom, brutes in indicateurs.items():
        valeurs = [v for v in brutes if v is not None]
        if len(valeurs) < 4:
            continue  # pas de quartile qui ait un sens
        q1, mediane, q3 = statistics.quantiles(valeurs, n=4, method="inclusive")
        resultats.append(
            Distribution(
                indicateur=nom,
                effectif=len(valeurs),
                premier_quartile=q1,
                mediane=mediane,
                troisieme_quartile=q3,
            )
        )
    return resultats
