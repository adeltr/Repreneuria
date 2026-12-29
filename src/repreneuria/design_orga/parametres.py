"""Paramètres du design organisationnel, lus dans `parametres.yaml`."""

from functools import cache
from importlib.resources import files

import yaml

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.valeurs import ClasseCapacite, NoteMaturite, ToleranceErreur
from repreneuria.coeur.valeur.parametres import Part, Positif


class Bornes(Modele):
    minimum: int
    maximum: int


class ParametresDesign(Modele):
    etendue_maximale: int
    niveaux_maximum: int
    formalisation_minimale: Part
    part_personne_unique_maximale: Part
    retard_reglement_maximal_jours: Positif
    concentration_maximale: Part
    constats_maximum: int
    moat_minimum: int
    differenciantes: Bornes
    maturite_cible: dict[ClasseCapacite, NoteMaturite]
    part_supervision: Part
    baisse_de_charge_signalee: Part
    validations_par_personne: int
    decisions_maximum: int
    frequence_a_deleguer_an: Positif
    risque: dict[ToleranceErreur, Part]
    effort_jours: dict[str, Positif]
    part_du_retard_reprise: Part


@cache
def parametres_design() -> ParametresDesign:
    contenu = files("repreneuria.design_orga").joinpath("parametres.yaml").read_text("utf-8")
    return ParametresDesign.model_validate(yaml.safe_load(contenu))
