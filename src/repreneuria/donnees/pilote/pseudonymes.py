"""Pseudonymes stables des personnes d'un pilote.

La table des noms reste dans le dossier du pilote, chiffrée. Sa clé vient de `PILOTE_CLE`
et n'est jamais écrite sur disque. La base ne contient que les pseudonymes.
"""

import json
import os
import unicodedata
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from repreneuria.coeur.bdd import ConfigurationManquante

FICHIER = "noms.chiffre"


class ClePiloteInvalide(ValueError):
    """La clé ne déchiffre pas la table de ce pilote."""


class Pseudonymes:
    def __init__(self, dossier: Path) -> None:
        cle = os.environ.get("PILOTE_CLE", "").strip()
        if not cle:
            raise ConfigurationManquante(
                "PILOTE_CLE n'est pas définie (en créer une : repreneuria pilote nouvelle-cle)."
            )
        try:
            self._chiffre = Fernet(cle)
        except ValueError as erreur:
            raise ClePiloteInvalide("PILOTE_CLE n'est pas une clé valide") from erreur
        self._fichier = dossier / FICHIER
        self._noms: dict[str, str] = {}
        if self._fichier.exists():
            try:
                self._noms = json.loads(self._chiffre.decrypt(self._fichier.read_bytes()))
            except InvalidToken as erreur:
                raise ClePiloteInvalide("PILOTE_CLE ne correspond pas à ce pilote") from erreur

    @property
    def connus(self) -> tuple[str, ...]:
        return tuple(self._noms)

    def pour(self, nom: str) -> str:
        """Casse, accents, espaces et ordre des mots ne comptent pas."""
        lettres = unicodedata.normalize("NFKD", nom)
        lettres = "".join(c for c in lettres if not unicodedata.combining(c))
        cle = " ".join(sorted(lettres.casefold().split()))
        return self._noms.setdefault(cle, f"P-{len(self._noms) + 1}")

    def enregistrer(self) -> None:
        provisoire = self._fichier.with_suffix(".tmp")
        provisoire.touch(mode=0o600)
        contenu = json.dumps(self._noms, ensure_ascii=False).encode()
        provisoire.write_bytes(self._chiffre.encrypt(contenu))
        provisoire.replace(self._fichier)
