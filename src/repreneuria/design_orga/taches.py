"""E5.3 et première moitié d'E5.5 : attributs, notes d'automatisabilité et voie de capture.

Le modèle range chaque tâche dans des catégories, avec une phrase de justification. Les six
notes se déduisent de ces catégories par une table fixe : aucun chiffre ne vient du modèle.
"""

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any, get_args
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation import valeurs as v
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Capacite,
    Outil,
    Processus,
    Role,
    Tache,
    TacheOutil,
)
from repreneuria.coeur.valeur.automatisabilite import mode_recommande, note
from repreneuria.coeur.valeur.parametres import Notes, Parametres, parametres_de_depart
from repreneuria.design_orga.libelles import agent_pour, service_pour
from repreneuria.design_orga.parametres import parametres_design
from repreneuria.design_orga.tables import NotationTache, Service, TypeAgent

ETAPE = "attributs_tache"
CONFIANCE_MODELE = 0.50
CONFIANCE_DOUTEUSE = 0.20

_ENTREES: Mapping[str, float] = {
    "structurees": 1,
    "semi_structurees": 0.5,
    "non_structurees": 0,
}
_REGLES: Mapping[str, float] = {"explicites": 1, "implicites": 0.5, "jugement": 0}
_DONNEES: Mapping[str, float] = {"oui": 1, "partiellement": 0.5, "non": 0}
_TOLERANCE: Mapping[str, float] = {"forte": 1, "moyenne": 0.5, "nulle": 0}


class AttributsDits(BaseModel):
    """Des textes libres : le code contrôle chaque valeur (`_ou_prudent`)."""

    model_config = ConfigDict(extra="ignore")

    numero: int
    entrees: str = Field(description="|".join(get_args(v.Entrees)))
    regles: str = Field(description="|".join(get_args(v.Regles)))
    nature: str = Field(description="|".join(get_args(v.Nature)))
    tolerance_erreur: str = Field(description="|".join(get_args(v.ToleranceErreur)))
    donnees_disponibles: str = Field(description="|".join(get_args(v.DonneesDisponibles)))
    type_agent: str = Field(description="|".join(get_args(TypeAgent)))
    service: str = Field(description="|".join(get_args(Service)))
    justification: str = Field(description="une phrase courte")


# Valeur retenue quand le modèle sort de la liste : celle qui automatise le moins.
PRUDENTES: Mapping[str, tuple[object, str | None]] = {
    "entrees": (v.Entrees, "non_structurees"),
    "regles": (v.Regles, "jugement"),
    "nature": (v.Nature, "relation"),
    "tolerance_erreur": (v.ToleranceErreur, "nulle"),
    "donnees_disponibles": (v.DonneesDisponibles, "non"),
    "type_agent": (TypeAgent, None),
    "service": (Service, None),
}


def _ou_prudent(dits: AttributsDits) -> tuple[dict[str, Any], list[str]]:
    """Les catégories, et les champs où le modèle est sorti de la liste."""
    valeurs: dict[str, Any] = {}
    refusees = []
    for champ, (admis, prudente) in PRUDENTES.items():
        dite = getattr(dits, champ)
        if dite in get_args(admis):
            valeurs[champ] = dite
        else:
            valeurs[champ] = prudente
            refusees.append(champ)
    return valeurs, refusees


class AttributsDuRole(BaseModel):
    model_config = ConfigDict(extra="ignore")

    taches: list[AttributsDits]


CONSIGNE = """Tu classes les tâches d'un rôle dans une entreprise. Une entrée par tâche, avec son
numéro. Choisis parmi les valeurs permises :
- entrees : structurees (base, formulaire), semi_structurees (courriel type, facture, tableur),
  non_structurees (conversation, visite, texte libre).
- regles : explicites (écrites ou évidentes), implicites (connues par l'habitude), jugement.
- nature : physique (manipuler, conduire, ranger des objets), relation (négocier, encadrer,
  rencontrer des personnes), information (tout le reste).
- tolerance_erreur : forte (sans gravité), moyenne (se corrige), nulle (engage l'entreprise).
- donnees_disponibles : oui (dans un logiciel), partiellement, non.
- type_agent, l'aide la plus utile : extracteur (lire un document), classeur (trier),
  rapprocheur (comparer deux sources), redacteur (écrire), analyste (calculer, synthétiser),
  veilleur (surveiller l'extérieur), coordinateur (suivre et relancer), verificateur (contrôler).
- service : le service qui correspond le mieux.
- justification : une phrase courte, sans aucun chiffre."""


def notes_depuis(
    entrees: v.Entrees,
    regles: v.Regles,
    nature: v.Nature,
    tolerance_erreur: v.ToleranceErreur,
    donnees_disponibles: v.DonneesDisponibles,
) -> Notes:
    """Table fixe, celle de la grille du modèle de valeur (section 1)."""
    return Notes(
        structure_entrees=_ENTREES[entrees],
        regles=_REGLES[regles],
        donnees_disponibles=_DONNEES[donnees_disponibles],
        tolerance_erreur=_TOLERANCE[tolerance_erreur],
        part_relation=0 if nature == "relation" else 1,
        part_physique=0 if nature == "physique" else 1,
    )


def note_de(notation: NotationTache, parametres: Parametres) -> float:
    return note(
        notes_depuis(
            notation.entrees,
            notation.regles,
            notation.nature,
            notation.tolerance_erreur,
            notation.donnees_disponibles,
        ),
        parametres,
    )


