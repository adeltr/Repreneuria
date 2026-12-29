"""Profil d'une entreprise synthétique, tel qu'écrit dans `profil.yaml`."""

from pathlib import Path
from typing import Any, Self

import yaml
from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele


class Volumes(Modele):
    commandes: int
    devis: int
    clients: int
    articles: int
    fournisseurs: int


class ProfilTache(Modele):
    notes: tuple[float, float, float, float, float, float]
    entrees: str
    regles: str
    nature: str
    tolerance_erreur: str
    donnees_disponibles: str


class RoleProfil(Modele):
    intitule: str
    unite: str
    superieur: str | None
    effectif: int = Field(gt=0)
    cout: float = Field(gt=0)
    rome: str
    onet: str
    cle: bool = False

    @model_validator(mode="after")
    def _cle_unique(self) -> Self:
        if self.cle and self.effectif != 1:
            raise ValueError(f"{self.intitule} : une personne clé occupe seule son rôle")
        return self


TacheProfil = tuple[str, float, str, str, int]


class Profil(Modele):
    graine: int
    exercice: int
    heures_an: int
    entreprise: dict[str, Any]
    volumes: Volumes
    poids_premiers_clients: tuple[float, ...]
    delai_reglement_moyen: float
    delai_reponse_devis_jours: float
    taux_transformation: float
    unites: dict[str, tuple[str, str | None]]
    profils: dict[str, ProfilTache]
    processus: dict[str, tuple[str, str, bool, str]]
    capacites: dict[str, tuple[str, str]]
    roles: dict[str, RoleProfil]
    taches: dict[str, tuple[TacheProfil, ...]]
    outils: dict[str, tuple[str, str, bool]]
    outils_par_processus: dict[str, tuple[str, ...]]
    jeux_de_donnees: dict[str, tuple[str, str, float, str, str, str]]
    ancien_organigramme: dict[str, str]
    date_organigramme: str
    entretiens: dict[str, int]
    fiches_de_poste: tuple[str, ...]
    noms: tuple[str, ...]

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if set(self.taches) != set(self.roles):
            raise ValueError("Chaque rôle a ses tâches, et seulement les rôles connus")
        for role, taches in self.taches.items():
            if abs(sum(t[1] for t in taches) - 1) > 1e-9:
                raise ValueError(f"{role} : la répartition du temps ne fait pas 100 %")
        libelles = [t[0] for taches in self.taches.values() for t in taches]
        if len(libelles) != len(set(libelles)):
            raise ValueError("Deux tâches portent le même libellé")
        if sum(r.effectif for r in self.roles.values()) != self.entreprise["effectif"]:
            raise ValueError("L'effectif des rôles ne fait pas celui de l'entreprise")
        if len(self.noms) < sum(self.entretiens.values()) or not set(self.entretiens) <= set(
            self.roles
        ):
            raise ValueError("Entretiens : rôle inconnu ou noms insuffisants")
        return self


def lire_profil(chemin: Path) -> Profil:
    return Profil.model_validate(yaml.safe_load(chemin.read_text("utf-8")))
