"""E6.2 — Le processus tel qu'il se fait aujourd'hui, et ce que personne n'en a dit."""

import re
from collections.abc import Sequence
from typing import Literal

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.design_orga.scoring import LigneTache
from repreneuria.design_orga.vue import Vue
from repreneuria.sops.bibliotheque import ParametresSop
from repreneuria.sops.schema import slug

Place = Literal["flux", "exception", "autre_rythme"]
# Ordre habituel d'un dossier : on trie, on lit, on compare, on calcule, on écrit, on suit.
_ORDRE = (
    "classeur",
    "extracteur",
    "rapprocheur",
    "analyste",
    "redacteur",
    "coordinateur",
    "verificateur",
    "veilleur",
)
_SAISIE = re.compile(r"\b(saisir|ressaisir|mettre a jour|transmettre|pointer)\b")


class EtapeActuelle(Modele):
    id: str
    type: Literal["humain"] = "humain"
    tache: str
    role: str
    outils: tuple[str, ...]
    fois_par_an: float | None
    minutes: float | None
    place: Place
    remarques: tuple[str, ...] = ()


class ProcessusActuel(Modele):
    processus: str
    procedure_ecrite: bool
    executions_an: float
    etapes: tuple[EtapeActuelle, ...]
    questions: tuple[str, ...]


def placer(frequence: float | None, flux: float, p: ParametresSop) -> Place:
    if frequence is None or flux <= 0:
        return "flux"
    part = frequence / flux
    if part < p.part_autre_rythme:
        return "autre_rythme"
    return "exception" if part < p.part_exception else "flux"


def _rang(ligne: LigneTache, place: Place) -> tuple[int, int, str]:
    ordre = _ORDRE.index(ligne.type_agent) if ligne.type_agent in _ORDRE else len(_ORDRE)
    return ("flux", "exception", "autre_rythme").index(place), ordre, ligne.libelle


def reconstituer(
    nom: str, lignes: Sequence[LigneTache], vue: Vue, p: ParametresSop
) -> ProcessusActuel:
    """`lignes` : toutes les tâches du processus, même humaines."""
    vues = {t.id: t for t in vue.taches}
    frequences = [f for x in lignes if (f := vues[x.id].frequence_an)]
    flux = max(frequences, default=0.0)
    places = {x.id: placer(vues[x.id].frequence_an, flux, p) for x in lignes}
    etapes, questions = [], []
    precedent: str | None = None
    for ligne in sorted(lignes, key=lambda x: _rang(x, places[x.id])):
        t = vues[ligne.id]
        remarques = []
        if _SAISIE.search(normaliser(t.libelle)) and len(t.outils) >= 2:
            remarques.append(f"Ressaisie possible entre {' et '.join(t.outils)}")
        if precedent and precedent != ligne.role and places[ligne.id] == "flux":
            remarques.append(f"Attente possible : le dossier passe de {precedent} à {ligne.role}")
        if places[ligne.id] == "flux":
            precedent = ligne.role
        etapes.append(
            EtapeActuelle(
                id=slug(t.libelle),
                tache=t.libelle,
                role=ligne.role,
                outils=t.outils,
                fois_par_an=t.frequence_an,
                minutes=round(t.duree_min, 1) if t.duree_min else None,
                place=places[ligne.id],
                remarques=tuple(remarques),
            )
        )
        if not t.outils:
            questions.append(f"Avec quel outil et quelles données se fait « {t.libelle} » ?")
        if not t.racontee:
            questions.append(
                f"Personne n'a raconté « {t.libelle} » en entretien : comment cela se passe-t-il ?"
            )
    fiche = next((x for x in vue.processus if x.nom == nom), None)
    ecrit = bool(fiche and fiche.est_ecrit)
    if not ecrit:
        questions.insert(
            0, "Aucune procédure écrite, l'ordre des étapes est supposé. Est-il juste ?"
        )
    questions += [
        f"« {e.tache} » ne concerne qu'une partie des dossiers : lesquels, et qui en décide ?"
        for e in etapes
        if e.place == "exception"
    ]
    return ProcessusActuel(
        processus=nom,
        procedure_ecrite=ecrit,
        executions_an=flux,
        etapes=tuple(etapes),
        questions=tuple(questions),
    )
