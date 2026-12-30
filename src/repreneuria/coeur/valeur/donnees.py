"""Entrées du modèle de valeur : de simples objets, sans lien avec la base."""

from typing import Self
from uuid import UUID

from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.valeurs import VoieCapture
from repreneuria.coeur.valeur.parametres import Marche, Notes, Part, Positif


class RoleValeur(Modele):
    id: UUID
    intitule: str
    effectif: float = Field(gt=0)
    cout_charge_moyen_an: Positif | None = None
    heures_an: Positif | None = None


class PersonneValeur(Modele):
    id: UUID
    role_id: UUID
    pseudonyme: str
    cout_charge_an: Positif | None = None
    heures_an: Positif | None = None


class CompteValeur(Modele):
    numero: str
    montant: float


class AffectationValeur(Modele):
    tache_id: UUID
    part_temps: float = Field(gt=0, le=1)
    role_id: UUID | None = None
    effectif_concerne: float | None = None
    personne_id: UUID | None = None

    @model_validator(mode="after")
    def _role_ou_personne(self) -> Self:
        if (self.role_id is None) == (self.personne_id is None):
            raise ValueError("Une affectation porte sur un rôle ou sur une personne")
        if (self.role_id is None) != (self.effectif_concerne is None):
            raise ValueError("Un effectif accompagne un rôle, et lui seul")
        return self


class TacheValeur(Modele):
    id: UUID
    libelle: str
    compte: str | None = None
    processus: str | None = None
    est_differenciante: bool = False
    confiance: Part = 1
    frequence_an: Positif | None = None
    cout_externe_an: Positif | None = None
    notes: Notes | None = None
    voie_capture: VoieCapture = "confort"
    capture_confirmee: bool = False
    cout_modele_execution: Positif | None = None
    supervision_min_execution: Positif = 0
    cout_outils_an: Positif = 0
    risque: Part | None = None
    effort_jours: float | None = Field(default=None, gt=0)


class DonneesValeur(Modele):
    roles: tuple[RoleValeur, ...] = ()
    personnes: tuple[PersonneValeur, ...] = ()
    comptes: tuple[CompteValeur, ...] = ()
    taches: tuple[TacheValeur, ...] = ()
    affectations: tuple[AffectationValeur, ...] = ()
    contient_non_valides: bool = False
    marche: Marche = "france"
