"""Note l'ontologie proposée face à une vérité terrain : rappel, précision, erreur de temps.

Ce jeu sert aussi à comparer d'autres outils d'extraction (E8) : la section « extraction »
ne compte que ce que le modèle a lu, sans le questionnaire ni les exports.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any
from uuid import UUID

from repreneuria.apres_rachat.ingestion.lecture import ENTRETIENS
from repreneuria.apres_rachat.tables import Observation, Passage
from repreneuria.apres_rachat.textes import normaliser, ressemblance
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Outil,
    Personne,
    Processus,
    Role,
    Tache,
    TacheOutil,
    Unite,
)

Paire = tuple[str, str]
SEUIL = 0.60


class Note(Modele):
    objet: str
    attendus: int
    trouves: int
    justes: int
    manquants: tuple[str, ...] = ()
    en_trop: tuple[str, ...] = ()

    @property
    def rappel(self) -> float:
        return self.justes / self.attendus if self.attendus else 1.0

    @property
    def precision(self) -> float:
        return self.justes / self.trouves if self.trouves else 1.0


class Evaluation(Modele):
    notes: tuple[Note, ...]
    extraction: tuple[Note, ...]
    ecart_moyen_part: float | None  # en points de temps, sur les tâches retrouvées
    parts_comparees: int
    elements_rejetes: int  # réponses du modèle absentes du passage


def _identiques(a: Paire, b: Paire) -> float:
    return float(tuple(map(normaliser, a)) == tuple(map(normaliser, b)))


def _meme_tache(a: Paire, b: Paire) -> float:
    """Même rôle, et libellés proches."""
    if normaliser(a[0]) != normaliser(b[0]):
        return 0.0
    note = ressemblance(a[1], b[1])
    return note if note >= SEUIL else 0.0


def apparier(
    attendus: Sequence[Paire], trouves: Sequence[Paire], proximite: Callable[[Paire, Paire], float]
) -> dict[Paire, Paire]:
    """Chaque élément ne sert qu'une fois ; les paires les plus proches d'abord."""
    paires = sorted(
        ((proximite(a, t), a, t) for a in attendus for t in trouves), key=lambda x: -x[0]
    )
    resultat: dict[Paire, Paire] = {}
    pris: set[Paire] = set()
    for note, a, t in paires:
        if note > 0 and a not in resultat and t not in pris:
            resultat[a] = t
            pris.add(t)
    return resultat


def _noter(
    objet: str,
    attendus: Sequence[Paire],
    trouves: Sequence[Paire],
    proximite: Callable[[Paire, Paire], float] = _identiques,
) -> Note:
    attendus, trouves = list(dict.fromkeys(attendus)), list(dict.fromkeys(trouves))
    liens = apparier(attendus, trouves, proximite)

    def dire(paires: Sequence[Paire]) -> tuple[str, ...]:
        return tuple(" → ".join(x for x in p if x) for p in paires)

    return Note(
        objet=objet,
        attendus=len(attendus),
        trouves=len(trouves),
        justes=len(liens),
        manquants=dire([a for a in attendus if a not in liens]),
        en_trop=dire([t for t in trouves if t not in liens.values()]),
    )


def evaluer(depot: Depot, verite: Mapping[str, Any]) -> Evaluation:
    def faits[T: (Unite, Role, Processus, Outil, Tache, TacheOutil, Affectation, Personne)](
        table: type[T],
    ) -> list[T]:
        return depot.lister(table, ["propose", "valide"])

    roles = {r.id: r for r in faits(Role)}
    unites = {u.id: u.nom for u in faits(Unite)}
    taches = {t.id: t for t in faits(Tache)}
    outils = {o.id: o.nom for o in faits(Outil)}
    personnes = {p.id: p.role_id for p in faits(Personne)}
    noms = {x["cle"]: x["intitule"] for x in verite["role"]}
    noms_unites = {x["cle"]: x["nom"] for x in verite["unite"]}
    noms_outils = {x["cle"]: x["nom"] for x in verite["outil"]}

    def role_de(identifiant: UUID | None) -> str:
        return roles[identifiant].intitule if identifiant in roles else ""

    vraies = [(noms[t["role"]], t["libelle"]) for t in verite["tache"]]
    paire = {i: (role_de(t.role_id), t.libelle) for i, t in taches.items()}
    role_de_la_tache = {t["cle"]: noms[t["role"]] for t in verite["tache"]}
    liens_vrais = [
        (f"{role_de_la_tache[x['tache']]} : {x['tache']}", noms_outils[x["outil"]])
        for x in verite["tache_outil"]
    ]
    appariees = apparier(vraies, list(dict.fromkeys(paire.values())), _meme_tache)
    vers_la_verite = {trouvee: vraie for vraie, trouvee in appariees.items()}
    liens = [
        (": ".join((f"{v[0]} ", v[1])), outils[x.outil_id])
        for x in faits(TacheOutil)
        if x.tache_id in paire and (v := vers_la_verite.get(paire[x.tache_id]))
    ]
    notes = [
        _noter(
            "Rôles", [(n, "") for n in noms.values()], [(r.intitule, "") for r in roles.values()]
        ),
        _noter(
            "Outils", [(n, "") for n in noms_outils.values()], [(n, "") for n in outils.values()]
        ),
        _noter("Tâches", vraies, list(paire.values()), _meme_tache),
        _noter(
            "Unités", [(n, "") for n in noms_unites.values()], [(n, "") for n in unites.values()]
        ),
        _noter(
            "Processus",
            [(p["nom"], "") for p in verite["processus"]],
            [(p.nom, "") for p in faits(Processus)],
        ),
        _noter(
            "Supérieur d'un rôle",
            [(x["intitule"], noms[x["superieur"]]) for x in verite["role"] if x.get("superieur")],
            [(r.intitule, role_de(r.superieur_id)) for r in roles.values() if r.superieur_id],
        ),
        _noter(
            "Unité d'un rôle",
            [(x["intitule"], noms_unites[x["unite"]]) for x in verite["role"]],
            [(r.intitule, unites[r.unite_id]) for r in roles.values() if r.unite_id],
        ),
        _noter("Outil d'une tâche", liens_vrais, liens),
    ]

    parts_vraies = {
        (role_de_la_tache[a["tache"]], a["tache"]): a["part_temps"] for a in verite["affectation"]
    }
    parts: dict[Paire, float] = {}
    for a in faits(Affectation):
        role_id = a.role_id or personnes.get(a.personne_id) if a.personne_id else a.role_id
        if a.tache_id in taches and (v := vers_la_verite.get(paire[a.tache_id])):
            parts[v] = parts.get(v, 0) + a.part_temps if role_id else a.part_temps
    ecarts = [abs(part - parts_vraies[v]) for v, part in parts.items() if v in parts_vraies]

    lues = [o for o in depot.lister(Observation) if o.type == "tache"]
    extraction = [
        _noter(
            f"Tâches lues dans {nom}",
            vraies,
            [
                (str(o.contenu["role"] or ""), str(o.contenu["libelle"]))
                for o in lues
                if garder(str(o.contenu.get("document")))
            ],
            _meme_tache,
        )
        for nom, garder in (
            ("les entretiens", lambda d: d == ENTRETIENS),
            ("les documents", lambda d: d not in (ENTRETIENS, "questionnaire")),
            ("les deux", lambda d: d != "questionnaire"),
        )
    ]
    return Evaluation(
        notes=tuple(notes),
        extraction=tuple(extraction),
        ecart_moyen_part=sum(ecarts) / len(ecarts) if ecarts else None,
        parts_comparees=len(ecarts),
        elements_rejetes=sum(p.rejets for p in depot.lister(Passage)),
    )
