"""Ce que tout agent a en commun : données filtrées, sortie typée, signalements."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, WithJsonSchema, create_model

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.modeles.client import ClientModele, ErreurModele
from repreneuria.sops.schema import Etape, FicheAgent
from repreneuria.sops.validation import choix_de

MOIS = (
    "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre",
    "octobre", "novembre", "decembre",
)  # fmt: skip


def _date_francaise(valeur: Any) -> Any:
    """« 03/02/2024 » ou « 3 février 2024 » : le modèle recopie, le code convertit."""
    if not isinstance(valeur, str):
        return valeur
    if m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", valeur.strip()):
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    m = re.fullmatch(r"(\d{1,2})(?:er)? ([a-z]+) (\d{4})", normaliser(valeur))
    if m and m[2] in MOIS:
        return f"{m[3]}-{MOIS.index(m[2]) + 1:02d}-{int(m[1]):02d}"
    return valeur


def _nombre_francais(valeur: Any) -> Any:
    if isinstance(valeur, str):
        return re.sub(r"[\s\u202f\u00a0€]", "", valeur).replace(",", ".")
    return valeur


_TYPES: Mapping[str, Any] = {
    "str": str,
    "int": int,
    "float": Annotated[float, BeforeValidator(_nombre_francais)],
    "bool": bool,
    # Un format imposé ferait réordonner les chiffres au modèle : « 21/08/2024 » → « 2108-12-20 »
    "date": Annotated[date, BeforeValidator(_date_francaise), WithJsonSchema({"type": "string"})],
}
_FORMATS: Mapping[str, str] = {
    "str": "texte",
    "int": "nombre entier",
    "float": "nombre",
    "bool": "true ou false",
    "date": "date, recopiée telle quelle",
}
# Ce que recouvre chaque famille de `donnees_interdites`, dans les noms de champ et les textes
_INTERDITS_CHAMP: Mapping[str, str] = {
    "salaires": r"salaire|remuneration|paie",
    "donnees-personnelles-salaries": r"salarie|naissance|securite_sociale|domicile",
    "coordonnees-bancaires": r"iban|bic|\brib\b|compte_bancaire",
}
_INTERDITS_TEXTE: Mapping[str, str] = {
    "coordonnees-bancaires": r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b",
    "donnees-personnelles-salaries": (
        r"(?<!\d)[12] ?\d{2} ?\d{2} ?\d[\dAB] ?\d{3} ?\d{3}(?: ?\d{2})?(?!\d)"
    ),
}
_NOMBRE = re.compile(r"\d(?:[\d\s\u202f\u00a0]*\d)?(?:[.,]\d+)?")
NomAgent = Literal["petit", "llm"]


@dataclass
class Resultat:
    sortie: dict[str, Any]
    # Une raison de demander un humain, quel que soit le niveau d'autonomie
    signalements: list[str] = field(default_factory=list)
    confiances: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Travail:
    """Ce que reçoit un agent. Rien d'autre ne lui est accessible."""

    etape: Etape
    fiche: FicheAgent
    donnees: Mapping[str, Any]
    reference: Mapping[str, Any] | None = None
    corrections: tuple[str, ...] = ()  # mémoire : ce que des humains ont déjà corrigé
    entreprise: str = ""  # celle qui exécute : un modèle la prend parfois pour l'autre partie
    aujourd_hui: date = field(default_factory=date.today)


def filtrer(donnees: Mapping[str, Any], interdites: tuple[str, ...]) -> dict[str, Any]:
    """Retire champs et passages interdits avant tout appel à un modèle."""
    motifs = [_INTERDITS_CHAMP[i] for i in interdites if i in _INTERDITS_CHAMP]
    textes = [_INTERDITS_TEXTE[i] for i in interdites if i in _INTERDITS_TEXTE]
    gardees: dict[str, Any] = {}
    for champ, valeur in donnees.items():
        if any(re.search(m, normaliser(champ)) for m in motifs):
            continue
        if isinstance(valeur, str):
            for t in textes:
                valeur = re.sub(t, "[masqué]", valeur)
        gardees[champ] = valeur
    return gardees


