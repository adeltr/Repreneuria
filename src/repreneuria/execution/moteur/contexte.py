"""Ce qu'une exécution transporte avec elle, sans jamais entrer dans l'état sauvegardé."""

import threading
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.execution.moteur.connecteurs import Connecteur


@dataclass
class Plafonds:
    """Au-delà, l'exécution s'arrête et un humain est prévenu."""

    cout_eur: float = 0.50
    duree_s: float = 900


@dataclass
class Contexte:
    session: Session
    entreprise_id: UUID
    execution_id: UUID
    client: ClientModele | None
    connecteurs: dict[str, Connecteur]
    niveaux: dict[str, int]  # étape : niveau en vigueur
    maintenant: Callable[[], datetime]
    plafonds: Plafonds = field(default_factory=Plafonds)
    cout_eur: float = 0.0
    duree_s: float = 0.0
    jetons: int = 0
    point: dict[str, Any] | None = None  # point de reprise, voir `reprise.py`
    ecritures: dict[str, list[list[Any]]] = field(default_factory=dict)
    verrou: threading.RLock = field(default_factory=threading.RLock)
    echantillons: list[dict[str, Any]] = field(default_factory=list)


COURANT: ContextVar[Contexte] = ContextVar("contexte_execution")
