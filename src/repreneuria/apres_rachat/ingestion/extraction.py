"""Extraction des faits d'un passage : le modèle propose, le code vérifie contre le texte.

Rien de ce que le modèle ajoute n'est gardé : un libellé, un outil, une durée ou une citation
absents du passage sont rejetés et comptés.
"""

import re
from collections.abc import Collection, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from repreneuria.apres_rachat.temps import minutes
from repreneuria.apres_rachat.textes import cite, normaliser, part_presente, plus_proche, radicaux
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele

ETAPE_DOCUMENT = "extraction_document"
ETAPE_ENTRETIEN = "extraction_entretien"
SEUIL_ROLE = 0.75
SEUIL_LIBELLE = 0.75
# Confiance de départ, selon la nature de la source. Elle monte quand des sources concordent.
CONFIANCE: dict[str, float] = {
    "procedures": 0.70,
    "entretiens": 0.70,
    "organisation": 0.60,
    "fiches_de_poste": 0.50,
}
CONFIANCE_AUTRE = 0.50


class _Reponse(BaseModel):
    """Réponse d'un modèle : un champ en trop est ignoré, pas une cause de relance."""

    model_config = ConfigDict(extra="ignore")


class TacheDite(_Reponse):
    tache: str = Field(description="verbe à l'infinitif et complément, mots du texte")
    role: str | None = Field(default=None, description="qui la fait")
    outils: list[str] = Field(default_factory=list, description="logiciels cités pour elle")
    frequence: str | None = Field(default=None, description="mots exacts du texte")
    part_du_temps: str | None = Field(default=None, description="mots exacts du texte")
    duree: str | None = Field(default=None, description="mots exacts du texte")


class RattachementDit(_Reponse):
    role: str
    superieur: str | None = None
    service: str | None = None


class ConstatDit(_Reponse):
    sujet: Literal["difficulte", "dependance_personne", "risque_contrat", "decision"]
    citation: str = Field(description="une phrase recopiée mot pour mot")


# Listes obligatoires, même vides : un petit modèle répond sinon « {} » sans avoir lu.
class FaitsDeDocument(_Reponse):
    taches: list[TacheDite]
    rattachements: list[RattachementDit]
    constats: list[ConstatDit]


class FaitsDEntretien(_Reponse):
    taches: list[TacheDite]
    difficultes: list[str] = Field(default_factory=list, description="phrases recopiées")
    seul_a_savoir_faire: bool = False
    phrase_seul_a_savoir: str | None = Field(default=None, description="phrase recopiée")


class Contexte(Modele):
    """Ce que l'on sait déjà : les noms à reprendre plutôt que d'en inventer d'autres."""

    roles: tuple[str, ...]
    outils: tuple[str, ...]


class Trouvaille(Modele):
    type: str
    contenu: dict[str, str | float | bool | list[str] | None]
    citation: str


CONSIGNE_DOCUMENT = """Tu lis un extrait de document interne d'une entreprise.
Relève seulement ce qui est écrit :
- taches : chaque tâche répétée qu'un rôle fait (missions d'une fiche, étapes d'une procédure).
  Reprends les mots du texte. Une étape numérotée est une tâche. Ne relève ni une décision, ni
  un événement, ni une obligation d'un contrat.
- rattachements : le service et le supérieur d'un rôle, s'ils sont écrits.
- constats : au plus quatre phrases, recopiées mot pour mot, qui disent une difficulté de
  fonctionnement (difficulte), un savoir tenu par une seule personne (dependance_personne),
  un risque dans un contrat (risque_contrat) ou une règle de décision (decision).
Une liste vide est une bonne réponse. N'invente rien. Ne calcule rien."""

CONSIGNE_ENTRETIEN = """Tu lis un entretien avec un salarié.
Relève seulement ce qu'il dit :
- taches : une entrée par tâche racontée, avec les mots exacts sur la fréquence et le temps
  passé, et les logiciels qu'il cite pour elle.
- difficultes : les phrases où il dit ce qui lui fait perdre du temps, recopiées.
- seul_a_savoir_faire : vrai seulement s'il dit être seul à savoir faire quelque chose.
N'invente rien. Ne calcule rien."""


def _contenu(passage: str, contexte: Contexte) -> str:
    return (
        f"Rôles connus : {', '.join(contexte.roles)}.\n"
        f"Logiciels habituels : {', '.join(contexte.outils)}.\n\nTexte :\n{passage}"
    )


