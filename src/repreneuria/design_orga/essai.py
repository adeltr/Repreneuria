"""Relecture simulée des propositions d'E5 pour une entreprise de test. Jamais pour un pilote."""

from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Capacite, Moat, Processus, Role, Tache
from repreneuria.coeur.valeur.automatisabilite import mode_recommande
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga.capacites import classer, lire_moats, types_de_capacites
from repreneuria.design_orga.parametres import parametres_design
from repreneuria.design_orga.tables import NotationTache
from repreneuria.design_orga.taches import appliquer, est_differenciante, note_de, voie_proposee

AUTEUR = "relecture d'essai"
ATTRIBUTS = ("entrees", "regles", "nature", "tolerance_erreur", "donnees_disponibles")


class AccordModele(Modele):
    """Ce que valent les catégories du modèle, face à la vérité terrain."""

    taches: int
    par_attribut: dict[str, float]
    meme_mode: float


def poser_moats(depot: Depot, chemin: Path) -> int:
    lignes = yaml.safe_load(chemin.read_text("utf-8"))
    for x in lignes:
        depot.valider(depot.ajouter(Moat(**x, source="saisie", statut="propose")), AUTEUR)
    return len(lignes)


def relire_capacites(depot: Depot, verite: Mapping[str, Any]) -> float:
    """Corrige les rattachements, valide la carte, et rend la part que le modèle avait juste.

    La classe n'est pas soufflée : elle vient toujours des MOATs.
    """
    noms = {c["cle"]: c["nom"] for c in verite["capacite"]}
    vraies = {p["nom"]: noms[p["capacite"]] for p in verite["processus"]}
    types = {t.nom: t for t in types_de_capacites(depot.entreprise().secteur)}
    moats = lire_moats(depot)
    notes = {k: (m.note, m.justification) for k, m in moats.items()}
    minimum = parametres_design().moat_minimum
    par_nom = {c.nom: c for c in depot.lister(Capacite)}
    justes = 0
    processus = depot.lister(Processus, ["valide"])
    for p in processus:
        nom = vraies[p.nom]
        if nom not in par_nom:
            classe, _, fondement = classer(types[nom], notes, minimum)
            par_nom[nom] = depot.ajouter(
                Capacite(
                    nom=nom,
                    niveau=2,
                    classe=classe,
                    moat_id=moats[fondement].id if fondement else None,
                    source="saisie",
                    statut="propose",
                )
            )
        justes += p.capacite_id == par_nom[nom].id
        p.capacite_id = par_nom[nom].id
    gardees = {p.capacite_id for p in processus}
    for c in depot.lister(Capacite, ["propose"]):
        (depot.valider if c.id in gardees else depot.rejeter)(c, AUTEUR)
    return justes / len(processus) if processus else 0.0


def relire_notations(depot: Depot, verite: Mapping[str, Any]) -> AccordModele:
    """Corrige les catégories, confirme les voies crédibles, et mesure le modèle au passage."""
    roles = {r.id: r for r in depot.lister(Role)}
    intitules = {x["cle"]: x["intitule"] for x in verite["role"]}
    vraies = {(intitules[t["role"]], t["libelle"]): t for t in verite["tache"]}
    parts = {a["tache"]: a["part_temps"] for a in verite["affectation"]}
    parametres = parametres_de_depart()
    # Un départ non remplacé suppose un poste entier ; une embauche évitée, un demi-poste.
    seuils = {"depart_non_remplace": 1.0, "embauche_evitee": 0.5}
    liberes: dict[tuple[UUID, str], float] = defaultdict(float)
    vues = []
    justes = dict.fromkeys(ATTRIBUTS, 0)
    meme_mode = nombre = 0
    for n in depot.lister(NotationTache, ["propose"]):
        tache = depot.obtenir(Tache, n.tache_id)
        if tache.role_id is None:
            continue
        role = roles[tache.role_id]
        vraie = vraies[role.intitule, tache.libelle]
        mode = mode_recommande(note_de(n, parametres), est_differenciante(depot, tache), parametres)
        for a in ATTRIBUTS:
            justes[a] += getattr(n, a) == vraie[a]
        champs = {a: vraie[a] for a in ATTRIBUTS}
        champs["voie_capture"] = voie_proposee(
            vraie["nature"], n.service, role.effectif, parts[vraie["cle"]]
        )
        depot.modifier(n, AUTEUR, **champs)
        juste = mode_recommande(
            note_de(n, parametres), est_differenciante(depot, tache), parametres
        )
        meme_mode += mode == juste
        etp = parametres.part_liberee[juste]["central"] * parts[vraie["cle"]] * role.effectif
        net = etp * (1 - parametres_design().part_supervision)
        liberes[role.id, n.voie_capture] += net
        vues.append((n, role.id))
        nombre += 1
    for n, role_id in vues:
        seuil = seuils.get(n.voie_capture)
        n.capture_confirmee = seuil is not None and liberes[role_id, n.voie_capture] >= seuil
        appliquer(depot, n, AUTEUR)
    return AccordModele(
        taches=nombre,
        par_attribut={a: justes[a] / nombre if nombre else 0 for a in ATTRIBUTS},
        meme_mode=meme_mode / nombre if nombre else 0,
    )
