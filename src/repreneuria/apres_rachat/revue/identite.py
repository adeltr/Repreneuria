"""Ce que les pages savent de la personne connectée. Posé par `echelle`, jamais lu d'un formulaire.

Absent en usage local (`ontologie revoir`) : tout est alors permis, et le nom se saisit.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

CLE = "repreneuria.identite"


@dataclass(frozen=True)
class IdentitePage:
    nom: str
    droits: frozenset[str]
    role_metier: str | None = None  # ne voir que les demandes adressées à ce rôle
    unite_id: UUID | None = None  # ne trancher que les faits de cette unité


def identite(portee: Mapping[str, Any]) -> IdentitePage | None:
    trouvee = portee.get(CLE)
    return trouvee if isinstance(trouvee, IdentitePage) else None
