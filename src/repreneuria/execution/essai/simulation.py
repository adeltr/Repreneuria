"""Modèle et valideur simulés. Ils éprouvent la mécanique ; ils ne prouvent aucune valeur."""

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from repreneuria.coeur.modeles.client import Message, Reponse
from repreneuria.execution.agents.bibliotheque import DEBUT, FIN
from repreneuria.execution.essai.pieces import Dossier
from repreneuria.execution.moteur.connecteurs import ConnecteurSimule
from repreneuria.execution.moteur.lanceur import Atelier
from repreneuria.execution.tables import DemandeValidation, Execution
from repreneuria.execution.validation.service import decider, ouvertes
from repreneuria.sops.validation import choix_de

AUTEUR = "valideur simulé"
# Minutes simulées par décision : lire et accepter, corriger, traiter une exception
MINUTES = {"accepter": 0.5, "corriger": 3.0, "exception": 6.0}


def tirage(*cles: object) -> float:
    """Entre 0 et 1, stable : deux passages donnent la même simulation."""
    empreinte = hashlib.sha256(":".join(map(str, cles)).encode()).digest()
    return int.from_bytes(empreinte[:4]) / 2**32


class ModeleSimule:
    """Répond d'après la bonne réponse, avec un taux d'erreur réglable."""

    def __init__(self, dossiers: Mapping[str, Dossier], taux_erreur: float) -> None:
        self._par_texte = {
            str(d.piece.get("document") or d.piece.get("texte")).strip(): d
            for d in dossiers.values()
        }
        self._taux = taux_erreur
        self.appels = 0

    def _dossier(self, contenu: str) -> Dossier:
        contenu = contenu.removeprefix(DEBUT).removesuffix(FIN)
        if d := self._par_texte.get(contenu.strip()):
            return d
        for texte, d in self._par_texte.items():
            numero = str(d.verite.get("numero") or d.piece.get("numero") or "")
            if (numero and numero in contenu) or texte in contenu:
                return d
        raise KeyError("Dossier inconnu du modèle simulé")

    def envoyer(self, etape: str, messages: list[Message]) -> Reponse:
        self.appels += 1
        d = self._dossier(messages[1]["content"])
        schema = messages[0]["content"].split("conforme à ce schéma :\n", 1)[1]
        champs = json.loads(schema)["properties"]
        faute = tirage(d.cle, etape) < self._taux
        sortie = {c: self._valeur(c, forme, d, faute) for c, forme in champs.items()}
        return Reponse(texte=json.dumps(sortie), jetons_entree=600, jetons_sortie=80)

    @staticmethod
    def _valeur(champ: str, forme: Mapping[str, Any], d: Dossier, faute: bool) -> Any:
        if champ == "conforme":
            return True
        if champ in ("champs_manquants", "motif_refus", "motif_tri"):
            return ""
        juste = d.verite.get(champ) or None
        if faute and champ in ("tiers", "client"):
            return "Facture" if champ == "tiers" else "Bonjour"  # mot du texte, mauvais champ
        if faute and champ == "categorie":
            return next(c for c in forme["enum"] if c not in (juste, "incertain"))
        if faute and champ == "message":
            return "Bonjour, nous revenons vers vous. Cordialement."
        return juste if juste is not None or champ != "message" else "Bonjour."


def connecteurs(dossiers: Mapping[str, Dossier]) -> dict[str, ConnecteurSimule]:
    references = {
        str(d.reference["reference_numero"]): d.reference for d in dossiers.values() if d.reference
    }
    return {
        "erp": ConnecteurSimule({"reference": references}),
        "messagerie": ConnecteurSimule(),
        "crm": ConnecteurSimule(),
    }


def trancher(
    atelier: Atelier, session: Session, demande: DemandeValidation, dossiers: Mapping[str, Dossier]
) -> str:
    """Compare la proposition à la bonne réponse, comme le ferait un bon valideur."""
    execution = session.get(Execution, demande.execution_id)
    assert execution is not None
    verite = dossiers[execution.cle_dossier].verite
    proposee = {**demande.contexte, **demande.proposition}
    corrections = {}
    for champ, declare in demande.champs.items():
        attendu = verite.get(champ)
        if champ in ("message", "objet"):
            # Un texte se juge sur le fond : celui du dossier, ou rien à redire.
            if attendu and not proposee.get(champ):
                corrections[champ] = attendu
        elif attendu is not None and proposee.get(champ) != attendu:
            corrections[champ] = attendu
        elif demande.genre == "humain" and proposee.get(champ) in (None, ""):
            corrections[champ] = attendu or next(iter(choix_de(declare)), "vu")
    action = "corriger" if corrections else "accepter"
    exception = demande.genre in ("escalade", "humain")
    decider(
        atelier,
        session,
        demande.id,
        AUTEUR,
        action,  # type: ignore[arg-type]
        corrections,
        minutes=MINUTES["exception" if exception else action],
    )
    return action


def vider_la_file(
    atelier: Atelier, session: Session, dossiers: Mapping[str, Dossier], sop: str | None = None
) -> int:
    """Tranche toutes les demandes, y compris celles qu'une décision fait naître."""
    faites = 0
    while demandes := [
        d for d in ouvertes(session, atelier.entreprise_id) if sop is None or d.sop == sop
    ]:
        for d in demandes:
            trancher(atelier, session, d, dossiers)
            session.commit()
            faites += 1
    return faites
