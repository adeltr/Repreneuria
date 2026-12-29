"""Évaluateur de formules : nombres, codes de métriques, + - * / ^ et parenthèses. Rien d'autre."""

import ast
import math
import operator
import re
from collections.abc import Callable, Mapping

from repreneuria.coeur.moteur.erreurs import ErreurFormule

LONGUEUR_MAX = 1000
_CARACTERES = re.compile(r"[A-Za-z0-9_.+\-*/^() ]+")

_BINAIRES: Mapping[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: math.pow,
}
_UNAIRES: Mapping[type[ast.unaryop], Callable[[float], float]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _analyser(formule: str) -> ast.expr:
    if len(formule) > LONGUEUR_MAX or not _CARACTERES.fullmatch(formule) or "**" in formule:
        raise ErreurFormule(f"Formule refusée : {formule[:80]!r}")
    try:
        arbre = ast.parse(formule.strip().replace("^", "**"), mode="eval").body
    except (SyntaxError, RecursionError, MemoryError) as erreur:
        raise ErreurFormule(f"Formule illisible : {formule!r}") from erreur
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.expr_context | ast.Name):
            continue
        if isinstance(noeud, ast.Constant) and type(noeud.value) in (int, float):
            continue
        if isinstance(noeud, ast.BinOp) and type(noeud.op) in _BINAIRES:
            continue
        if isinstance(noeud, ast.UnaryOp) and type(noeud.op) in _UNAIRES:
            continue
        if type(noeud) in _BINAIRES or type(noeud) in _UNAIRES:
            continue
        raise ErreurFormule(
            f"Élément interdit dans la formule {formule!r} : {type(noeud).__name__}"
        )
    return arbre


def _calculer(noeud: ast.expr, valeurs: Mapping[str, float]) -> float:
    match noeud:
        case ast.Constant(value=int() | float() as nombre):
            return float(nombre)
        case ast.Name(id=nom):
            if nom not in valeurs:
                raise ErreurFormule(f"Nom inconnu dans la formule : {nom}")
            return float(valeurs[nom])
        case ast.BinOp(left=gauche, op=op, right=droite):
            return _BINAIRES[type(op)](_calculer(gauche, valeurs), _calculer(droite, valeurs))
        case ast.UnaryOp(op=op_unaire, operand=operande):
            return _UNAIRES[type(op_unaire)](_calculer(operande, valeurs))
    raise ErreurFormule(f"Élément interdit : {type(noeud).__name__}")


def evaluer(formule: str, valeurs: Mapping[str, float]) -> float:
    try:
        resultat = _calculer(_analyser(formule), valeurs)
    except (ArithmeticError, RecursionError) as erreur:
        raise ErreurFormule(f"Résultat non fini : {formule}") from erreur
    except ErreurFormule:
        raise
    except ValueError as erreur:  # math.pow hors domaine
        raise ErreurFormule(f"Résultat non fini : {formule}") from erreur
    if not math.isfinite(resultat):
        raise ErreurFormule(f"Résultat non fini : {formule}")
    return resultat


def dependances(formule: str) -> tuple[str, ...]:
    """Codes référencés, sans doublon, triés."""
    return tuple(sorted({n.id for n in ast.walk(_analyser(formule)) if isinstance(n, ast.Name)}))
