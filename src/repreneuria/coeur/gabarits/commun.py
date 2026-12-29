"""Gabarit de secteur : ses entrées, ses formules, et son instanciation en métriques."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from uuid import UUID

from repreneuria.coeur.domaine.modeles import Metrique
from repreneuria.coeur.moteur.formule import evaluer
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif

# Fin du pont de valeur en deux points, commune à tous les secteurs.
PONT: Mapping[str, str] = {
    "EQUITY_ENTRY": "EBITDA_ENTRY * ENTRY_MULTIPLE - NET_DEBT_ENTRY",
    "EQUITY_EXIT": "EBITDA_EXIT * EXIT_MULTIPLE - NET_DEBT_EXIT",
    "MOIC": "EQUITY_EXIT / EQUITY_ENTRY",
}


class EntreesInvalides(ValueError):
    """Entrées manquantes ou inconnues pour un gabarit."""


@dataclass(frozen=True)
class Gabarit:
    secteur: str
    entrees: tuple[str, ...]
    formules: Mapping[str, str]
    # Photographie de l'entrée, calculée une fois à l'instanciation : un levier qui modifie
    # l'exploitation change la sortie, jamais le prix payé à l'entrée.
    figees: Mapping[str, str] = field(default_factory=dict)

    def instancier(self, entreprise_id: UUID, valeurs: Mapping[str, float]) -> list[Metrique]:
        manquantes = set(self.entrees) - set(valeurs)
        inconnues = set(valeurs) - set(self.entrees)
        if manquantes or inconnues:
            raise EntreesInvalides(
                f"Gabarit {self.secteur} — manquantes : {sorted(manquantes)}, "
                f"inconnues : {sorted(inconnues)}"
            )
        vocabulaire = vocabulaire_actif(self.secteur)

        def creer(code: str, valeur: float | None, formule: str | None) -> Metrique:
            return Metrique(
                id=f"{entreprise_id}:{code}",
                entreprise_id=entreprise_id,
                code=code,
                libelle=code,
                unite=vocabulaire.metriques[code].unite,
                formule=formule,
                valeur=valeur,
            )

        return [
            *(creer(code, valeurs[code], None) for code in self.entrees),
            *(creer(code, evaluer(f, valeurs), None) for code, f in self.figees.items()),
            *(creer(code, None, formule) for code, formule in self.formules.items()),
        ]
