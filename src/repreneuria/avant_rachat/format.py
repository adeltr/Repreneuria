"""Écriture des nombres dans les rapports, et contrôle des nombres d'un texte."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_NOMBRE = re.compile(r"-?\d(?:[\d\u202f]*\d)?(?:,\d+)?(?:\s?(?:k€|k\$ CA|%|x|jours))?")
_monnaie: ContextVar[str] = ContextVar("monnaie", default="€")


@contextmanager
def en_monnaie(symbole: str) -> Iterator[None]:
    """Écrit les montants dans la monnaie des comptes. Rien n'est jamais converti."""
    jeton = _monnaie.set(symbole)
    try:
        yield
    finally:
        _monnaie.reset(jeton)


def k_euros(valeur: float) -> str:
    """Milliers, dans la monnaie du marché en cours : euros par défaut."""
    return f"{valeur / 1000:,.0f}".replace(",", "\u202f").replace("-0", "0") + f" k{_monnaie.get()}"


def taux(valeur: float, decimales: int = 1) -> str:
    return f"{valeur * 100:.{decimales}f}".replace(".", ",") + " %"


def fois(valeur: float) -> str:
    return f"{valeur:.2f}".replace(".", ",") + "x"


def etp(valeur: float) -> str:
    return f"{valeur:.1f}".replace(".", ",").removesuffix(",0")


def _nombres(objet: Any) -> Iterator[float]:
    if isinstance(objet, bool):
        return
    if isinstance(objet, int | float):
        yield float(objet)
    elif isinstance(objet, dict):
        for valeur in objet.values():
            yield from _nombres(valeur)
    elif isinstance(objet, list | tuple):
        for valeur in objet:
            yield from _nombres(valeur)


def nombres_inconnus(texte: str, donnees: Any, permis: tuple[str, ...] = ()) -> list[str]:
    """Nombres du texte qui ne sont l'écriture d'aucun nombre des données."""
    connus = set(permis)
    for n in _nombres(donnees):
        for v in (n, -n):
            simple = {k_euros(v), taux(v), taux(v, 0), fois(v), f"{v:.0f} jours"}
            connus |= simple | {f"{v:.0f}"}
    trouves = (re.sub(r"\s+", " ", m.group()) for m in _NOMBRE.finditer(texte))
    return [t for t in trouves if t not in {re.sub(r"\s+", " ", c) for c in connus}]
