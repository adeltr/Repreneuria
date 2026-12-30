"""Relecture simulée d'une entreprise de test, d'après sa vérité terrain.

Elle remplace le relecteur humain pour essayer la suite (E5 à E7). Jamais pour un pilote.
"""

from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.revue.service import Revue
from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Outil, Processus, Role, Tache, Unite

AUTEUR = "relecture d'essai"


def relire(session: Session, depot: Depot, verite: Mapping[str, Any]) -> int:
    """Corrige la structure, les tâches et le temps ; rend le nombre de tâches validées.

    La classe des capacités et les notes d'automatisabilité ne sont pas soufflées.
    """
    revue = Revue(session, depot)
    for type_fait in ("compte", "personne", "outil", "jeu_de_donnees", "indicateur", "processus"):
        for e in revue.file(type_fait):
            revue.valider(e.fait, AUTEUR)

    apis = {normaliser(x["nom"]): x["a_une_api"] for x in verite["outil"]}
    for outil in depot.lister(Outil, ["valide"]):
        revue.corriger(outil, AUTEUR, {"a_une_api": apis.get(normaliser(outil.nom))})

    unites = {normaliser(u.nom): u for u in depot.lister(Unite)}
    for x in verite["unite"]:
        if normaliser(x["nom"]) not in unites:
            unites[normaliser(x["nom"])] = revue.ajouter(Unite(nom=x["nom"]), AUTEUR)
    par_cle = {x["cle"]: unites[normaliser(x["nom"])] for x in verite["unite"]}
    for x in verite["unite"]:
        parent = par_cle[x["parent"]].id if x.get("parent") else None
        revue.corriger(par_cle[x["cle"]], AUTEUR, {"parent_id": parent})

    par_nom = {r.intitule: r for r in depot.lister(Role)}
    roles = {x["cle"]: par_nom[x["intitule"]] for x in verite["role"]}
    for x in verite["role"]:
        superieur = roles[x["superieur"]].id if x.get("superieur") else None
        champs = {"unite_id": par_cle[x["unite"]].id, "superieur_id": superieur}
        revue.corriger(roles[x["cle"]], AUTEUR, champs)

    connus = {normaliser(p.nom): p for p in depot.lister(Processus)}
    for x in verite["processus"]:
        if normaliser(x["nom"]) not in connus:
            fait = Processus(nom=x["nom"], code_apqc=x["code_apqc"], est_ecrit=x["est_ecrit"])
            connus[normaliser(x["nom"])] = revue.ajouter(fait, AUTEUR)
    processus = {x["cle"]: connus[normaliser(x["nom"])].id for x in verite["processus"]}

    parts = {a["tache"]: a["part_temps"] for a in verite["affectation"]}
    presentes = {(t.role_id, t.libelle): t for t in depot.lister(Tache)}
    compte = next(t.compte_id for t in presentes.values() if t.compte_id)
    gardees = set()
    for x in verite["tache"]:
        role = roles[x["role"]]
        tache = presentes.get((role.id, x["libelle"]))
        champs = {
            "processus_id": processus[x["processus"]],
            "frequence_an": x["frequence_an"],
            "duree_min": x["duree_min"],
        }
        if tache is None:
            tache = Tache(libelle=x["libelle"], role_id=role.id, compte_id=compte, **champs)
            revue.ajouter(tache, AUTEUR)
        else:
            revue.corriger(tache, AUTEUR, champs)
        revue.corriger_temps(tache, parts[x["cle"]], AUTEUR)
        gardees.add(tache.id)
    for tache in presentes.values():
        if tache.id not in gardees:
            revue.rejeter(tache, AUTEUR)
    for c in revue.contradictions():
        revue.trancher(c, "Tranché d'après la vérité terrain de l'entreprise de test", AUTEUR)
    session.flush()
    return len(gardees)
