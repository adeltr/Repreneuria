"""Potentiel IA approximatif, à partir de la masse salariale et d'un profil de secteur.

C'est une hypothèse : ni la répartition des métiers, ni les notes, ni les taux ne sont
validés sur un cas réel.
"""

from functools import cache
from importlib.resources import files
from typing import Literal, Self

import yaml
from pydantic import model_validator

from repreneuria.avant_rachat.parametres import ParametresScreening
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur.automatisabilite import mode_recommande, note
from repreneuria.coeur.valeur.parametres import (
    SCENARIOS,
    Mode,
    NomScenario,
    Notes,
    Parametres,
    Part,
)


class MetierReference(Modele):
    nom: str
    taches: dict[str, tuple[int, ...]]  # profil de tâche : identifiants O*NET


class ReferentielMetiers(Modele):
    statut: Literal["propose", "valide"]
    profils: dict[str, tuple[Part, Part, Part, Part, Part, Part]]
    metiers: dict[str, MetierReference]
    secteurs: dict[str, dict[str, Part]]

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        for metier in self.metiers.values():
            if inconnus := set(metier.taches) - set(self.profils):
                raise ValueError(f"{metier.nom} : profils inconnus {sorted(inconnus)}")
        for secteur, parts in self.secteurs.items():
            if set(parts) - set(self.metiers) or abs(sum(parts.values()) - 1) > 1e-9:
                raise ValueError(f"{secteur} : métiers inconnus ou total différent de 1")
        return self


@cache
def referentiel_metiers() -> ReferentielMetiers:
    contenu = files("repreneuria.avant_rachat").joinpath("metiers.yaml").read_text("utf-8")
    return ReferentielMetiers.model_validate(yaml.safe_load(contenu))


class PotentielMetier(Modele):
    metier: str
    part_masse_salariale: float
    note_moyenne: float
    mode: Mode
    taches_notees: int


class PotentielIA(Modele):
    masse_salariale: float
    metiers: tuple[PotentielMetier, ...]
    gain_brut: dict[NomScenario, float]
    gain_net: dict[NomScenario, float]  # après coût des modèles, supervision et outils
    notes_relues: bool
    profil: str


def note_moyenne(metier: MetierReference, ref: ReferentielMetiers, parametres: Parametres) -> float:
    notes = [
        note(
            Notes.model_validate(dict(zip(Notes.model_fields, ref.profils[profil], strict=True))),
            parametres,
        )
        for profil, taches in metier.taches.items()
        for _ in taches
    ]
    return sum(notes) / len(notes)


def estimer(
    masse_salariale: float,
    secteur: str,
    parametres: Parametres,
    p: ParametresScreening,
    ref: ReferentielMetiers | None = None,
) -> PotentielIA:
    ref = ref or referentiel_metiers()
    profil = secteur if secteur in ref.secteurs else "generic"
    metiers = []
    brut = dict.fromkeys(SCENARIOS, 0.0)
    for code, part in ref.secteurs[profil].items():
        metier = ref.metiers[code]
        moyenne = note_moyenne(metier, ref, parametres)
        total = sum(len(t) for t in metier.taches.values())
        # Un métier surtout physique ne libère rien, même si quelques tâches s'automatisent.
        physiques = sum(
            len(t) for profil_t, t in metier.taches.items() if ref.profils[profil_t][5] == 0
        )
        mode: Mode = (
            "humain" if 2 * physiques >= total else mode_recommande(moyenne, False, parametres)
        )
        metiers.append(
            PotentielMetier(
                metier=metier.nom,
                part_masse_salariale=part,
                note_moyenne=moyenne,
                mode=mode,
                taches_notees=total,
            )
        )
        for s in SCENARIOS:
            libere = moyenne * parametres.part_liberee[mode][s] * p.taux_capture_prudent[s]
            brut[s] += masse_salariale * part * libere
    return PotentielIA(
        masse_salariale=masse_salariale,
        metiers=tuple(metiers),
        gain_brut=brut,
        gain_net={s: brut[s] * (1 - p.part_cout_fonctionnement[s]) for s in SCENARIOS},
        notes_relues=ref.statut == "valide",
        profil=profil,
    )
