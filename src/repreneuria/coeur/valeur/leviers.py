"""Leviers autres que le temps (modèle de valeur, section 9).

Chaque levier déclare les tâches qu'il touche : c'est ce qui permet de refuser le double
compte.
"""

from collections.abc import Iterable
from itertools import combinations
from typing import ClassVar
from uuid import UUID

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.domaine.types import TypeDelta
from repreneuria.coeur.valeur.parametres import Part, Positif
from repreneuria.coeur.valeur.valeur import Valorisation


class DoubleCompte(ValueError):
    """Un même effet est déclaré deux fois sur les mêmes tâches."""


class LevierDeclare(Modele):
    CATEGORIE: ClassVar[str]
    METRIQUE: ClassVar[str]
    TYPE_DELTA: ClassVar[TypeDelta] = "absolute"
    # Un levier de chiffre d'affaires reste une hypothèse jusqu'à sa mesure (E7.4).
    EST_COMPTABLE: ClassVar[bool] = True

    cle: TexteNonVide
    libelle: TexteNonVide
    taches: frozenset[UUID]
    origine_chiffres: TexteNonVide
    confirme: bool = False
    confiance: Part = 0.5

    def delta(self) -> float:
        raise NotImplementedError


class SousTraitanceEvitee(LevierDeclare):
    CATEGORIE = "COST_OPS"
    METRIQUE = "OPEX"
    montant_achete_an: Positif
    part_reprise: Part

    def delta(self) -> float:
        return -self.montant_achete_an * self.part_reprise


class ErreursEvitees(LevierDeclare):
    CATEGORIE = "COST_OPS"
    METRIQUE = "OPEX"
    avoirs_an: Positif
    cout_reprises_an: Positif
    part_evitee: Part

    def delta(self) -> float:
        return -(self.avoirs_an + self.cout_reprises_an) * self.part_evitee


class GainFinancier(LevierDeclare):
    """Pénalités et escomptes : hors EBITDA, donc sur le flux annuel."""

    CATEGORIE = "COST_OPS"
    METRIQUE = "FCF_ANNUAL"
    penalites_evitees_an: Positif
    escomptes_obtenus_an: Positif

    def delta(self) -> float:
        return self.penalites_evitees_an + self.escomptes_obtenus_an


class EncaissementPlusRapide(LevierDeclare):
    CATEGORIE = "WC_DSO"
    METRIQUE = "DSO"
    jours_gagnes: Positif

    def delta(self) -> float:
        return -self.jours_gagnes


class StockAjuste(LevierDeclare):
    CATEGORIE = "WC_DIO"
    METRIQUE = "DIO"
    TYPE_DELTA = "percent"
    part_reduite: Part

    def delta(self) -> float:
        return -self.part_reduite


class DelaiDeReponse(LevierDeclare):
    """Exprimé en marge brute gagnée : `COGS` n'augmente pas en face."""

    CATEGORIE = "VOLUME"
    METRIQUE = "REVENUE"
    EST_COMPTABLE = False
    devis_an: Positif
    hausse_taux_transformation: Part
    panier_moyen: Positif
    taux_marge_brute: Part

    def delta(self) -> float:
        commandes = self.devis_an * self.hausse_taux_transformation
        return commandes * self.panier_moyen * self.taux_marge_brute


class CouvertureComplete(LevierDeclare):
    """Exprimé en marge brute gagnée : `COGS` n'augmente pas en face."""

    CATEGORIE = "VOLUME"
    METRIQUE = "REVENUE"
    EST_COMPTABLE = False
    dossiers_non_relances_an: Positif
    taux_de_succes_relance: Part
    valeur_moyenne: Positif
    taux_marge_brute: Part

    def delta(self) -> float:
        gagnes = self.dossiers_non_relances_an * self.taux_de_succes_relance
        return gagnes * self.valeur_moyenne * self.taux_marge_brute


def refuser_double_compte(declares: Iterable[LevierDeclare], valorisation: Valorisation) -> None:
    declares = list(declares)
    for a, b in combinations(declares, 2):
        if a.cle == b.cle or (type(a) is type(b) and a.taches & b.taches):
            raise DoubleCompte(f"« {a.libelle} » et « {b.libelle} » comptent le même effet")
    reprises = {
        v.tache.id for v in valorisation.taches if v.tache.voie_capture == "sous_traitance_evitee"
    }
    for levier in declares:
        if isinstance(levier, SousTraitanceEvitee) and levier.taches & reprises:
            raise DoubleCompte(f"« {levier.libelle} » est déjà compté par la voie de capture")
