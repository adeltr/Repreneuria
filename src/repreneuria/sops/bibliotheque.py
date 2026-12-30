"""Paramètres et règles des fiches, lus dans les fichiers YAML du module."""

from functools import cache
from importlib.resources import files
from typing import Any

import yaml

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.sops.schema import AUTONOMIE_MAXIMALE, FicheAgent, TypeAgent

FICHE_MAISON = "aucune"
DEPOT_SOURCE = "agency-agents/"


class ParametresSop(Modele):
    part_exception: float
    part_autre_rythme: float
    minutes_par_validation: float
    echantillon_niveau_2: float
    delai_validation: str
    multiple_montant_eleve: float
    taux_acceptation_cible: float
    priorites: int


class ReglesType(Modele):
    mission: str
    consigne: str
    peut: tuple[str, ...]
    ne_peut_pas: tuple[str, ...]
    escalade: tuple[str, ...]
    ton: str | None = None


class ReglesService(Modele):
    source: str
    ne_peut_pas: tuple[str, ...]
    escalade: tuple[str, ...]


class Bibliotheque(Modele):
    types: dict[TypeAgent, ReglesType]
    services: dict[str, ReglesService]
    interdites: tuple[str, ...]


def _lire(nom: str) -> Any:
    return yaml.safe_load(files("repreneuria.sops").joinpath(nom).read_text("utf-8"))


@cache
def parametres_sop() -> ParametresSop:
    return ParametresSop.model_validate(_lire("parametres.yaml"))


@cache
def bibliotheque() -> Bibliotheque:
    return Bibliotheque.model_validate(_lire("bibliotheque.yaml"))


def fiche(type_agent: TypeAgent, service: str, verificateur: str = "aucun") -> FicheAgent:
    """Règles du type, puis celles du service. La mission reste celle du type."""
    b = bibliotheque()
    regles, propres = b.types[type_agent], b.services.get(service)
    return FicheAgent(
        agent=f"{type_agent}-{service}",
        type=type_agent,
        service=service,
        mission=regles.mission,
        fiche_source=DEPOT_SOURCE + propres.source if propres else FICHE_MAISON,
        peut=regles.peut,
        ne_peut_pas=(*regles.ne_peut_pas, *(propres.ne_peut_pas if propres else ())),
        ton=regles.ton,
        escalade=(*regles.escalade, *(propres.escalade if propres else ())),
        autonomie_max=AUTONOMIE_MAXIMALE[type_agent],
        verificateur=verificateur,
    )
