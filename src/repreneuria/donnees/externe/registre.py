"""Registre des sources externes : une source absente ou non `admise` ne s'appelle pas."""

from collections.abc import Mapping
from datetime import date
from importlib.resources import files
from typing import Literal, Self

import yaml
from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide

A_VERIFIER = "a_verifier"


class SourceRefusee(PermissionError):
    """La source n'est pas utilisable dans ce contexte."""


class Conditions(Modele):
    usage_commercial: Literal["oui", "non", "a_verifier"]
    licence: TexteNonVide
    appels_par_seconde: float | None = Field(default=None, gt=0)


class Source(Modele):
    id: TexteNonVide
    nom: TexteNonVide
    editeur: TexteNonVide
    officielle: bool
    hotes: tuple[TexteNonVide, ...] = Field(min_length=1)
    url_documentation: str
    usage: tuple[str, ...] = Field(min_length=1)
    authentification: Literal["aucune", "cle", "compte"]
    conditions: Conditions
    donnees_envoyees: TexteNonVide
    donnees_personnelles: bool
    essai_reussi: bool
    verifiee_le: date | None
    # `academique` : admise, mais sa licence interdit un usage commercial
    statut: Literal["candidate", "admise", "academique", "refusee"]
    motif: str | None = None
    repli: TexteNonVide

    @model_validator(mode="after")
    def _admission(self) -> Self:
        if self.statut == "refusee" and not self.motif:
            raise ValueError(f"{self.id} : un refus se motive")
        manques = self.points_manquants()
        if self.statut == "academique":
            if self.conditions.usage_commercial != "non":
                raise ValueError(f"{self.id} : « academique » sans usage commercial interdit")
            manques.remove("usage commercial")
        if self.statut in ("admise", "academique") and manques:
            raise ValueError(f"{self.id} ne peut pas être admise : {', '.join(manques)}")
        return self

    def points_manquants(self) -> list[str]:
        """Les points du contrôle d'admission encore ouverts."""
        points = {
            "usage commercial": self.conditions.usage_commercial == "oui",
            "licence des données": self.conditions.licence != A_VERIFIER,
            "limite de débit": self.conditions.appels_par_seconde is not None,
            "éditeur officiel ou repli": self.officielle or self.repli != "aucun",
            "aucune donnée personnelle envoyée": not self.donnees_personnelles,
            "essai réel": self.essai_reussi,
            "date de vérification": self.verifiee_le is not None,
        }
        return [nom for nom, acquis in points.items() if not acquis]


Registre = Mapping[str, Source]


def lire_registre(contenu: str | None = None) -> dict[str, Source]:
    if contenu is None:
        dossier = files("repreneuria.donnees.externe")
        contenu = dossier.joinpath("registre.yaml").read_text("utf-8")
    sources = [Source.model_validate(s) for s in yaml.safe_load(contenu)]
    registre = {s.id: s for s in sources}
    if len(registre) != len(sources):
        raise ValueError("Une source est inscrite deux fois au registre")
    return registre
