"""Quand relancer, et quand passer la main. Des règles seulement : aucun modèle n'en décide.

Rythmes de départ, tirés d'un guide pour PME (`docs/references/guide-pme.md`) : au responsable de
la SOP de les ajuster à ses clients.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

Action = Literal["attendre", "relancer", "escalader"]


@dataclass(frozen=True)
class Sequence:
    """`jours` : après l'envoi du devis, ou après l'échéance de la facture."""

    jours: tuple[int, ...]
    dernier_pas_humain: str | None = None  # ce que la dernière étape a de trop grave


SEQUENCES: Mapping[str, Sequence] = {
    "devis": Sequence((3, 10, 21)),
    "impayes": Sequence((1, 15, 30), "Mise en demeure : à décider et à signer par un humain"),
}
# Un seul de ces faits suffit à rendre le dossier à un humain.
BLOCAGES: Mapping[str, str] = {
    "litige": "Litige déclaré",
    "avoir_attendu": "Le client attend un avoir",
    "reception_contestee": "Le client dit n'avoir rien reçu",
    "procedure_collective": "Procédure collective ouverte",
    "ne_plus_contacter": "Le client demande de ne plus être contacté",
}


def decider(nom: str, jours: int, relances: int, dossier: Mapping[str, Any]) -> tuple[Action, str]:
    """Prochaine action, et pourquoi."""
    if nom not in SEQUENCES:
        raise ValueError(f"Séquence inconnue : {nom}. Au choix : {', '.join(SEQUENCES)}")
    for champ, motif in BLOCAGES.items():
        if dossier.get(champ):
            return "escalader", motif
    if dossier.get("reponse_attendue"):
        return "attendre", ""
    sequence = SEQUENCES[nom]
    if relances >= len(sequence.jours):
        return "escalader", "Plafond de relances"
    prevue = sequence.jours[relances]
    if jours < prevue:
        return "attendre", f"Relance prévue à J+{prevue}"
    if sequence.dernier_pas_humain and relances == len(sequence.jours) - 1:
        return "escalader", sequence.dernier_pas_humain
    return "relancer", f"Relance {relances + 1} sur {len(sequence.jours)}"
