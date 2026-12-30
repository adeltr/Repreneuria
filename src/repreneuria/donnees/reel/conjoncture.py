"""Conjoncture du secteur en France (Eurostat) : activité, prix de vente, défaillances.

Eurostat republie les séries de l'INSEE, sans compte ni clé, et en autorise l'usage commercial.
"""

from typing import Any

from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.series import Serie, ordonner

SOURCE = "eurostat"
URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
MOIS = 36
# Divisions NAF, section Eurostat, jeu de données et libellé
_JEUX: tuple[tuple[range, str, str, dict[str, str], str], ...] = (
    (range(5, 36), "B-D", "sts_inpr_m", {}, "Production du secteur"),
    (range(41, 44), "F", "sts_copr_m", {}, "Production du secteur"),
    (range(45, 48), "G", "sts_trtu_m", {"indic_bt": "NETTUR"}, "Chiffre d'affaires du secteur"),
    (range(49, 83), "H-N", "sts_setu_m", {"indic_bt": "NETTUR"}, "Chiffre d'affaires du secteur"),
)
_SECTIONS = (
    (range(5, 10), "B"), (range(10, 34), "C"), (range(35, 36), "D"), (range(41, 44), "F"),
    (range(45, 48), "G"), (range(49, 54), "H"), (range(55, 57), "I"), (range(58, 64), "J"),
    (range(68, 69), "L"), (range(69, 76), "M"), (range(77, 83), "N"),
)  # fmt: skip
_DEFAILLANCES = {"B": "B-E", "C": "B-E", "D": "B-E", "L": "K-N", "M": "K-N", "N": "K-N"}


def _division(code_naf: str) -> int:
    chiffres = code_naf[:2]
    if not chiffres.isdigit():
        raise ValueError(f"Code d'activité invalide : {code_naf!r}")
    return int(chiffres)


def _section(division: int) -> str | None:
    return next((s for divisions, s in _SECTIONS if division in divisions), None)


def _lire(client: ClientExterne, jeu: str, criteres: dict[str, str | int]) -> dict[str, Any] | None:
    parametres = {"geo": "FR", "unit": "I21", **criteres}
    try:
        reponse: dict[str, Any] = client.lire_json(
            SOURCE, URL + jeu, parametres, objet=f"conjoncture {jeu}", age_max_jours=20
        )
    except ErreurSource:
        return None  # activité non publiée à ce niveau de détail
    return reponse if reponse.get("value") else None


def _valeurs(reponse: dict[str, Any]) -> dict[str, float]:
    rangs: dict[str, int] = reponse["dimension"]["time"]["category"]["index"]
    presentes: dict[str, float] = reponse["value"]
    return ordonner({t: float(presentes[str(i)]) for t, i in rangs.items() if str(i) in presentes})


def _niveaux(code_naf: str, division: int) -> list[str]:
    """Du plus précis au plus large : groupe à trois chiffres, division, puis section."""
    section = _section(division) or ""
    chiffres = code_naf.replace(".", "")
    return [f"{section}{chiffres[:3]}", f"{section}{chiffres[:2]}", section]


def activite(client: ClientExterne, code_naf: str) -> Serie | None:
    division = _division(code_naf)
    for divisions, _, jeu, criteres, libelle in _JEUX:
        if division not in divisions:
            continue
        for code in _niveaux(code_naf, division):
            filtre: dict[str, str | int] = {
                **criteres,
                "nace_r2": code,
                "s_adj": "SCA",
                "lastTimePeriod": MOIS,
            }
            if reponse := _lire(client, jeu, filtre):
                return Serie(libelle=libelle, source=SOURCE, code=code, valeurs=_valeurs(reponse))
    return None


def prix(client: ClientExterne, code_naf: str) -> Serie | None:
    """Prix à la production, pour l'industrie seulement."""
    division = _division(code_naf)
    if division not in _JEUX[0][0]:
        return None
    for code in _niveaux(code_naf, division):
        filtre: dict[str, str | int] = {"nace_r2": code, "s_adj": "NSA", "lastTimePeriod": MOIS}
        if reponse := _lire(client, "sts_inpp_m", filtre):
            return Serie(
                libelle="Prix de vente du secteur",
                source=SOURCE,
                code=code,
                valeurs=_valeurs(reponse),
            )
    return None


def defaillances(client: ClientExterne, code_naf: str) -> tuple[str, float] | None:
    """Section couverte, et évolution des défaillances sur quatre trimestres."""
    section = _section(_division(code_naf))
    if section is None:
        return None
    code = _DEFAILLANCES.get(section, section)
    filtre: dict[str, str | int] = {
        "nace_r2": code, "indic_bt": "BKRT", "s_adj": "SCA", "lastTimePeriod": 8,
    }  # fmt: skip
    reponse = _lire(client, "sts_rb_q", filtre)
    valeurs = list(_valeurs(reponse).values()) if reponse else []
    if len(valeurs) < 8 or not sum(valeurs[:4]):
        return None
    return code, sum(valeurs[4:]) / sum(valeurs[:4]) - 1
