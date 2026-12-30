"""Paramètres du modèle de valeur, lus dans `parametres.yaml`."""

import re
import unicodedata
from functools import cache
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal, Self, get_args

import yaml
from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.organisation.valeurs import VoieCapture

NomScenario = Literal["bas", "central", "haut"]
SCENARIOS: tuple[NomScenario, ...] = get_args(NomScenario)
Marche = Literal["france", "canada"]
Mode = Literal["humain", "augmente", "automatise"]
Part = Annotated[float, Field(ge=0, le=1)]
Positif = Annotated[float, Field(ge=0)]


class PartScenarios(Modele):
    bas: Part
    central: Part
    haut: Part

    @model_validator(mode="after")
    def _ordonnee(self) -> Self:
        if not self.bas <= self.central <= self.haut:
            raise ValueError("bas ≤ central ≤ haut n'est pas respecté")
        return self

    def __getitem__(self, scenario: NomScenario) -> float:
        return float(getattr(self, scenario))


class CoutScenarios(Modele):
    """Le scénario bas est le moins favorable : il porte le coût le plus élevé."""

    bas: Positif
    central: Positif
    haut: Positif

    @model_validator(mode="after")
    def _ordonnee(self) -> Self:
        if not self.bas >= self.central >= self.haut:
            raise ValueError("bas ≥ central ≥ haut n'est pas respecté")
        return self

    def __getitem__(self, scenario: NomScenario) -> float:
        return float(getattr(self, scenario))


class Notes(Modele):
    """Les six critères d'automatisabilité, de 0 à 1 (et leurs poids, de même forme)."""

    structure_entrees: Part
    regles: Part
    donnees_disponibles: Part
    tolerance_erreur: Part
    part_relation: Part
    part_physique: Part


class Evolution(Modele):
    """Ce qui réduit le travail d'une tâche sans agent. Une règle ne fait que baisser un gain."""

    code: TexteNonVide
    libelle: TexteNonVide
    marche: Marche
    motif: TexteNonVide  # sur le libellé normalisé, sans accents ni majuscules
    part_sans_agent: CoutScenarios
    base: TexteNonVide

    @model_validator(mode="after")
    def _parts(self) -> Self:
        if self.part_sans_agent.bas > 1:
            raise ValueError("Une part ne dépasse pas 1")
        re.compile(self.motif)
        return self

    def concerne(self, libelle: str, marche: Marche) -> bool:
        sans_accents = unicodedata.normalize("NFKD", libelle).encode("ascii", "ignore").decode()
        return marche == self.marche and bool(re.search(self.motif, sans_accents.lower()))


class SeuilsEffort(Modele):
    faible: Positif
    moyen: Positif


class Parametres(Modele):
    tolerance_comptes: Part
    tolerance_temps: Part
    comptes_personnel: tuple[str, ...]
    metrique_par_prefixe: dict[str, str]
    poids_automatisabilite: Notes
    plafond_tache_physique: Part
    seuil_augmente: Part
    seuil_automatise: Part
    part_liberee: dict[Mode, PartScenarios]
    taux_capture: dict[VoieCapture, PartScenarios]
    evolutions: tuple[Evolution, ...] = ()
    cout_modele_execution: CoutScenarios
    montee_en_charge: tuple[Part, ...] = Field(min_length=1)
    delai_impact_jours: int
    effort_jours: SeuilsEffort

    @model_validator(mode="after")
    def _coherents(self) -> Self:
        total = sum(self.poids_automatisabilite.model_dump().values())
        if abs(total - 1) > 1e-9:
            raise ValueError(f"Les poids d'automatisabilité font {total}, pas 1")
        if set(self.part_liberee) != set(get_args(Mode)):
            raise ValueError("Un mode n'a pas de part libérée")
        if set(self.taux_capture) != set(get_args(VoieCapture)):
            raise ValueError("Une voie de capture n'a pas de taux")
        return self


def lire(chemin: Path) -> Parametres:
    return Parametres.model_validate(yaml.safe_load(chemin.read_text("utf-8")))


@cache
def parametres_de_depart() -> Parametres:
    contenu = files("repreneuria.coeur.valeur").joinpath("parametres.yaml").read_text("utf-8")
    return Parametres.model_validate(yaml.safe_load(contenu))
