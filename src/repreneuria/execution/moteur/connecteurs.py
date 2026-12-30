"""Accès aux outils de l'entreprise. Pour l'essai, ils sont simulés.

Un connecteur réel commence en lecture seule ; il n'agit qu'avec l'accord écrit de
l'entreprise. `agir` n'exécute rien : l'action va dans la boîte d'envoi (`ActionFaite`).
"""

from collections.abc import Mapping
from typing import Any, Protocol


class OutilInterdit(PermissionError):
    """L'outil n'est pas dans `outils_autorises`, ou n'a pas de connecteur."""


class Connecteur(Protocol):
    def lire(self, objet: str, cle: str) -> dict[str, Any] | None:
        """Référence d'un dossier, ou None si l'outil ne la connaît pas."""
        ...


class ConnecteurSimule:
    """Lit un dictionnaire préparé : {objet: {clé: valeurs}}."""

    def __init__(self, contenu: Mapping[str, Mapping[str, dict[str, Any]]] | None = None) -> None:
        self._contenu = contenu or {}
        self.lectures = 0

    def lire(self, objet: str, cle: str) -> dict[str, Any] | None:
        self.lectures += 1
        return self._contenu.get(objet, {}).get(cle)
