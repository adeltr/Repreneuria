"""Masquage des noms de personnes, avant tout appel à un modèle.

Des règles locales trouvent les noms, un annuaire leur donne un pseudonyme stable. Un détecteur
local peut les compléter (`detecteur.py`) ; rien ne sort de la machine.
Dans le doute, on masque : perdre un mot vaut mieux que livrer un nom.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

from repreneuria.apres_rachat.ingestion.detecteur import DetecteurDeNoms
from repreneuria.apres_rachat.textes import normaliser

PRENOMS = frozenset((Path(__file__).parents[1] / "prenoms.txt").read_text("utf-8").split())
INCONNU = "[personne]"
_MAJ = "A-ZÀÂÄÇÉÈÊËÎÏÔÖÙÛÜŸŒ"
_NOM = rf"(?:(?:de|du|des|le|la|van|von|el|ben|d')[ ]?)?[{_MAJ}][\w'’\-]+"
_PRENOM = rf"[{_MAJ}][\w'’]+(?:-[{_MAJ}]?[\w'’]+)?"
_SUITE = re.compile(rf"\b{_PRENOM}(?:[ \t]+{_NOM}){{1,3}}")
_CIVILITE = re.compile(
    rf"\b(?:M\.|MM\.|Mr\.?|Mme|Mmes|Mlle|Madame|Monsieur|Me|Dr)[ \t]+((?:{_NOM})(?:[ \t]+{_NOM})?)"
)
_PRESENTATION = re.compile(rf"(?i:je suis|je m'appelle|moi c'est)[ \t]+((?:{_NOM}[ \t]+)+{_NOM})")
_CHAMPS = re.compile(
    r"^(?:De|À|A|Cc|From|To|Signé|Rédigé par|Auteur|Présents?|Absents?)[ \t]*:[ \t]*(.+)$", re.M
)
_NOM_COMPLET = re.compile(rf"{_NOM}(?:[ \t]+{_NOM})+")
_MOT = re.compile(r"[\w'’\-]*\w")
_COURRIEL = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
_TELEPHONE = re.compile(r"(?<!\d)(?:\+33[ .]?|0)[1-9](?:[ .\-]?\d{2}){4}(?!\d)")
_SECU = re.compile(r"(?<!\d)[12] ?\d{2} ?\d{2} ?\d[\dAB] ?\d{3} ?\d{3}(?: ?\d{2})?(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
# Mots en capitale qui précèdent un nom sans en faire partie
_CIVILITES = frozenset(
    [
        "m",
        "mm",
        "mr",
        "mme",
        "mmes",
        "mlle",
        "madame",
        "monsieur",
        "bonjour",
        "bonsoir",
        "salut",
        "cher",
        "chere",
        "merci",
        "cordialement",
    ]
)
_PARTICULES = frozenset(["de", "du", "des", "d", "la", "le", "les", "a", "chez", "par"])
# Mots d'organisation : « Direction Commerciale » n'est pas un nom de personne.
_COMMUNS = frozenset(
    [
        "achats",
        "administration",
        "agence",
        "assistanat",
        "atelier",
        "bureau",
        "chef",
        "client",
        "clients",
        "comite",
        "commerce",
        "commercial",
        "commerciale",
        "comptable",
        "conseil",
        "controle",
        "depot",
        "directeur",
        "direction",
        "directrice",
        "equipe",
        "entreprise",
        "finance",
        "financiere",
        "fournisseur",
        "general",
        "generale",
        "gestionnaire",
        "groupe",
        "informatique",
        "logistique",
        "logiciel",
        "magasin",
        "marketing",
        "production",
        "responsable",
        "ressources",
        "sa",
        "sarl",
        "sas",
        "service",
        "site",
        "societe",
        "standard",
        "ventes",
    ]
)


def _cle(mot: str) -> str:
    return normaliser(mot).strip("'.-")


class Annuaire(Protocol):
    """Donne à chaque nom un pseudonyme stable."""

    @property
    def connus(self) -> tuple[str, ...]: ...

    def pour(self, nom: str) -> str: ...


class Masque:
    """`apprendre` d'abord tous les textes, `masquer` ensuite : un prénom seul se résout alors."""

    def __init__(
        self,
        annuaire: Annuaire,
        detecteur: DetecteurDeNoms | None = None,
        connus: Iterable[str] = (),
    ) -> None:
        """`connus` : intitulés de rôle et logiciels, que le détecteur ne doit pas masquer."""
        self._proteges = {_cle(m) for x in connus for m in x.split()}
        self._pseudonyme = annuaire.pour
        self._detecteur = detecteur
        self._par_mot: dict[str, set[str]] = defaultdict(set)
        for nom in annuaire.connus:
            self._retenir(nom)

    def apprendre(self, texte: str) -> None:
        for motif in (_CIVILITE, _PRESENTATION):
            for trouve in motif.finditer(texte):
                self._retenir(trouve[1])
        for champ in _CHAMPS.finditer(texte):
            for trouve in _NOM_COMPLET.finditer(champ[1]):
                self._retenir(trouve[0])
        for trouve in _SUITE.finditer(texte):
            mots = trouve[0].split()
            rangs = [i for i, m in enumerate(mots) if any(p in PRENOMS for p in _cle(m).split("-"))]
            if rangs:
                # « Bonjour Solène Marquant » commence au prénom ; « MARQUANT Solène », au nom.
                debut = 0 if rangs[0] == len(mots) - 1 else rangs[0]
                self._retenir(" ".join(mots[debut:]))
        if self._detecteur is not None:
            for nom in self._detecteur.noms(texte):
                self._retenir_du_detecteur(nom)

    def _retenir_du_detecteur(self, nom: str) -> None:
        mots = [m for m in nom.split() if _cle(m) not in _PARTICULES]
        # « Préparateur », « C0001 » : un métier ou un code, pas une personne.
        if any(_cle(m) in self._proteges or any(x.isdigit() for x in m) for m in mots):
            return
        self._retenir(" ".join(mots))

    def _retenir(self, nom: str) -> None:
        mots = [m for m in nom.split() if _cle(m) not in _CIVILITES]
        cles = [_cle(m) for m in mots if len(_cle(m)) > 1]
        if not cles or any(c in _COMMUNS for c in cles):
            return
        if len(cles) == 1:
            # « Mme Verdenac » : le même pseudonyme que « Pauline Verdenac », si elle est connue.
            if not self._par_mot[cles[0]]:
                self._par_mot[cles[0]].add(self._pseudonyme(mots[0]))
            return
        pseudonyme = self._pseudonyme(" ".join(mots))
        for cle in cles:
            self._par_mot[cle].add(pseudonyme)

    def masquer(self, texte: str) -> str:
        for motif, remplacement in (
            (_COURRIEL, "[courriel]"),
            (_TELEPHONE, "[téléphone]"),
            (_IBAN, "[compte bancaire]"),
            (_SECU, "[numéro personnel]"),
        ):
            texte = motif.sub(remplacement, texte)
        texte = _MOT.sub(self._remplacer, texte)
        # « Pauline Verdenac » a donné deux fois le même pseudonyme.
        return re.sub(r"(P-\d+)(?:[ \t]+(?:\1|\[personne\]))+", r"\1", texte)

    def _remplacer(self, trouve: re.Match[str]) -> str:
        mot = trouve[0]
        prefixe, reste = "", mot
        if elision := re.match(r"(?i:[dlnsj]|qu)['’]", mot):
            prefixe, reste = elision[0], mot[elision.end() :]
        if not reste[:1].isupper():
            return mot
        cle = _cle(reste)
        pseudonymes = self._par_mot.get(cle, set())
        if len(pseudonymes) == 1:
            return prefixe + next(iter(pseudonymes))
        # Deux personnes possibles, ou un prénom jamais vu avec son nom.
        if pseudonymes or cle in PRENOMS:
            return prefixe + INCONNU
        return mot


class AnnuaireEphemere:
    """Pseudonymes en mémoire, pour l'entreprise de test : ses noms sont inventés."""

    def __init__(self) -> None:
        self._noms: dict[str, str] = {}

    @property
    def connus(self) -> tuple[str, ...]:
        return tuple(self._noms)

    def pour(self, nom: str) -> str:
        cle = " ".join(sorted(normaliser(nom).split()))
        return self._noms.setdefault(cle, f"P-{len(self._noms) + 1}")
