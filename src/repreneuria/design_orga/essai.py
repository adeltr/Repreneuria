"""Relecture simulée des propositions d'E5 pour une entreprise de test. Jamais pour un pilote."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Capacite, Moat, Role, Tache
from repreneuria.coeur.valeur.automatisabilite import mode_recommande
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga.tables import NotationTache
from repreneuria.design_orga.taches import appliquer, note_de, voie_proposee

AUTEUR = "relecture d'essai"
ATTRIBUTS = ("entrees", "regles", "nature", "tolerance_erreur", "donnees_disponibles")
# Voies que ce relecteur confirme. Le temps rendu à la vente attend une mesure réelle.
CONFIRMEES = ("depart_non_remplace", "embauche_evitee")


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


def valider_capacites(depot: Depot) -> None:
    for c in depot.lister(Capacite, ["propose"]):
        depot.valider(c, AUTEUR)


def relire_notations(depot: Depot, verite: Mapping[str, Any]) -> AccordModele:
    """Corrige les catégories, confirme les voies crédibles, et mesure le modèle au passage."""
    roles = {r.id: r for r in depot.lister(Role)}
    intitules = {x["cle"]: x["intitule"] for x in verite["role"]}
    vraies = {(intitules[t["role"]], t["libelle"]): t for t in verite["tache"]}
    parts = {a["tache"]: a["part_temps"] for a in verite["affectation"]}
    parametres = parametres_de_depart()
    justes = dict.fromkeys(ATTRIBUTS, 0)
    meme_mode = nombre = 0
    for n in depot.lister(NotationTache, ["propose"]):
        tache = depot.obtenir(Tache, n.tache_id)
        if tache.role_id is None:
            continue
        role = roles[tache.role_id]
        vraie = vraies[role.intitule, tache.libelle]
        mode = mode_recommande(note_de(n, parametres), False, parametres)
        for a in ATTRIBUTS:
            justes[a] += getattr(n, a) == vraie[a]
        champs = {a: vraie[a] for a in ATTRIBUTS}
        champs["voie_capture"] = voie_proposee(
            vraie["nature"], n.service, role.effectif, parts[vraie["cle"]]
        )
        depot.modifier(n, AUTEUR, **champs)
        n.capture_confirmee = n.voie_capture in CONFIRMEES
        meme_mode += mode == mode_recommande(note_de(n, parametres), False, parametres)
        appliquer(depot, n, AUTEUR)
        nombre += 1
    return AccordModele(
        taches=nombre,
        par_attribut={a: justes[a] / nombre if nombre else 0 for a in ATTRIBUTS},
        meme_mode=meme_mode / nombre if nombre else 0,
    )