def voie_proposee(
    nature: v.Nature, service: str | None, effectif: float, part_du_role: float
) -> v.VoieCapture:
    """Comment le temps libéré pourrait devenir du résultat. Un humain confirme toujours.

    Dans un rôle d'une ou deux personnes, quelques heures gagnées ne suppriment aucun poste.
    """
    if nature != "information":
        return "confort"
    if service in ("prospection", "devis", "comptes_clients"):
        return "reaffectation_vente"
    if effectif >= 5:
        return "depart_non_remplace"
    if effectif >= 3 and part_du_role >= 0.25:
        return "embauche_evitee"
    return "confort"


def noter_taches(
    session: Session, depot: Depot, client: ClientModele, parts: Mapping[UUID, float]
) -> int:
    """Un appel par rôle. Reprend où il s'est arrêté : une tâche déjà notée est laissée."""
    deja = {n.tache_id for n in depot.lister(NotationTache)}
    roles = {r.id: r for r in depot.lister(Role, ["valide", "propose"])}
    outils = {o.id: o.nom for o in depot.lister(Outil, ["valide", "propose"])}
    processus = {p.id: p.nom for p in depot.lister(Processus, ["valide", "propose"])}
    par_tache: dict[UUID, list[str]] = defaultdict(list)
    for lien in depot.lister(TacheOutil, ["valide", "propose"]):
        if lien.outil_id in outils:
            par_tache[lien.tache_id].append(outils[lien.outil_id])
    par_role: dict[UUID, list[Tache]] = defaultdict(list)
    for t in depot.lister(Tache, ["valide", "propose"]):
        if t.id not in deja and t.role_id in roles and t.role_id is not None:
            par_role[t.role_id].append(t)
    nombre = 0
    for role in sorted(roles.values(), key=lambda r: r.intitule):
        taches = sorted(par_role[role.id], key=lambda t: t.libelle)
        if not taches:
            continue
        contenu = json.dumps(
            {
                "role": role.intitule,
                "taches": [
                    {
                        "numero": i,
                        "tache": t.libelle,
                        "processus": processus.get(t.processus_id) if t.processus_id else None,
                        "logiciels": sorted(par_tache[t.id]),
                    }
                    for i, t in enumerate(taches, start=1)
                ],
            },
            ensure_ascii=False,
        )
        dits = client.appel_type(AttributsDuRole, CONSIGNE, contenu, etape=ETAPE)
        nombre += _enregistrer(depot, role, taches, dits.taches, parts, processus)
        session.commit()
    return nombre


def _enregistrer(
    depot: Depot,
    role: Role,
    taches: Sequence[Tache],
    dits: Sequence[AttributsDits],
    parts: Mapping[UUID, float],
    processus: Mapping[UUID, str],
) -> int:
    par_numero = {d.numero: d for d in dits if 1 <= d.numero <= len(taches)}
    for numero, d in par_numero.items():
        tache = taches[numero - 1]
        valeurs, refusees = _ou_prudent(d)
        nom_processus = processus.get(tache.processus_id, "") if tache.processus_id else ""
        valeurs["service"] = service_pour(nom_processus, valeurs["service"])
        valeurs["type_agent"] = (
            None
            if valeurs["nature"] == "physique"
            else agent_pour(tache.libelle, valeurs["type_agent"])
        )
        justification = d.justification.strip()[:300] or "Sans justification"
        if refusees:
            justification += f" [À revoir, réponse hors liste : {', '.join(refusees)}]"
        depot.ajouter(
            NotationTache(
                tache_id=tache.id,
                **valeurs,
                voie_capture=voie_proposee(
                    valeurs["nature"], valeurs["service"], role.effectif, parts.get(tache.id, 0)
                ),
                justification=justification,
                source=f"modele:{ETAPE}",
                confiance=CONFIANCE_DOUTEUSE if refusees else CONFIANCE_MODELE,
            )
        )
    return len(par_numero)


def est_differenciante(depot: Depot, tache: Tache) -> bool:
    """La tâche sert une capacité qui distingue l'entreprise : un agent n'y est jamais seul."""
    if tache.processus_id is None:
        return False
    capacite_id = depot.obtenir(Processus, tache.processus_id).capacite_id
    return capacite_id is not None and (
        depot.obtenir(Capacite, capacite_id).classe == "differenciante"
    )


def appliquer(depot: Depot, notation: NotationTache, auteur: str) -> None:
    """Recopie une notation validée sur sa tâche. La capture n'est confirmée que si un humain
    l'a cochée."""
    if notation.statut != "valide":
        raise ValueError("Une notation s'applique après validation")
    tache = depot.obtenir(Tache, notation.tache_id)
    p, v_p = parametres_design(), parametres_de_depart()
    notes = notes_depuis(
        notation.entrees,
        notation.regles,
        notation.nature,
        notation.tolerance_erreur,
        notation.donnees_disponibles,
    )
    mode = mode_recommande(note(notes, v_p), est_differenciante(depot, tache), v_p)
    champs = {
        "entrees": notation.entrees,
        "regles": notation.regles,
        "nature": notation.nature,
        "tolerance_erreur": notation.tolerance_erreur,
        "donnees_disponibles": notation.donnees_disponibles,
        "notes_automatisabilite": notes.model_dump(),
        # La supervision reprend une part du temps libéré : elle se déduit de la valeur.
        "supervision_min_execution": p.part_supervision
        * v_p.part_liberee[mode]["central"]
        * (tache.duree_min or 0),
        "risque": p.risque[notation.tolerance_erreur],
        "effort_jours": p.effort_jours["automatise" if mode == "automatise" else "augmente"],
    }
    depot.modifier(tache, auteur, **champs)
    if notation.capture_confirmee:
        depot.confirmer_capture(tache, notation.voie_capture, auteur)
