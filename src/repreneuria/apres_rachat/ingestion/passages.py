"""Découpage d'un document en passages citables."""

import re

from repreneuria.apres_rachat.ingestion.formats import SAUT_DE_PAGE
from repreneuria.coeur.domaine.modeles import Modele

TAILLE_MAX = 1800  # caractères : assez pour un entretien court, assez peu pour un petit modèle


class Decoupe(Modele):
    repere: str  # « page 2, lignes 4 à 18 »
    texte: str


def decouper(texte: str, taille_max: int = TAILLE_MAX) -> list[Decoupe]:
    """Regroupe les paragraphes ; chaque suite rappelle le titre du document."""
    pages = texte.split(SAUT_DE_PAGE)
    premiere = next((x.strip() for x in texte.splitlines() if x.strip()), "")
    titre = premiere if premiere.startswith("#") else ""
    passages: list[Decoupe] = []
    for numero, page in enumerate(pages, start=1):
        prefixe = f"page {numero}, " if len(pages) > 1 else ""
        groupe: list[str] = []
        debut = 1

        def fermer(fin: int) -> None:
            corps = "\n".join(groupe).strip()  # noqa: B023
            if corps:
                rappel = "" if not passages or not titre or corps.startswith("#") else f"{titre}\n"
                passages.append(
                    Decoupe(
                        repere=f"{prefixe}lignes {debut} à {fin}",  # noqa: B023
                        texte=rappel + corps,
                    )
                )

        for rang, ligne in enumerate(_lignes(page, taille_max), start=1):
            taille = sum(len(x) + 1 for x in groupe) + len(ligne)
            nouveau_titre = bool(re.match(r"#{1,3} ", ligne)) and taille > taille_max / 2
            if groupe and (taille > taille_max or nouveau_titre):
                fermer(rang - 1)
                groupe, debut = [], rang
            groupe.append(ligne)
        fermer(debut + len(groupe) - 1)
    return passages


def _lignes(page: str, taille_max: int) -> list[str]:
    """Une ligne plus longue qu'un passage est coupée entre deux mots."""
    lignes = []
    for ligne in page.splitlines():
        while len(ligne) > taille_max:
            coupe = ligne.rfind(" ", 1, taille_max)
            coupe = coupe if coupe > 0 else taille_max
            lignes.append(ligne[:coupe])
            ligne = ligne[coupe:].lstrip()
        lignes.append(ligne)
    return lignes
