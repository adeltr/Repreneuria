"""Types partagés par le domaine, le vocabulaire et le moteur (mêmes valeurs que l'origine)."""

from typing import Literal

TypeNoeud = Literal["kpi", "driver", "sub_driver"]
Unite = Literal["currency", "days", "percent", "ratio", "count", "years"]
TypeDelta = Literal["absolute", "percent"]

Origine = Literal["modele", "analyste"]
Severite = Literal["faible", "moyenne", "elevee"]
Effort = Literal["faible", "moyen", "eleve"]
StatutLevier = Literal["hypothese", "valide", "rejete"]
Operateur = Literal["add", "subtract", "multiply", "divide", "reference"]
