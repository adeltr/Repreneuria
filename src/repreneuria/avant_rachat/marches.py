"""Marché de la cible : monnaie, impôt et multiple de départ, lus dans `marches.yaml`."""

from functools import cache
from importlib.resources import files

import yaml
from pydantic import Field

from repreneuria.avant_rachat.parametres import ParametresScreening, parametres_screening
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.valeur.parametres import Marche, Part


class ReglesMarche(Modele):
    monnaie: TexteNonVide
    taux_impot: Part
    taux_par_province: dict[str, Part] = Field(default_factory=dict)
    multiple: float = Field(gt=0)


@cache
def regles(marche: Marche) -> ReglesMarche:
    contenu = files("repreneuria.avant_rachat").joinpath("marches.yaml").read_text("utf-8")
    return ReglesMarche.model_validate(yaml.safe_load(contenu)[marche])


def parametres_du_marche(
    marche: Marche, province: str | None = None, taux_impot: float | None = None
) -> ParametresScreening:
    r = regles(marche)
    if taux_impot is None:
        if province and province.upper() not in r.taux_par_province:
            connues = ", ".join(r.taux_par_province) or "aucune"
            raise ValueError(
                f"Taux d'impôt inconnu pour {province!r} (connues : {connues}). "
                "Le donner avec --taux-impot"
            )
        taux_impot = r.taux_par_province[province.upper()] if province else r.taux_impot
    return parametres_screening().model_copy(
        update={"taux_impot": taux_impot, "multiple": r.multiple}
    )
