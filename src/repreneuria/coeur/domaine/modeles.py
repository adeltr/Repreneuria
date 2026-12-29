"""Modèles du domaine : métriques, causes, leviers et scénarios."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from repreneuria.coeur.domaine.types import (
    Effort,
    Operateur,
    Origine,
    Severite,
    StatutLevier,
    TypeDelta,
    TypeNoeud,
    Unite,
)

TexteNonVide = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Modele(BaseModel):
    """Objet immuable ; tout champ inconnu et tout nombre non fini sont refusés."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Entreprise(Modele):
    id: UUID
    nom: TexteNonVide
    secteur: str
    modele_affaires: str | None = None
    these: str | None = None


class Metrique(Modele):
    id: str
    entreprise_id: UUID
    code: TexteNonVide
    libelle: str
    unite: Unite
    formule: str | None = None
    valeur: float | None = None
    valeur_reference: float | None = None
    source_reference: str | None = None

    @property
    def est_calculee(self) -> bool:
        return self.formule is not None


class Noeud(Modele):
    id: str
    entreprise_id: UUID
    metrique_id: str | None = None
    libelle: TexteNonVide
    type_noeud: TypeNoeud


class Arete(Modele):
    id: str
    entreprise_id: UUID
    parent_id: str
    enfant_id: str
    operateur: Operateur


class CauseProposee(Modele):
    noeud_id: str
    description: TexteNonVide
    categorie: str
    severite: Severite
    preuve: str | None = None


class CauseRacine(CauseProposee):
    id: str
    source: Origine
    cree_le: date


class LevierPropose(Modele):
    """Ce qu'un modèle a le droit de proposer : aucun résultat, aucun statut."""

    noeud_id: str
    cause_id: str | None = None
    libelle: TexteNonVide
    mecanisme: TexteNonVide
    categorie: str
    code_metrique: str
    delta_attendu: float
    type_delta: TypeDelta
    delai_impact_jours: Annotated[int, Field(ge=0)]
    effort: Effort
    confiance: Annotated[float, Field(ge=0, le=1)]
    base_confiance: TexteNonVide


class Levier(LevierPropose):
    id: str
    source: Origine
    statut: StatutLevier


class LevierDeScenario(Modele):
    levier_id: str
    delta: float
    type_delta: TypeDelta


class Hypothese(Modele):
    """Valeur exogène posée par l'analyste, jamais par un modèle."""

    code_metrique: str
    valeur: float


class Scenario(Modele):
    id: str
    leviers: tuple[LevierDeScenario, ...] = ()
    hypotheses: tuple[Hypothese, ...] = ()


class ResultatDeScenario(Modele):
    scenario_id: str
    code_metrique: str
    valeur: float
    calcule_par: Literal["moteur"] = "moteur"
