"""Lecture des durées et des fréquences dites à l'oral ou écrites.

Le modèle recopie les mots ; seul ce code en fait un nombre. Une formule inconnue rend None.
"""

import re
from typing import Literal

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele

JOURS_OUVRES = 225
SEMAINES = 45
HEURES_PAR_JOUR = 7.0
_CHIFFRES = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
    "huit": 8, "neuf": 9, "dix": 10, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30,
    "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100,
    "dizaine": 10, "douzaine": 12, "quinzaine": 15, "vingtaine": 20, "trentaine": 30,
    "quarantaine": 40, "cinquantaine": 50, "soixantaine": 60, "centaine": 100,
}  # fmt: skip
_N = r"(\d+(?:[.,]\d+)?|" + "|".join(sorted(_CHIFFRES, key=len, reverse=True)) + r")"
_PERIODES: tuple[tuple[str, float], ...] = (
    (r"(?:par|/|chaque|tous les|du) ?jours?|quotidien", JOURS_OUVRES),
    (r"(?:par|/|la|chaque|toutes les) ?semaines?|hebdomadaire", SEMAINES),
    (r"(?:par|/|du|chaque|tous les) ?mois|mensuel", 12),
    (r"(?:par|/|chaque) ?trimestres?|trimestriel", 4),
    (r"(?:par|/|l'|chaque|tous les) ?(?:ans?|annees?)|annuel", 1),
)
_PARTS: tuple[tuple[str, float], ...] = (
    (r"tout mon temps|quasiment tout|presque tout", 0.90),
    (r"trois quarts", 0.75),
    (r"deux tiers", 0.67),
    (r"plus grande partie|majeure partie|l'essentiel|plus gros", 0.60),
    (r"moitie|mi-temps", 0.50),
    (r"\btiers\b", 0.35),
    (r"\bquart\b", 0.25),
    (r"un (?:tout )?petit peu|pas grand-chose|pas beaucoup|tres peu", 0.07),
)
Portee = Literal["personne", "equipe"]


class Frequence(Modele):
    par_an: float
    portee: Portee


def _nombre(texte: str) -> float:
    return float(_CHIFFRES[texte]) if texte in _CHIFFRES else float(texte.replace(",", "."))


def part_du_temps(dit: str) -> float | None:
    """« un bon tiers de la semaine » → 0,35 ; « deux jours par semaine » → 0,40."""
    texte = normaliser(dit)
    if trouve := re.search(r"(\d+(?:[.,]\d+)?) ?(?:%|pour ?cent)", texte):
        part = _nombre(trouve[1]) / 100
        return part if 0 < part <= 1 else None
    if re.search(r"demi-?(?:journee|jour)s? (?:par|/) ?jour", texte):
        return 0.5
    if re.search(r"demi-?journee.*semaine", texte):
        return 0.15 if "un peu plus" in texte else 0.10
    for motif, base in (
        (rf"{_N} ?(?:h|heures?) (?:par|/) ?jour", HEURES_PAR_JOUR),
        (rf"{_N} ?(?:h|heures?) (?:par|/) ?semaine", HEURES_PAR_JOUR * 5),
        (rf"{_N} (?:jours?|journees?) (?:par|/) ?semaine", 5.0),
        (rf"{_N} (?:jours?|journees?) (?:par|/) ?mois", 21.0),
    ):
        if trouve := re.search(motif, texte):
            part = _nombre(trouve[1]) / base
            return part if 0 < part <= 1 else None
    return next((part for motif, part in _PARTS if re.search(motif, texte)), None)


def frequence_annuelle(dit: str) -> Frequence | None:
    """« 9 fois par jour » → 2 025 par an et par personne ; « à nous tous » → toute l'équipe."""
    texte = normaliser(dit)
    collectif = re.search(r"a nous (?:tous|toutes|\w+)|a l'equipe|en tout|tous ensemble", texte)
    portee: Portee = "equipe" if collectif else "personne"
    for motif, par_an in _PERIODES:
        trouve = re.search(motif, texte)
        if not trouve:
            continue
        avant = re.findall(rf"\b{_N}\b", texte[: trouve.start()])
        return Frequence(par_an=(_nombre(avant[-1]) if avant else 1) * par_an, portee=portee)
    if re.search(r"(?:quelques|plusieurs) fois dans l'annee", texte):
        return Frequence(par_an=4, portee=portee)
    return None


def minutes(dit: str) -> float | None:
    """« 8 minutes par commande » → 8 ; « 1 h 30 » → 90."""
    texte = normaliser(dit)
    if trouve := re.search(r"(\d+) ?h(?:eures?)? ?(\d{1,2})?\b", texte):
        return int(trouve[1]) * 60 + int(trouve[2] or 0)
    if "demi-heure" in texte:
        return 30
    if trouve := re.search(rf"\b{_N} ?(?:min\b|mn\b|minutes?)", texte):
        return _nombre(trouve[1])
    if trouve := re.search(rf"\b{_N} ?heures?", texte):
        return _nombre(trouve[1]) * 60
    return None
