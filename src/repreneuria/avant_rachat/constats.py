"""Tout chiffre du screening porte son état ; tout fait externe porte sa source et sa date."""

from datetime import date
from typing import Literal, Self

from pydantic import model_validator

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide

Etat = Literal["calcule", "estime", "a_confirmer"]
Unite = Literal["euros", "taux", "jours", "ratio", "nombre", "score", "texte"]


class Constat(Modele):
    libelle: TexteNonVide
    valeur: float | str | None
    unite: Unite
    etat: Etat
    source: TexteNonVide
    jour: date | None = None

    @model_validator(mode="after")
    def _valeur_typee(self) -> Self:
        if self.valeur is None and self.etat == "calcule":
            raise ValueError(f"{self.libelle} : un constat calculé a une valeur")
        if self.valeur is not None and (self.unite == "texte") != isinstance(self.valeur, str):
            raise ValueError(f"{self.libelle} : valeur et unité ne vont pas ensemble")
        return self


class Question(Modele):
    """Ce qu'il faut demander au cédant, et pourquoi."""

    sujet: TexteNonVide
    texte: TexteNonVide
