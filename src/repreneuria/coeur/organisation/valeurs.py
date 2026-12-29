"""Valeurs admises par l'ontologie de l'organisation."""

import re
from typing import Annotated, Literal

from pydantic import Field

from repreneuria.coeur.domaine.modeles import Modele

Statut = Literal["propose", "valide", "rejete"]
ClasseCapacite = Literal["differenciante", "necessaire", "support"]
Entrees = Literal["structurees", "semi_structurees", "non_structurees"]
Regles = Literal["explicites", "implicites", "jugement"]
Nature = Literal["information", "relation", "physique"]
ToleranceErreur = Literal["forte", "moyenne", "nulle"]
DonneesDisponibles = Literal["oui", "partiellement", "non"]
VoieCapture = Literal[
    "sous_traitance_evitee",
    "embauche_evitee",
    "depart_non_remplace",
    "reaffectation_vente",
    "confort",
]
LettreRapid = Literal["R", "A", "P", "I", "D"]

MOTIF_SOURCE = (
    "^(saisie|(document|entretien|questionnaire|systeme|referentiel|modele):[^[:space:]]+)$"
)
_SOURCE_PYTHON = re.compile(MOTIF_SOURCE.replace("[^[:space:]]", r"\S"))

NoteMaturite = Annotated[int, Field(ge=1, le=5)]


class Maturite(Modele):
    personnes: NoteMaturite
    processus: NoteMaturite
    technologie: NoteMaturite
    donnees: NoteMaturite
    gouvernance: NoteMaturite


def source_valide(source: str) -> bool:
    return _SOURCE_PYTHON.fullmatch(source) is not None
