"""Une série mensuelle officielle, et son évolution sur un an."""

from collections.abc import Mapping
from statistics import fmean

from repreneuria.coeur.domaine.modeles import Modele


class Serie(Modele):
    libelle: str
    source: str
    code: str  # activité réellement couverte, parfois plus large que celle demandée
    valeurs: dict[str, float]  # « 2026-10 » : valeur, dans l'ordre

    @property
    def dernier_mois(self) -> str:
        return max(self.valeurs)

    @property
    def evolution_annuelle(self) -> float | None:
        """Moyenne des 12 derniers mois comparée aux 12 précédents. None si l'un manque."""
        mois = sorted(self.valeurs)[-24:]
        if len(mois) < 24:
            return None
        avant, apres = (fmean(self.valeurs[m] for m in x) for x in (mois[:12], mois[12:]))
        return apres / avant - 1 if avant else None


def ordonner(valeurs: Mapping[str, float]) -> dict[str, float]:
    return {m: valeurs[m] for m in sorted(valeurs)}
