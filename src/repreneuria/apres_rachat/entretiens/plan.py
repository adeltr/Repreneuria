"""Qui interroger : toute la direction, chaque rôle, 20 à 40 entretiens."""

from collections.abc import Sequence
from typing import Literal

from repreneuria.coeur.domaine.modeles import Modele

MINIMUM, MAXIMUM = 20, 40


class RoleAEntendre(Modele):
    intitule: str
    effectif: float
    est_direction: bool = False
    site: str | None = None


class LignePlan(Modele):
    role: str
    entretiens: int
    motif: Literal["direction", "role"]
    site: str | None = None


def _voulu(role: RoleAEntendre) -> int:
    if role.est_direction or role.effectif < 5:
        return 1
    return 2 if role.effectif < 15 else 3


def proposer_plan(roles: Sequence[RoleAEntendre]) -> list[LignePlan]:
    """À valider par le responsable côté entreprise.

    Un rôle présent sur plusieurs sites y figure une fois par site. Au-delà de 40, on retire
    des seconds entretiens, jamais un rôle : le plan peut alors dépasser 40.
    """
    nombres = [_voulu(r) for r in roles]
    # Les rôles les plus nombreux perdent en premier leur troisième, puis leur second entretien.
    while sum(nombres) > MAXIMUM and max(nombres) > 1:
        rang = max(range(len(roles)), key=lambda i: (nombres[i], -roles[i].effectif))
        nombres[rang] -= 1
    while sum(nombres) < MINIMUM:
        possibles = [
            i
            for i, r in enumerate(roles)
            if nombres[i] < min(3, r.effectif) and not r.est_direction
        ]
        if not possibles:
            break
        rang = max(possibles, key=lambda i: roles[i].effectif / nombres[i])
        nombres[rang] += 1
    return [
        LignePlan(
            role=r.intitule,
            entretiens=n,
            motif="direction" if r.est_direction else "role",
            site=r.site,
        )
        for r, n in zip(roles, nombres, strict=True)
    ]