def _outils(dits: Collection[str], passage: str, connus: Sequence[str]) -> tuple[list[str], int]:
    """Un logiciel doit être nommé dans le passage ; son nom connu est repris s'il existe."""
    gardes: list[str] = []
    rejets = 0
    for dit in dits:
        if not cite(dit, passage):
            rejets += 1
            continue
        nom = plus_proche(dit, list(connus), 0.75) or dit.strip()
        if nom not in gardes:
            gardes.append(nom)
    return gardes, rejets


def _phrase(libelle: str, passage: str) -> str:
    """La ligne du passage qui porte le mieux ce libellé."""
    lignes = [x.strip() for x in passage.splitlines() if x.strip()]
    return max(lignes, key=lambda x: part_presente(libelle, x))[:400]


def _libelle(texte: str) -> str:
    propre = re.sub(r"[*_`]", "", texte).strip(" .;:-")
    return propre[:1].upper() + propre[1:]


def _taches(
    dites: Sequence[TacheDite], passage: str, contexte: Contexte, role: str | None
) -> tuple[list[Trouvaille], int]:
    trouvailles: list[Trouvaille] = []
    vues: set[tuple[str, str | None]] = set()
    rejets = 0
    for dite in dites:
        libelle = _libelle(dite.tache)
        # Un mot seul (« Retaper ») ne décrit pas une tâche.
        if len(radicaux(libelle)) < 2 or part_presente(libelle, passage) < SEUIL_LIBELLE:
            rejets += 1
            continue
        qui = role or role_connu(dite.role, passage, contexte.roles)
        if (normaliser(libelle), qui) in vues:
            continue
        vues.add((normaliser(libelle), qui))
        outils, perdus = _outils(dite.outils, passage, contexte.outils)
        rejets += perdus
        mots: dict[str, str | None] = {}
        for champ in ("frequence", "part_du_temps", "duree"):
            dit = getattr(dite, champ)
            mots[champ] = dit if dit and cite(dit, passage) else None
            rejets += bool(dit) and mots[champ] is None
        citation = _phrase(libelle, passage)
        mots["duree"] = _duree(mots["duree"], citation)
        trouvailles.append(
            Trouvaille(
                type="tache",
                contenu={"libelle": libelle, "role": qui, "outils": list(outils), **mots},
                citation=citation,
            )
        )
        trouvailles += [
            Trouvaille(type="outil", contenu={"nom": o}, citation=_phrase(o, passage))
            for o in outils
        ]
    return trouvailles, rejets


_DUREE_ECRITE = re.compile(
    r"(?i)\b\d+ ?(?:min(?:utes?)?|mn|h(?:eures?)?)\b(?! ?(?:par|/) ?(?:jour|semaine|mois))[^.;,\n]*"
)


def _duree(dite: str | None, ligne: str) -> str | None:
    """Garde ce qui se lit comme une durée ; sinon, la cherche en chiffres dans la même ligne."""
    if dite and minutes(dite) is not None:
        return dite
    trouve = _DUREE_ECRITE.search(ligne)
    return trouve[0].strip() if trouve else None


def role_connu(dit: str | None, passage: str, roles: Sequence[str]) -> str | None:
    """Le rôle de la paie qui correspond ; à défaut, le nom dit. Il doit être dans le passage."""
    if not dit:
        return None
    proche = plus_proche(dit, list(roles), SEUIL_ROLE)
    if proche and part_presente(proche, passage) >= SEUIL_ROLE:
        return proche
    return _libelle(dit) if proche is None and cite(dit, passage) else None


_SERVICE = re.compile(r"(?im)\b(?:service|unité|département) ?: ?([^.;|\n]+)")
_SUPERIEUR = re.compile(
    r"(?im)\b(?:rattachement|rattachée? à|supérieure?(?: hiérarchique)?|responsable)"
    r" ?: ?([^.;|\n]+)"
)


def _rattachement_en_clair(passage: str, roles: Sequence[str]) -> list[RattachementDit]:
    """Une fiche de poste étiquette souvent service et supérieur : ces lignes se lisent sans
    modèle. Le rôle est celui du titre."""
    titre = next((x for x in passage.splitlines() if x.startswith("#")), "")
    role = plus_proche(re.split(r"\s[—–-]\s|: ", titre)[-1], list(roles), SEUIL_ROLE)
    service, superieur = _SERVICE.search(passage), _SUPERIEUR.search(passage)
    if role is None or not (service or superieur):
        return []
    return [
        RattachementDit(
            role=role,
            superieur=superieur[1].strip() if superieur else None,
            service=service[1].strip() if service else None,
        )
    ]


