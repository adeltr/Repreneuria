"""Trésorerie des prochaines semaines, par addition de ce qui est connu. Aucune prévision floue."""

from collections.abc import Iterable
from datetime import date, timedelta

from pydantic import Field

from repreneuria.coeur.domaine.modeles import Modele

SEMAINES = 8


class Flux(Modele):
    """Un encaissement (positif) ou un paiement (négatif), à sa date prévue."""

    date: date
    montant: float
    libelle: str


class Semaine(Modele):
    lundi: date
    entrees: float
    sorties: float
    solde: float
    sous_le_seuil: bool


class Projection(Modele):
    semaines: tuple[Semaine, ...]
    # Encaissements déjà en retard : personne ne sait quand ils viendront, ils ne comptent pas.
    en_retard: float = Field(ge=0)


def projeter(
    solde: float, flux: Iterable[Flux], aujourd_hui: date, seuil: float, nombre: int = SEMAINES
) -> Projection:
    """Un paiement en retard, lui, reste dû : il tombe dans la première semaine."""
    connus = list(flux)
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    en_retard = sum(f.montant for f in connus if f.montant > 0 and f.date < aujourd_hui)
    semaines = []
    for i in range(nombre):
        debut, fin = lundi + timedelta(weeks=i), lundi + timedelta(weeks=i + 1)
        entrees = sum(
            f.montant for f in connus if f.montant > 0 and max(debut, aujourd_hui) <= f.date < fin
        )
        sorties = sum(
            f.montant
            for f in connus
            if f.montant < 0 and f.date < fin and (i == 0 or f.date >= debut)
        )
        solde += entrees + sorties
        semaines.append(
            Semaine(
                lundi=debut,
                entrees=round(entrees, 2),
                sorties=round(sorties, 2),
                solde=round(solde, 2),
                sous_le_seuil=solde < seuil,
            )
        )
    return Projection(semaines=tuple(semaines), en_retard=round(en_retard, 2))
