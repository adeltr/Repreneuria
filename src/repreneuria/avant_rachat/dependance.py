"""Score de dépendance aux personnes clés, de 0 (aucune) à 100."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Literal, get_args

from repreneuria.avant_rachat.constats import Etat, Question
from repreneuria.avant_rachat.parametres import ParametresScreening
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur.parametres import SCENARIOS, NomScenario, Part

Critere = Literal["concentration", "relation", "recurrence", "savoir", "unique", "equipe"]
CRITERES: tuple[Critere, ...] = get_args(Critere)
NOMS: Mapping[Critere, str] = {
    "concentration": "Concentration clients",
    "relation": "Relation commerciale tenue par une personne clé",
    "recurrence": "Revenu non répété",
    "savoir": "Savoir non écrit",
    "unique": "Tâches tenues par une seule personne",
    "equipe": "Équipe de direction sans second",
}
QUESTIONS: Mapping[Critere, str] = {
    "concentration": "Quelle part du chiffre d'affaires font les trois premiers clients ?",
    "relation": "Quels clients sont suivis par le dirigeant lui-même, et pour quel montant ?",
    "recurrence": "Quelle part du chiffre d'affaires est sous contrat ou commandée chaque mois ?",
    "savoir": "Quels processus ont une procédure écrite et à jour ?",
    "unique": "Que se passe-t-il si le responsable des prix ou l'informaticien s'absente un mois ?",
    "equipe": "Chaque fonction clé a-t-elle un second, et qui reste après la cession ?",
}


class MesuresDependance(Modele):
    """Parts mesurées en data room, de 0 à 1. None : inconnue."""

    part_trois_premiers_clients: Part | None = None
    part_suivie_par_une_personne: Part | None = None
    part_recurrente: Part | None = None
    part_processus_ecrits: Part | None = None
    part_taches_a_personne_unique: Part | None = None
    part_fonctions_avec_second: Part | None = None


class LigneDependance(Modele):
    critere: Critere
    degre: float  # 0 : aucune dépendance ; 1 : dépendance totale
    points: float
    poids: float
    etat: Etat


class Dependance(Modele):
    score: float
    lignes: tuple[LigneDependance, ...]
    part_par_defaut: float  # part du poids total qui repose sur une valeur par défaut
    perte: dict[NomScenario, float]  # marge perdue par an


def evaluer(
    mesures: MesuresDependance, marge_exposee: float, ebitda: float, p: ParametresScreening
) -> Dependance:
    m = mesures
    degres: dict[Critere, float | None] = {
        "concentration": None
        if m.part_trois_premiers_clients is None
        else min(1.0, m.part_trois_premiers_clients / p.concentration_maximale),
        "relation": m.part_suivie_par_une_personne,
        "recurrence": None if m.part_recurrente is None else 1 - m.part_recurrente,
        "savoir": None if m.part_processus_ecrits is None else 1 - m.part_processus_ecrits,
        "unique": m.part_taches_a_personne_unique,
        "equipe": None
        if m.part_fonctions_avec_second is None
        else 1 - m.part_fonctions_avec_second,
    }
    poids = p.poids_dependance.model_dump()
    lignes = []
    for critere in CRITERES:
        connu = degres[critere]
        degre = p.degre_par_defaut if connu is None else connu
        lignes.append(
            LigneDependance(
                critere=critere,
                degre=degre,
                points=degre * poids[critere],
                poids=poids[critere],
                etat="a_confirmer" if connu is None else "calcule",
            )
        )
    score = sum(x.points for x in lignes)
    return Dependance(
        score=score,
        lignes=tuple(lignes),
        part_par_defaut=sum(x.poids for x in lignes if x.etat == "a_confirmer") / 100,
        perte={
            s: min(
                max(0.0, marge_exposee) * p.part_exposee[s] * score / 100 * p.taux_de_perte,
                max(0.0, ebitda) * p.perte_maximale_sur_ebitda,
            )
            for s in SCENARIOS
        },
    )


def questions(dependance: Dependance) -> list[Question]:
    return [
        Question(sujet="Dépendance aux personnes clés", texte=QUESTIONS[x.critere])
        for x in dependance.lignes
        if x.etat == "a_confirmer"
    ]


def mesurer_ventes(factures: Iterable[tuple[str, date, float]]) -> MesuresDependance:
    """Concentration et répétition, à partir de (client, date, montant)."""
    montants: dict[str, float] = defaultdict(float)
    mois: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for client, jour, montant in factures:
        montants[client] += montant
        mois[client].add((jour.year, jour.month))
    total = sum(montants.values())
    if total <= 0:
        return MesuresDependance()
    reguliers = sum(m for c, m in montants.items() if len(mois[c]) >= 6)
    return MesuresDependance(
        part_trois_premiers_clients=sum(sorted(montants.values())[-3:]) / total,
        part_recurrente=min(1.0, max(0.0, reguliers / total)),
    )
