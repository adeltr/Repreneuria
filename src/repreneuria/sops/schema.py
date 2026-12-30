"""Format neutre d'une SOP et d'une fiche d'agent. Aucune référence à un moteur d'exécution."""

import re
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import ConfigDict, Field, StringConstraints

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.valeur.parametres import NomScenario

TypeAgent = Literal[
    "extracteur",
    "classeur",
    "rapprocheur",
    "redacteur",
    "analyste",
    "veilleur",
    "coordinateur",
    "verificateur",
]
Assemblage = Literal[
    "chaine-de-traitement",
    "tri-puis-orientation",
    "redaction-controlee",
    "veille-puis-declenchement",
    "suivi-de-dossier",
]
LevierDeValeur = Literal[
    "temps-de-traitement",
    "sous-traitance-evitee",
    "erreurs-et-reprises",
    "penalites-et-escomptes",
    "encaissement-plus-rapide",
    "stock-ajuste",
    "delai-de-reponse",
    "couverture-complete",
    "croissance-sans-embauche",
    "moindre-dependance",
]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)]
NomDeChamp = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=60)]
RefRole = Annotated[str, StringConstraints(pattern=r"^role:[a-z0-9-]+$")]
Niveau = Annotated[int, Field(ge=0, le=3)]
TYPES_SIMPLES = ("str", "int", "float", "bool", "date")
# Actions qui engagent l'entreprise ou touchent quelqu'un du dehors
ACTIONS_EXTERIEURES = frozenset({"envoyer", "payer", "commander", "publier", "appeler"})

# Autonomie qu'un type d'agent ne dépasse jamais (docs/references/agents.md, section 1)
AUTONOMIE_MAXIMALE: dict[str, int] = {
    "extracteur": 3,
    "classeur": 3,
    "rapprocheur": 3,
    "redacteur": 2,
    "analyste": 3,
    "veilleur": 3,
    "coordinateur": 2,
    "verificateur": 3,
}


def slug(texte: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normaliser(texte)).strip("-")[:80].strip("-")


class Declencheur(Modele):
    type: Literal["planifie", "evenement", "manuel"]
    frequence: TexteNonVide | None = None
    evenement: TexteNonVide | None = None


class Entree(Modele):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    nom: NomDeChamp
    source: Annotated[str, StringConstraints(pattern=r"^(outil|sop|evenement):[a-z0-9-]+$")]
    champs: dict[NomDeChamp, str] = Field(alias="schema", min_length=1)


class Validation(Modele):
    par: RefRole
    delai_max: Annotated[str, StringConstraints(pattern=r"^\d+(h|j)$")]


class Etape(Modele):
    """Une étape dont la condition porte sur un champ d'une étape sautée est sautée aussi."""

    id: Slug
    type: Literal["agent", "regle", "humain", "outil"]
    tache: TexteNonVide | None = None  # tâche de l'ontologie dont elle vient
    # agent
    agent: Slug | None = None
    type_agent: TypeAgent | None = None
    consigne: TexteNonVide | None = None
    entree: NomDeChamp | None = None
    sortie: dict[NomDeChamp, str] = Field(default_factory=dict)
    autonomie: Niveau | None = None
    justification_autonomie: TexteNonVide | None = None  # mesure exigée au niveau 3
    exterieur: bool = False  # ce qu'elle produit est destiné à quelqu'un du dehors
    validation: Validation | None = None
    # humain
    role: RefRole | None = None
    # outil
    outil: Slug | None = None
    action: Slug | None = None
    interface: Literal["api", "fichier", "ecran"] | None = None
    condition: TexteNonVide | None = None

    @property
    def agit_dehors(self) -> bool:
        return self.type == "outil" and (self.exterieur or self.action in ACTIONS_EXTERIEURES)


class Escalade(Modele):
    si: TexteNonVide
    vers: RefRole
    motif: TexteNonVide


class MesureSop(Modele):
    nom: NomDeChamp
    depart: float | None = None  # valeur lue dans les systèmes avant la mise en service
    cible: float | None = None  # None : à fixer par le responsable


class Volumes(Modele):
    executions_an: int = Field(ge=0)
    origine: TexteNonVide
    cout_modeles_an_eur: int = Field(ge=0)
    temps_libere_an_h: int = Field(ge=0)
    validation_an_h: int = Field(ge=0)  # au niveau d'autonomie de départ


class ValeurPrevue(Modele):
    taches: tuple[str, ...] = Field(min_length=1)
    gain_net_an_eur: dict[NomScenario, int]
    leviers_du_moteur: tuple[str, ...] = ()


class Sop(Modele):
    sop: Slug
    version: int = Field(ge=1)
    entreprise: Slug
    processus: TexteNonVide
    capacite: Slug
    differenciante: bool = False
    responsable: RefRole | None = None  # exigé par la validation, avec un message clair
    assemblage: Assemblage
    leviers: tuple[LevierDeValeur, ...] = Field(min_length=1)
    declencheur: Declencheur
    entrees: tuple[Entree, ...] = Field(min_length=1)
    etapes: tuple[Etape, ...] = Field(min_length=1)
    escalades: tuple[Escalade, ...] = ()
    outils_autorises: tuple[Slug, ...]
    donnees_interdites: tuple[Slug, ...] = ()
    mesures: tuple[MesureSop, ...] = Field(min_length=1)
    volumes: Volumes | None = None
    valeur_prevue: ValeurPrevue


class FicheAgent(Modele):
    agent: Slug
    type: TypeAgent
    service: Slug
    mission: TexteNonVide
    fiche_source: TexteNonVide  # fichier d'Agency Agents, ou « aucune »
    peut: tuple[TexteNonVide, ...] = Field(min_length=1)
    ne_peut_pas: tuple[TexteNonVide, ...] = Field(min_length=1)
    ton: TexteNonVide | None = None
    escalade: tuple[TexteNonVide, ...] = Field(min_length=1)
    autonomie_max: Niveau
    modele: Literal["petit", "llm"] = "llm"
    verificateur: Slug = "aucun"


class _Ecrivain(yaml.SafeDumper):
    """YAML lisible : clés dans l'ordre du schéma, textes longs repliés."""


def _texte(ecrivain: yaml.SafeDumper, valeur: str) -> yaml.ScalarNode:
    style = ">" if len(valeur) > 70 else None
    return ecrivain.represent_scalar("tag:yaml.org,2002:str", valeur, style=style)


_Ecrivain.add_representer(str, _texte)


def _sans_vide(objet: Any) -> Any:
    if isinstance(objet, dict):
        # `0` se garde : une autonomie ou un gain nul est une information.
        return {
            k: _sans_vide(v)
            for k, v in objet.items()
            if v is not None and v is not False and v not in ({}, [])
        }
    return [_sans_vide(x) for x in objet] if isinstance(objet, list) else objet


def ecrire_yaml(objet: Modele) -> str:
    contenu = _sans_vide(objet.model_dump(mode="json", by_alias=True))
    return yaml.dump(contenu, Dumper=_Ecrivain, allow_unicode=True, sort_keys=False, width=96)


def lire_sop(source: str | Path) -> Sop:
    texte = source.read_text("utf-8") if isinstance(source, Path) else source
    contenu = yaml.safe_load(texte)
    if not isinstance(contenu, dict):
        raise ValueError("Le fichier ne contient pas une SOP")
    return Sop.model_validate(contenu)


def lire_fiche(source: str | Path) -> FicheAgent:
    texte = source.read_text("utf-8") if isinstance(source, Path) else source
    return FicheAgent.model_validate(yaml.safe_load(texte))
