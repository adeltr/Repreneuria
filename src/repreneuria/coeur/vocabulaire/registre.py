"""Vocabulaire actif d'une analyse : socle ∪ extension du secteur."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

from repreneuria.coeur.domaine.modeles import CauseProposee, LevierPropose
from repreneuria.coeur.vocabulaire import socle
from repreneuria.coeur.vocabulaire.contrat import ExtensionSecteur, MetaMetrique
from repreneuria.coeur.vocabulaire.secteurs import aero, distribution, saas

VIDE = ExtensionSecteur(metriques={}, categories_leviers=())

EXTENSIONS: Mapping[str, ExtensionSecteur] = {
    "generic": VIDE,
    "saas": saas.EXTENSION,
    "aero": aero.EXTENSION,
    "distribution": distribution.EXTENSION,
}


class HorsVocabulaire(ValueError):
    """Terme absent du vocabulaire actif."""


@dataclass(frozen=True)
class VocabulaireActif:
    secteur: str
    metriques: Mapping[str, MetaMetrique]
    categories_leviers: tuple[str, ...]
    categories_causes: tuple[str, ...]
    types_noeuds: tuple[str, ...]
    extension: ExtensionSecteur

    def est_metrique(self, valeur: object) -> bool:
        return isinstance(valeur, str) and valeur in self.metriques

    def est_categorie_levier(self, valeur: object) -> bool:
        return valeur in self.categories_leviers

    def est_categorie_cause(self, valeur: object) -> bool:
        return valeur in self.categories_causes

    def controler_levier(self, levier: LevierPropose) -> None:
        self._exiger(self.est_categorie_levier, levier.categorie, "catégorie de levier")
        self._exiger(self.est_metrique, levier.code_metrique, "code de métrique")
        if levier.code_metrique in socle.HYPOTHESES_ANALYSTE:
            raise HorsVocabulaire(
                f"{levier.code_metrique} est une hypothèse de l'analyste, pas un levier"
            )

    def controler_cause(self, cause: CauseProposee) -> None:
        self._exiger(self.est_categorie_cause, cause.categorie, "catégorie de cause")

    def _exiger(self, controle: Callable[[object], bool], valeur: str, quoi: str) -> None:
        if not controle(valeur):
            raise HorsVocabulaire(f"{quoi} hors du vocabulaire actif ({self.secteur}) : {valeur}")


def vocabulaire_actif(secteur: str) -> VocabulaireActif:
    try:
        extension = EXTENSIONS[secteur]
    except KeyError:
        connus = ", ".join(EXTENSIONS)
        raise HorsVocabulaire(f"Secteur sans extension : {secteur} (connus : {connus})") from None
    return VocabulaireActif(
        secteur=secteur,
        metriques={**socle.METRIQUES, **extension.metriques},
        categories_leviers=socle.CATEGORIES_LEVIERS + extension.categories_leviers,
        categories_causes=socle.CATEGORIES_CAUSES + extension.categories_causes,
        types_noeuds=socle.TYPES_NOEUDS,
        extension=extension,
    )


def contexte_jsonld() -> dict[str, Any]:
    contenu = files("repreneuria.coeur.vocabulaire").joinpath("contexte.jsonld").read_text("utf-8")
    contexte: dict[str, Any] = json.loads(contenu)["@context"]
    return contexte
