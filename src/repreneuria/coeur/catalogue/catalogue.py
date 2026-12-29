"""Catalogue d'analyses d'un secteur, construit à partir d'un dossier de fiches Markdown.

Une fiche entre au catalogue si son en-tête YAML porte `kind: analysis`. Toute référence
hors du vocabulaire actif fait échouer la construction.
"""

import re
from pathlib import Path
from typing import Any

import yaml

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif

_ENTETE = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.S)
_TITRE = re.compile(r"^#\s+(?:\d+\s*·\s*)?(.+)$", re.M)


class CatalogueInvalide(ValueError):
    def __init__(self, problemes: list[str]) -> None:
        self.problemes = problemes
        super().__init__("Catalogue refusé\n" + "\n".join(f"- {p}" for p in problemes))


class RefAnalyse(Modele):
    id: TexteNonVide
    titre: str
    partie: str
    codes_metriques: tuple[str, ...] = ()
    categories_causes: tuple[str, ...] = ()
    categories_leviers: tuple[str, ...] = ()
    chemin: str  # relatif au dossier source


def _lire_entete(contenu: str) -> dict[str, Any]:
    trouve = _ENTETE.match(contenu)
    entete = yaml.safe_load(trouve[1]) if trouve else None
    return entete if isinstance(entete, dict) else {}


def construire(dossier: Path, secteur: str) -> list[RefAnalyse]:
    if not dossier.is_dir():
        raise CatalogueInvalide([f"Dossier introuvable : {dossier}"])
    vocabulaire = vocabulaire_actif(secteur)
    entrees: list[RefAnalyse] = []
    problemes: list[str] = []
    for fichier in sorted(dossier.glob("*.md")):
        contenu = fichier.read_text("utf-8")
        entete = _lire_entete(contenu)
        if entete.get("kind") != "analysis":
            continue
        titre = _TITRE.search(contenu)
        entree = RefAnalyse(
            id=str(entete.get("id") or fichier.stem),
            titre=titre[1].strip() if titre else "(sans titre)",
            partie=str(entete.get("part") or ""),
            codes_metriques=tuple(entete.get("quant") or ()),
            categories_causes=tuple(entete.get("causes") or ()),
            categories_leviers=tuple(entete.get("levers") or ()),
            chemin=fichier.name,
        )
        if entree.id in {e.id for e in entrees}:
            problemes.append(f"{entree.id} : identifiant en double")
        for valeurs, controle, quoi in (
            (entree.codes_metriques, vocabulaire.est_metrique, "métrique"),
            (entree.categories_causes, vocabulaire.est_categorie_cause, "cause"),
            (entree.categories_leviers, vocabulaire.est_categorie_levier, "levier"),
        ):
            problemes += [
                f"{entree.id} : {quoi} « {x} » hors du vocabulaire {secteur}"
                for x in valeurs
                if not controle(x)
            ]
        entrees.append(entree)
    if problemes:
        raise CatalogueInvalide(problemes)
    return entrees
