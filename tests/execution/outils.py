"""Une entreprise et des SOPs écrites à la main, avec des agents scriptés."""

import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import yaml
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.coeur.modeles.client import Message, Reponse
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.execution.moteur.connecteurs import ConnecteurSimule
from repreneuria.execution.moteur.lanceur import Atelier
from repreneuria.execution.moteur.traducteur import Fabrique, fabrique_par_defaut
from repreneuria.sops.schema import FicheAgent, Sop, ecrire_yaml, lire_sop
from repreneuria.sops.tables import FicheAgentVersion, SopVersion

DOSSIER = Path(__file__).parent / "assemblages"


class Horloge:
    def __init__(self) -> None:
        self.heure = datetime(2026, 3, 2, 9, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.heure

    def avancer(self, **duree: int) -> None:
        self.heure += timedelta(**duree)


class Modele:
    """Rend, par type d'agent, ce que dit le test."""

    def __init__(self, **reponses: Mapping[str, Any] | Callable[[str], Mapping[str, Any]]) -> None:
        self._reponses = reponses
        self.recus: list[tuple[str, str]] = []

    def envoyer(self, etape: str, messages: list[Message]) -> Reponse:
        self.recus.append((etape, messages[1]["content"]))
        r = self._reponses[etape.removeprefix("agent_")]
        rendu = r(messages[1]["content"]) if callable(r) else r
        return Reponse(texte=json.dumps(rendu), jetons_entree=100, jetons_sortie=20)


class Consignes(Modele):
    """Garde aussi ce que chaque agent a reçu comme consigne."""

    def __init__(self, **reponses: Any) -> None:
        super().__init__(**reponses)
        self.consignes: list[str] = []

    def envoyer(self, etape: str, messages: list[Message]) -> Reponse:
        self.consignes.append(messages[0]["content"])
        return super().envoyer(etape, messages)


def sop(nom: str, **changements: Any) -> Sop:
    brut = yaml.safe_load((DOSSIER / f"{nom}.yaml").read_text("utf-8"))
    return lire_sop(yaml.safe_dump({**brut, **changements}, allow_unicode=True))


def installer(moteur: Engine, *sops: Sop) -> UUID:
    """Entreprise neuve, avec des SOPs déjà validées et leurs fiches."""
    with Session(moteur) as session:
        entreprise = Entreprise(nom=f"Essai {uuid4()}", secteur="distribution")
        session.add(entreprise)
        session.flush()
        for s in sops:
            session.add(
                SopVersion(
                    entreprise_id=entreprise.id,
                    nom=s.sop,
                    version=s.version,
                    contenu=ecrire_yaml(s),
                    statut="validee",
                    auteur="essai",
                )
            )
            for e in s.etapes:
                if e.type != "agent" or e.agent is None or e.type_agent is None:
                    continue
                fiche = FicheAgent(
                    agent=e.agent,
                    type=e.type_agent,
                    service="essai",
                    mission="Essayer",
                    fiche_source="aucune",
                    peut=("lire",),
                    ne_peut_pas=("payer",),
                    escalade=("au doute",),
                    autonomie_max=1,
                )
                session.add(
                    FicheAgentVersion(
                        entreprise_id=entreprise.id,
                        nom=fiche.agent,
                        version=1,
                        contenu=ecrire_yaml(fiche),
                        auteur="essai",
                    )
                )
        session.commit()
        return entreprise.id


def atelier(
    moteur: Engine,
    entreprise: UUID,
    modele: Modele | None = None,
    erp: Mapping[str, Mapping[str, dict[str, Any]]] | None = None,
    fabrique: Fabrique = fabrique_par_defaut,
    horloge: Horloge | None = None,
) -> Atelier:
    outils = ("messagerie", "gestion-commerciale", "crm")
    return Atelier(
        moteur,
        entreprise,
        {"erp": ConnecteurSimule(erp), **{o: ConnecteurSimule() for o in outils}},
        modele,
        "simule",
        fabrique,
        horloge or Horloge(),
    )
