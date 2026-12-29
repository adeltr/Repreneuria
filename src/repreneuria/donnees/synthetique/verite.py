"""Vérité terrain : l'ontologie telle qu'elle devrait être reconstruite.

Elle sert à noter l'extraction (E4). Elle n'est jamais chargée avec l'entreprise de test.
"""

from collections.abc import Mapping
from typing import Any

from repreneuria.coeur.valeur.parametres import Notes
from repreneuria.donnees.synthetique.profil import Profil

Lignes = list[dict[str, Any]]


def couts_cales(profil: Profil, masse_salariale: float) -> dict[str, float]:
    """Coût par personne et par rôle, calé pour que le total égale les comptes 641 et 645."""
    brut = sum(r.effectif * r.cout for r in profil.roles.values())
    return {cle: r.cout * masse_salariale / brut for cle, r in profil.roles.items()}


def construire_verite(
    profil: Profil, comptes: Mapping[str, float], libelles: Mapping[str, str]
) -> dict[str, Lignes | dict[str, Any]]:
    """Au format de `coeur.organisation.chargement`, sans les hypothèses de valorisation."""
    couts = couts_cales(profil, comptes["641"] + comptes["645"])
    roles: Lignes = []
    personnes: Lignes = []
    taches: Lignes = []
    affectations: Lignes = []
    liens: Lignes = []
    for cle, r in profil.roles.items():
        roles.append(
            {
                "cle": cle,
                "intitule": r.intitule,
                "unite": r.unite,
                "effectif": r.effectif,
                "code_rome": r.rome,
                "code_onet": r.onet,
                "cout_charge_moyen_an": couts[cle],
                "heures_an": profil.heures_an,
                **({"superieur": r.superieur} if r.superieur else {}),
            }
        )
        if r.cle:
            personnes.append(
                {
                    "cle": cle,
                    "pseudonyme": f"P-{len(personnes) + 1}",
                    "role": cle,
                    "cout_charge_an": couts[cle],
                    "heures_an": profil.heures_an,
                    "est_personne_cle": True,
                }
            )
        for libelle, part, processus, type_tache, frequence in profil.taches[cle]:
            p = profil.profils[type_tache]
            taches.append(
                {
                    "cle": libelle,
                    "libelle": libelle,
                    "processus": processus,
                    "role": cle,
                    "compte": "641",
                    "frequence_an": frequence,
                    "duree_min": round(part * r.effectif * profil.heures_an * 60 / frequence, 1),
                    "notes_automatisabilite": dict(zip(Notes.model_fields, p.notes, strict=True)),
                    **p.model_dump(exclude={"notes"}),
                }
            )
            qui = {"personne": cle} if r.cle else {"role": cle, "effectif_concerne": r.effectif}
            affectations.append({"tache": libelle, "part_temps": part, **qui})
            liens += [
                {"tache": libelle, "outil": o} for o in profil.outils_par_processus[processus]
            ]
    return {
        "entreprise": profil.entreprise,
        "unite": [
            {"cle": c, "nom": nom, **({"parent": parent} if parent else {})}
            for c, (nom, parent) in profil.unites.items()
        ],
        "role": roles,
        "personne": personnes,
        "capacite": [
            {"cle": c, "nom": nom, "niveau": 2, "classe": classe}
            for c, (nom, classe) in profil.capacites.items()
        ],
        "processus": [
            {"cle": c, "nom": nom, "code_apqc": code, "est_ecrit": ecrit, "capacite": capacite}
            for c, (nom, code, ecrit, capacite) in profil.processus.items()
        ],
        "compte": [
            {
                "cle": numero,
                "numero_pcg": numero,
                "libelle": libelles[numero],
                "montant": montant,
                "exercice": profil.exercice,
            }
            for numero, montant in comptes.items()
        ],
        "tache": taches,
        "affectation": affectations,
        "outil": [
            {"cle": c, "nom": nom, "type": type_outil, "a_une_api": api}
            for c, (nom, type_outil, api) in profil.outils.items()
        ],
        "jeu_de_donnees": [
            {
                "cle": c,
                "nom": nom,
                "outil": outil,
                "profondeur_annees": annees,
                "structure": structure,
                "fraicheur": fraicheur,
                "droits": droits,
            }
            for c, (nom, outil, annees, structure, fraicheur, droits) in (
                profil.jeux_de_donnees.items()
            )
        ],
        "tache_outil": liens,
    }
