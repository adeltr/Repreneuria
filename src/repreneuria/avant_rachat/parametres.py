"""Paramètres du screening, lus dans `parametres.yaml`."""

from functools import cache
from importlib.resources import files
from typing import Self

import yaml
from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur.parametres import CoutScenarios, Part, PartScenarios


class PoidsDependance(Modele):
    concentration: float
    relation: float
    recurrence: float
    savoir: float
    unique: float
    equipe: float

    @model_validator(mode="after")
    def _total(self) -> Self:
        if abs(sum(self.model_dump().values()) - 100) > 1e-9:
            raise ValueError("Les poids de la dépendance ne font pas 100")
        return self


class ParametresScreening(Modele):
    taux_capture_prudent: PartScenarios
    part_cout_fonctionnement: CoutScenarios
    poids_dependance: PoidsDependance
    degre_par_defaut: Part
    concentration_maximale: float = Field(gt=0, le=1)
    taux_de_perte: Part
    part_exposee: CoutScenarios
    perte_maximale_sur_ebitda: Part
    multiple: float = Field(gt=0)
    marge_minimale: Part
    dette_sur_ebitda: float = Field(ge=0)
    duree: int = Field(ge=1)
    taux_interet: Part
    taux_impot: Part
    croissance_bornes: tuple[float, float]
    croissance_ecart_scenarios: Part
    moic_vise: float
    pairs_minimum: int
    anciennete_maximale_mois: int


@cache
def parametres_screening() -> ParametresScreening:
    contenu = files("repreneuria.avant_rachat").joinpath("parametres.yaml").read_text("utf-8")
    return ParametresScreening.model_validate(yaml.safe_load(contenu))