def nombres(texte: str) -> set[str]:
    """Écriture canonique de chaque nombre : « 1 250,50 » et « 1250.5 » se confondent."""
    trouves = set()
    for brut in _NOMBRE.findall(texte):
        propre = re.sub(r"[\s\u202f\u00a0]", "", brut).replace(",", ".")
        entier, _, decimales = propre.partition(".")
        decimales = decimales.rstrip("0")
        trouves.add((entier.lstrip("0") or "0") + (f".{decimales}" if decimales else ""))
    return trouves


def nombres_connus(donnees: Mapping[str, Any]) -> set[str]:
    connus: set[str] = set()
    for valeur in donnees.values():
        if isinstance(valeur, bool) or valeur is None:
            continue
        connus |= nombres(f"{valeur:.2f}" if isinstance(valeur, float) else str(valeur))
        if isinstance(valeur, date) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(valeur)):
            annee, mois, jour = str(valeur)[:10].split("-")
            connus |= {annee, mois.lstrip("0"), jour.lstrip("0")}
    return connus


def modele_de_sortie(etape: Etape, facultatif: bool = False) -> type[BaseModel]:
    """Schéma Pydantic tiré de `sortie`. Un champ en trop est ignoré, jamais transmis.

    `facultatif` : un champ peut valoir null, mais doit être écrit. Un petit modèle rend
    sinon un objet vide, qui serait accepté.
    """
    champs: dict[str, Any] = {}
    for nom, declare in etape.sortie.items():
        if facultatif and nom == "champs_manquants":
            continue  # calculé par le code
        choix = choix_de(declare)
        genre: Any = Literal[tuple(choix)] if choix else _TYPES[declare]
        champs[nom] = (genre | None if facultatif and not choix else genre, ...)
    fabriquer: Any = create_model
    modele: type[BaseModel] = fabriquer("Sortie", __config__=ConfigDict(extra="ignore"), **champs)
    return modele


def _champs_a_rendre(etape: Etape, facultatif: bool) -> str:
    """Montre la forme de la réponse : devant un schéma seul, un petit modèle rend « {} »."""
    champs = [
        f'"{nom}": <{" ou ".join(choix_de(d)) or _FORMATS[d]}>'
        for nom, d in etape.sortie.items()
        if not (facultatif and nom == "champs_manquants")
    ]
    absent = (
        " Mets null pour une valeur que le document ne donne pas : ne la remplace jamais par une "
        "autre."
        if facultatif
        else ""
    )
    return f"Réponds exactement sous cette forme : {{{', '.join(champs)}}}.{absent}"


class Agent:
    """Un type d'agent. Les sous-classes imposent leurs contrôles par construction."""

    TYPE: ClassVar[str]

    def __init__(self, client: ClientModele | None) -> None:
        self._client = client

    def executer(self, travail: Travail) -> Resultat:
        raise NotImplementedError

    def _demander(
        self, travail: Travail, contenu: str, facultatif: bool = False, ajout: str = ""
    ) -> dict[str, Any]:
        if self._client is None:
            raise ErreurModele(f"Aucun modèle configuré pour l'étape {travail.etape.id}")
        fiche = travail.fiche
        consigne = "\n".join(
            [
                f"{fiche.mission}\n{travail.etape.consigne}",
                "Tu ne peux pas : " + " ; ".join(fiche.ne_peut_pas) + ".",
                *([f"Ton : {fiche.ton}."] if fiche.ton else []),
                *(
                    ["Corrections déjà reçues : " + " ; ".join(travail.corrections) + "."]
                    if travail.corrections
                    else []
                ),
                *([ajout] if ajout else []),
                _champs_a_rendre(travail.etape, facultatif),
            ]
        )
        reponse = self._client.appel_type(
            modele_de_sortie(travail.etape, facultatif),
            consigne,
            contenu,
            etape=f"agent_{self.TYPE}",
        )
        return reponse.model_dump()
