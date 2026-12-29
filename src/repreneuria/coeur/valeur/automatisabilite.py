"""Note d'automatisabilité et mode recommandé."""

from repreneuria.coeur.valeur.parametres import Mode, Notes, Parametres


def note(notes: Notes, parametres: Parametres) -> float:
    poids = parametres.poids_automatisabilite.model_dump()
    # Arrondi : une somme de poids ne doit pas franchir un seuil par erreur de virgule.
    total = round(sum(poids[c] * valeur for c, valeur in notes.model_dump().items()), 9)
    if notes.part_physique == 0:
        return min(total, parametres.plafond_tache_physique)
    return total


def mode_recommande(note_tache: float, est_differenciante: bool, parametres: Parametres) -> Mode:
    if note_tache < parametres.seuil_augmente:
        return "humain"
    if note_tache <= parametres.seuil_automatise or est_differenciante:
        return "augmente"
    return "automatise"
