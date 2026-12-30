"""Mini-langage des conditions : comparaisons de champs, `et`, `ou`. Rien n'est exécuté.

montant > 5000 et categorie != 'litige'
validation.acceptee
"""

import re
from collections.abc import Callable, Mapping
from typing import Any

from repreneuria.coeur.domaine.modeles import Modele

Litteral = str | float | bool
LONGUEUR_MAXIMALE = 300
_JETON = re.compile(
    r"\s*(?:(?P<nombre>-?\d+(?:\.\d+)?)(?![\w.])|'(?P<texte>[^']*)'"
    r"|(?P<signe>==|!=|>=|<=|>|<)|(?P<nom>[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*))"
)
_OPERATIONS: Mapping[str, Callable[[Any, Any], bool]] = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
}
_BOOLEENS = {"vrai": True, "faux": False}


class ConditionInvalide(ValueError):
    """La condition ne suit pas le mini-langage, ou un champ lui manque."""


class Comparaison(Modele):
    champ: str
    signe: str
    valeur: Litteral


class Condition(Modele):
    """Un `ou` de `et`. Sans parenthèses : `et` passe avant `ou`."""

    alternatives: tuple[tuple[Comparaison, ...], ...]

    @property
    def champs(self) -> frozenset[str]:
        return frozenset(c.champ for groupe in self.alternatives for c in groupe)


def lire(texte: str) -> Condition:
    if len(texte) > LONGUEUR_MAXIMALE:
        raise ConditionInvalide("Condition trop longue")
    jetons: list[tuple[str, str]] = []
    position = 0
    while position < len(texte.rstrip()):
        trouve = _JETON.match(texte, position)
        if trouve is None:
            raise ConditionInvalide(
                f"Signe inattendu dans « {texte} », à partir de la position {position + 1}"
            )
        assert trouve.lastgroup is not None
        jetons.append((trouve.lastgroup, trouve[trouve.lastgroup]))
        position = trouve.end()
    alternatives: list[tuple[Comparaison, ...]] = []
    groupe: list[Comparaison] = []
    i = 0
    while True:
        comparaison, i = _comparaison(texte, jetons, i)
        groupe.append(comparaison)
        if i == len(jetons):
            break
        if jetons[i] not in (("nom", "et"), ("nom", "ou")):
            raise ConditionInvalide(f"« et » ou « ou » attendu dans « {texte} »")
        if jetons[i][1] == "ou":
            alternatives.append(tuple(groupe))
            groupe = []
        i += 1
    alternatives.append(tuple(groupe))
    return Condition(alternatives=tuple(alternatives))


def _comparaison(texte: str, jetons: list[tuple[str, str]], i: int) -> tuple[Comparaison, int]:
    if i >= len(jetons) or jetons[i][0] != "nom" or jetons[i][1] in {"et", "ou", *_BOOLEENS}:
        raise ConditionInvalide(f"Nom de champ attendu dans « {texte} »")
    champ = jetons[i][1]
    if i + 1 >= len(jetons) or jetons[i + 1][0] != "signe":
        return Comparaison(champ=champ, signe="==", valeur=True), i + 1
    if i + 2 >= len(jetons):
        raise ConditionInvalide(f"Valeur attendue à la fin de « {texte} »")
    genre, brut = jetons[i + 2]
    valeur: Litteral
    if genre == "nombre":
        valeur = float(brut)
    elif genre == "texte":
        valeur = brut
    elif genre == "nom" and brut in _BOOLEENS:
        valeur = _BOOLEENS[brut]
    else:
        raise ConditionInvalide(f"Valeur attendue dans « {texte} » : nombre, 'texte', vrai ou faux")
    signe = jetons[i + 1][1]
    if signe not in ("==", "!=") and not (isinstance(valeur, float) or genre == "texte"):
        raise ConditionInvalide(f"« {signe} » ne compare pas vrai ou faux dans « {texte} »")
    return Comparaison(champ=champ, signe=signe, valeur=valeur), i + 3


def _chercher(donnees: Mapping[str, Any], champ: str) -> Any:
    courant: Any = donnees
    for morceau in champ.split("."):
        if not isinstance(courant, Mapping) or morceau not in courant:
            raise ConditionInvalide(f"Champ absent : {champ}")
        courant = courant[morceau]
    return courant


def evaluer(condition: Condition, donnees: Mapping[str, Any]) -> bool:
    """Un champ absent est une erreur, jamais un « faux » silencieux."""

    def vraie(c: Comparaison) -> bool:
        lu = _chercher(donnees, c.champ)
        if isinstance(lu, int) and not isinstance(lu, bool):
            lu = float(lu)
        if type(lu) is not type(c.valeur):
            raise ConditionInvalide(f"« {c.champ} » vaut {lu!r}, comparé à {c.valeur!r}")
        return _OPERATIONS[c.signe](lu, c.valeur)

    return any(all(vraie(c) for c in groupe) for groupe in condition.alternatives)
