"""Contrat du copilote : des causes et des leviers, dans le vocabulaire actif, sans résultat."""

from collections.abc import Mapping
from typing import Any

from repreneuria.coeur.domaine.modeles import CauseProposee, LevierPropose, Modele
from repreneuria.coeur.vocabulaire.registre import VocabulaireActif

# Sections que l'original retire en silence. Tout autre champ inconnu fait rejeter la
# proposition, y compris un résultat glissé dans un levier.
SECTIONS_RETIREES = frozenset({"resultats_scenario", "hypotheses"})


class Proposition(Modele):
    causes: tuple[CauseProposee, ...] = ()
    leviers: tuple[LevierPropose, ...] = ()


def assainir(brut: Mapping[str, Any], vocabulaire: VocabulaireActif) -> Proposition:
    """Lève `ValidationError` ou `HorsVocabulaire` si un seul élément est inacceptable."""
    proposition = Proposition.model_validate(
        {cle: valeur for cle, valeur in brut.items() if cle not in SECTIONS_RETIREES}
    )
    for cause in proposition.causes:
        vocabulaire.controler_cause(cause)
    for levier in proposition.leviers:
        vocabulaire.controler_levier(levier)
    return proposition
