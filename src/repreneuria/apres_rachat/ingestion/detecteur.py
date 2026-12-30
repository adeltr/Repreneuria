"""Second regard, facultatif, sur les noms de personnes : un petit modèle local, GLiNER2.

Il complète les règles de `masque.py`, sans les remplacer : ce qu'elles trouvent reste masqué.
Il tourne sur la machine et n'envoie rien. Essai du 30 décembre 2026 : voir
`docs/references/outils-et-licences.md`.
"""

import importlib
import os
import re
from pathlib import Path
from typing import Any, Protocol

from repreneuria.coeur.bdd import ConfigurationManquante

VARIABLE = "DETECTEUR_NOMS"
SEUIL = 0.3  # bas : dans le doute, on masque
TAILLE_BLOC = 1200  # caractères ; au-delà, le modèle perd en rappel
_ETIQUETTE = {"person": "first name or last name of a person"}


class DetecteurDeNoms(Protocol):
    def noms(self, texte: str) -> list[str]: ...


def blocs(texte: str, taille: int = TAILLE_BLOC) -> list[str]:
    """Coupe aux fins de ligne, ou aux espaces pour une ligne trop longue."""
    morceaux: list[str] = []
    courant = ""
    for ligne in texte.splitlines(keepends=True):
        while len(ligne) > taille:
            coupe = ligne.rfind(" ", 1, taille)
            coupe = coupe if coupe > 0 else taille
            morceaux += [courant, ligne[:coupe]]
            courant, ligne = "", ligne[coupe:]
        if len(courant) + len(ligne) > taille:
            morceaux.append(courant)
            courant = ""
        courant += ligne
    return [m for m in [*morceaux, courant] if m.strip()]


class DetecteurGliner:
    def __init__(self, dossier: Path) -> None:
        if not dossier.is_dir():
            # Jamais de téléchargement implicite : le modèle est posé là par quelqu'un.
            raise ConfigurationManquante(f"{VARIABLE} : dossier de modèle introuvable, {dossier}")
        try:
            gliner2 = importlib.import_module("gliner2")
        except ImportError as erreur:
            raise ConfigurationManquante(
                f"{VARIABLE} est renseigné mais GLiNER2 n'est pas installé : voir le README"
            ) from erreur
        self._modele: Any = gliner2.AutoExtractor.from_pretrained(str(dossier))

    def noms(self, texte: str) -> list[str]:
        trouves: dict[str, None] = {}
        for bloc in blocs(texte):
            rendu = self._modele.extract_entities(bloc, _ETIQUETTE, threshold=SEUIL)
            for nom in rendu["entities"].get("person", []):
                # Une réponse à cheval sur deux lignes porte deux éléments distincts.
                trouves |= dict.fromkeys(x.strip() for x in re.split(r"[\n,;:]", nom) if x.strip())
        return list(trouves)


def depuis_environnement() -> DetecteurDeNoms | None:
    """`DETECTEUR_NOMS=<dossier du modèle>`. Vide : les règles seules."""
    dossier = os.environ.get(VARIABLE, "").strip()
    return DetecteurGliner(Path(dossier)) if dossier else None
