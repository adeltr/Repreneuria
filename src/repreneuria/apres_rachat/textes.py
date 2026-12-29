"""Comparaison de libellés français, sans modèle : même entrée, même résultat."""

import re
import unicodedata

_MOT = re.compile(r"[a-z0-9]+")
_VIDES = frozenset(
    [
        "a",
        "au",
        "aux",
        "avec",
        "ce",
        "ces",
        "chez",
        "d",
        "dans",
        "de",
        "des",
        "du",
        "elle",
        "en",
        "est",
        "et",
        "il",
        "ils",
        "j",
        "je",
        "l",
        "la",
        "le",
        "les",
        "leur",
        "leurs",
        "lui",
        "m",
        "ma",
        "me",
        "mes",
        "mon",
        "n",
        "ne",
        "nos",
        "notre",
        "nous",
        "on",
        "ou",
        "par",
        "pas",
        "pour",
        "qu",
        "que",
        "qui",
        "s",
        "sa",
        "se",
        "ses",
        "si",
        "son",
        "sur",
        "t",
        "un",
        "une",
        "vos",
        "votre",
        "vous",
        "y",
        "dois",
        "faire",
        "fais",
    ]
)
LONGUEUR_RADICAL = 6


def normaliser(texte: str) -> str:
    """Minuscules, sans accent, espaces simples."""
    decompose = unicodedata.normalize("NFKD", texte.replace("œ", "oe").replace("’", "'"))
    sans_accent = "".join(c for c in decompose if not unicodedata.combining(c))
    return " ".join(sans_accent.casefold().split())


def radicaux(texte: str) -> frozenset[str]:
    """Débuts des mots porteurs de sens : « commandes » et « commande » se confondent."""
    mots = (m for m in _MOT.findall(normaliser(texte)) if m not in _VIDES)
    return frozenset(m.rstrip("s")[:LONGUEUR_RADICAL] or m for m in mots)


def ressemblance(a: str, b: str) -> float:
    """Part de radicaux communs, de 0 à 1 (indice de Dice)."""
    if normaliser(a) == normaliser(b):
        return 1.0
    x, y = radicaux(a), radicaux(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def plus_proche(texte: str, candidats: list[str], seuil: float) -> str | None:
    """Le candidat le plus ressemblant ; aucun si deux sont à égalité sans être identiques."""
    notes = sorted(((ressemblance(texte, c), c) for c in candidats), reverse=True)
    if not notes or notes[0][0] < seuil:
        return None
    if len(notes) > 1 and notes[0][0] == notes[1][0]:
        return None
    return notes[0][1]


def part_presente(libelle: str, texte: str) -> float:
    """Part des radicaux de `libelle` que `texte` contient."""
    attendus = radicaux(libelle)
    return len(attendus & radicaux(texte)) / len(attendus) if attendus else 0.0


def cite(extrait: str, texte: str) -> bool:
    """L'extrait figure mot pour mot dans le texte, à la casse et aux accents près."""
    brut = normaliser(extrait).strip(" .…\"'«»")
    return bool(brut) and brut in normaliser(texte)
