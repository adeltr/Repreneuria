"""Ce que fournit une extension de secteur."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from repreneuria.coeur.domaine.types import Unite


@dataclass(frozen=True)
class MetaMetrique:
    unite: Unite
    ref_fibo: str | None = None


@dataclass(frozen=True)
class ProcessusType:
    code_apqc: str
    nom: str


@dataclass(frozen=True)
class CapaciteType:
    """`moats` : les MOATs qui, bien notés, en font une capacité différenciante."""

    nom: str
    domaine: str
    moats: tuple[str, ...] = ()


@dataclass(frozen=True)
class RoleType:
    intitule: str
    code_rome: str
    code_onet: str


@dataclass(frozen=True)
class ExtensionSecteur:
    metriques: Mapping[str, MetaMetrique]
    categories_leviers: tuple[str, ...]
    categories_causes: tuple[str, ...] = ()
    processus: tuple[ProcessusType, ...] = ()
    capacites: tuple[CapaciteType, ...] = ()
    roles: tuple[RoleType, ...] = ()
    outils: tuple[str, ...] = ()
    sources_externes: tuple[str, ...] = ()
    reste_qualitatif: tuple[str, ...] = field(default=())
