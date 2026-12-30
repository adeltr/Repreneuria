"""Jeux d'évaluation des agents : mêmes cas pour les tests et pour un vrai modèle."""

import json
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.execution.agents.base import Resultat, Travail
from repreneuria.execution.agents.bibliotheque import CLASSES
from repreneuria.sops.schema import Etape, FicheAgent


class Cas(Modele):
    nom: str
    donnees: dict[str, Any]
    reference: dict[str, Any] | None = None
    reponse: dict[str, Any] | None = None
    attendu: dict[str, Any] = Field(default_factory=dict)
    contient: tuple[str, ...] = ()
    signale: str | None = None
    controle: bool = False  # éprouve un garde-fou : n'a de sens qu'avec le modèle simulé


class Jeu(Modele):
    sortie: dict[str, str]
    consigne: str
    cas: tuple[Cas, ...]


def lire_jeu(fichier: Path) -> Jeu:
    return Jeu.model_validate(yaml.safe_load(fichier.read_text("utf-8")))


def client_simule(type_agent: str, cas: Cas) -> ClientModele:
    reponses = [json.dumps(cas.reponse)] * 6 if cas.reponse is not None else []
    transport = TransportFactice({f"agent_{type_agent}": reponses})
    return ClientModele(transport, "factice", lambda _: None)


def jouer(type_agent: str, jeu: Jeu, cas: Cas, client: ClientModele) -> Resultat:
    etape = Etape(
        id="essai",
        type="agent",
        agent="essai",
        type_agent=type_agent,
        consigne=jeu.consigne,
        sortie=jeu.sortie,
        autonomie=1,
    )
    fiche = FicheAgent(
        agent="essai",
        type=type_agent,
        service="essai",
        mission=jeu.consigne,
        fiche_source="aucune",
        peut=("lire le dossier",),
        ne_peut_pas=("inventer un chiffre",),
        escalade=("au moindre doute",),
        autonomie_max=1,
    )
    travail = Travail(
        etape=etape,
        fiche=fiche,
        donnees=cas.donnees,
        reference=cas.reference,
        entreprise="negoce-exemple-sas",
        aujourd_hui=date(2026, 1, 1),
    )
    return CLASSES[type_agent](client).executer(travail)


def ecarts(cas: Cas, r: Resultat) -> list[str]:
    """Ce qui diffère de la bonne réponse. Vide : le cas est réussi."""
    sortie = {k: v.isoformat() if isinstance(v, date) else v for k, v in r.sortie.items()}
    trouves = [
        f"{c} : {sortie.get(c)!r} au lieu de {v!r}"
        for c, v in cas.attendu.items()
        if sortie.get(c) != v
    ]
    texte = " ".join(str(v) for v in sortie.values())
    trouves += [f"« {m} » manque" for m in cas.contient if m not in texte]
    signalements = " ; ".join(r.signalements)
    if cas.signale and cas.signale not in signalements:
        trouves.append(f"« {cas.signale} » non signalé : {signalements!r}")
    if not cas.signale and r.signalements and not cas.attendu.get("champs_manquants"):
        trouves.append(f"signalé à tort : {signalements}")
    return trouves