def extraire_document(
    client: ClientModele, passage: str, contexte: Contexte
) -> tuple[list[Trouvaille], int]:
    faits = client.appel_type(
        FaitsDeDocument, CONSIGNE_DOCUMENT, _contenu(passage, contexte), etape=ETAPE_DOCUMENT
    )
    trouvailles, rejets = _taches(faits.taches, passage, contexte, None)
    for r in [*faits.rattachements, *_rattachement_en_clair(passage, contexte.roles)]:
        role = role_connu(r.role, passage, contexte.roles)
        superieur = role_connu(r.superieur, passage, contexte.roles)
        service = r.service.strip() if r.service and cite(r.service, passage) else None
        if role is None or role == superieur or not (superieur or service):
            rejets += 1
            continue
        if any(
            t.type == "rattachement"
            and (t.contenu["role"], t.contenu["superieur"], t.contenu["service"])
            == (role, superieur, service)
            for t in trouvailles
        ):
            continue
        trouvailles.append(
            Trouvaille(
                type="rattachement",
                contenu={"role": role, "superieur": superieur, "service": service},
                citation=_phrase(service or superieur or role, passage),
            )
        )
    for constat in faits.constats:
        if not cite(constat.citation, passage) or len(constat.citation.split()) < 4:
            rejets += 1
            continue
        trouvailles.append(
            Trouvaille(
                type="constat", contenu={"sujet": constat.sujet}, citation=constat.citation.strip()
            )
        )
    return trouvailles, rejets


def extraire_entretien(
    client: ClientModele, passage: str, contexte: Contexte, role: str
) -> tuple[list[Trouvaille], int]:
    faits = client.appel_type(
        FaitsDEntretien, CONSIGNE_ENTRETIEN, _contenu(passage, contexte), etape=ETAPE_ENTRETIEN
    )
    trouvailles, rejets = _taches(faits.taches, passage, contexte, role)
    for phrase in faits.difficultes:
        if cite(phrase, passage):
            trouvailles.append(
                Trouvaille(
                    type="constat",
                    contenu={"sujet": "difficulte", "role": role},
                    citation=phrase.strip(),
                )
            )
        else:
            rejets += 1
    if faits.seul_a_savoir_faire:
        phrase = faits.phrase_seul_a_savoir or ""
        if cite(phrase, passage) and not normaliser(phrase).startswith("non"):
            trouvailles.append(
                Trouvaille(
                    type="constat",
                    contenu={"sujet": "dependance_personne", "role": role},
                    citation=phrase.strip(),
                )
            )
        else:
            rejets += 1
    return trouvailles, rejets


_BRANCHE = re.compile(r"^(\s*)[-*•]\s+(.+?)(?:\s*\((\d+)\))?\s*$")


def lire_arborescence(texte: str) -> list[Trouvaille]:
    """Un organigramme en liste emboîtée se lit sans modèle."""
    pile: list[tuple[int, str]] = []
    trouvailles = []
    for ligne in texte.splitlines():
        if not (trouve := _BRANCHE.match(ligne)):
            continue
        marge, role = len(trouve[1].expandtabs(4)), trouve[2].strip()
        while pile and pile[-1][0] >= marge:
            pile.pop()
        contenu: dict[str, str | float | bool | list[str] | None] = {
            "role": role,
            "superieur": pile[-1][1] if pile else None,
            "service": None,
            "effectif": float(trouve[3]) if trouve[3] else None,
        }
        trouvailles.append(Trouvaille(type="rattachement", contenu=contenu, citation=ligne.strip()))
        pile.append((marge, role))
    emboitees = sum(1 for t in trouvailles if t.contenu["superieur"])
    return trouvailles if emboitees >= 3 else []


def annee_du_document(texte: str) -> int | None:
    """« mis à jour en 2021-09 », « Rédigée en 2020 », « Version 1, 2017 », « — 18 mars 2024 »."""
    titre = next((x for x in texte.splitlines() if x.strip()), "")
    trouve = re.search(r"\b\d{1,2}(?:er)? \w+ ((?:19|20)\d{2})\b", titre) or re.search(
        r"(?i)(?:mise? à jour|rédigée?|version|date|établie?)[^\n]{0,30}?\b((?:19|20)\d{2})\b",
        texte,
    )
    return int(trouve[1]) if trouve else None
