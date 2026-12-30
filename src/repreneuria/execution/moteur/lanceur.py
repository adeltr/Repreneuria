"""File d'exécution : dépôt des dossiers, traitement par lots, reprise après décision.

Un dossier avance dans une seule transaction : traces, actions, demandes et point de reprise
sont enregistrés ensemble, ou pas du tout. Un arrêt brutal remet le dossier dans la file.
"""

import re
import threading
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from langgraph.types import Command
from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from repreneuria.coeur.modeles.client import Appel, ClientModele, Transport
from repreneuria.execution.moteur.connecteurs import Connecteur
from repreneuria.execution.moteur.contexte import COURANT, Contexte, Plafonds
from repreneuria.execution.moteur.traducteur import Fabrique, Traducteur, fabrique_par_defaut
from repreneuria.execution.tables import (
    DemandeValidation,
    Evenement,
    Execution,
    NiveauAutonomie,
    Pause,
)
from repreneuria.sops.schema import FicheAgent, Sop, lire_fiche, lire_sop
from repreneuria.sops.tables import FicheAgentVersion, SopVersion

SIMULTANEES_MAXIMUM = 8
# Euros par million de jetons, entrée puis sortie. Ordre de grandeur d'un modèle ouvert hébergé.
PRIX_JETONS = (0.15, 0.60)
TAILLE_DE_LOT = 1000


class EnPause(RuntimeError):
    """Un arrêt d'urgence est en cours."""


class SopNonValidee(PermissionError):
    """Seule une SOP validée par un humain s'exécute."""


def delai(texte: str) -> timedelta:
    nombre = int(re.sub(r"\D", "", texte))
    return timedelta(days=nombre) if texte.endswith("j") else timedelta(hours=nombre)


@dataclass
class Atelier:
    """Ce dont le moteur a besoin pour une entreprise."""

    moteur: Engine
    entreprise_id: UUID
    connecteurs: Mapping[str, Connecteur]
    transport: Transport | None = None
    modele: str = "aucun"
    fabrique: Fabrique = fabrique_par_defaut
    maintenant: Callable[[], datetime] = lambda: datetime.now(UTC)
    plafonds: Plafonds = field(default_factory=Plafonds)
    # Appelée avant chaque dossier ; lève une erreur pour tout suspendre (limites d'un client).
    garde: Callable[[Session], None] = lambda session: None
    _graphes: dict[tuple[str, int], tuple[Sop, Any]] = field(default_factory=dict)
    _verrou: threading.Lock = field(default_factory=threading.Lock)

    def graphe(self, session: Session, nom: str, version: int) -> tuple[Sop, Any]:
        """Une version de SOP ne change jamais : son graphe se garde."""
        with self._verrou:
            if (nom, version) not in self._graphes:
                ligne = session.scalars(
                    select(SopVersion).where(
                        SopVersion.entreprise_id == self.entreprise_id,
                        SopVersion.nom == nom,
                        SopVersion.version == version,
                    )
                ).one()
                if ligne.statut not in ("validee", "en_service", "retiree"):
                    raise SopNonValidee(f"« {nom} » version {version} n'est pas validée")
                sop = lire_sop(ligne.contenu)
                self._graphes[nom, version] = (
                    sop,
                    Traducteur(sop, self._fiches(session), self.fabrique).compiler(),
                )
            return self._graphes[nom, version]

    def _fiches(self, session: Session) -> dict[str, FicheAgent]:
        lignes = session.scalars(
            select(FicheAgentVersion)
            .where(FicheAgentVersion.entreprise_id == self.entreprise_id)
            .order_by(FicheAgentVersion.version)
        )
        return {v.nom: lire_fiche(v.contenu) for v in lignes}


def version_active(session: Session, entreprise_id: UUID, nom: str) -> SopVersion:
    ligne = session.scalars(
        select(SopVersion)
        .where(
            SopVersion.entreprise_id == entreprise_id,
            SopVersion.nom == nom,
            SopVersion.statut.in_(("validee", "en_service")),
        )
        .order_by(SopVersion.version.desc())
        .limit(1)
    ).first()
    if ligne is None:
        raise SopNonValidee(f"« {nom} » n'a pas de version validée : la valider dans la revue")
    return ligne


def deposer(
    session: Session, entreprise_id: UUID, nom: str, dossiers: Iterable[tuple[str, dict[str, Any]]]
) -> int:
    """Met des dossiers en file. Un dossier déjà connu est ignoré. Rend le nombre d'ajouts."""
    active = version_active(session, entreprise_id, nom)
    active.statut = "en_service"
    lignes = [
        {
            "id": uuid4(),
            "entreprise_id": entreprise_id,
            "sop": nom,
            "version": active.version,
            "cle_dossier": cle,
            "piece": piece,
            "etat": "en_file",
            "cout_eur": 0,
        }
        for cle, piece in dossiers
    ]
    ajouts = 0
    for i in range(0, len(lignes), TAILLE_DE_LOT):
        requete = (
            insert(Execution)
            .values(lignes[i : i + TAILLE_DE_LOT])
            .on_conflict_do_nothing(constraint="uq_execution_dossier")
            .returning(Execution.id)
        )
        ajouts += len(session.execute(requete).all())
    return ajouts


def en_pause(session: Session, entreprise_id: UUID) -> set[str | None]:
    return set(
        session.scalars(
            select(Pause.sop).where(Pause.entreprise_id == entreprise_id, Pause.levee_par.is_(None))
        )
    )


def niveaux(session: Session, entreprise_id: UUID, sop: str) -> dict[str, int]:
    lignes = session.scalars(
        select(NiveauAutonomie)
        .where(NiveauAutonomie.entreprise_id == entreprise_id, NiveauAutonomie.sop == sop)
        .order_by(NiveauAutonomie.cree_le)
    )
    return {n.etape: n.niveau for n in lignes}


def avancer(
    atelier: Atelier, session: Session, execution: Execution, decision: dict[str, Any] | None = None
) -> None:
    """Fait avancer un dossier jusqu'à la prochaine décision humaine, ou jusqu'à la fin."""
    sop, graphe = atelier.graphe(session, execution.sop, execution.version)
    contexte = Contexte(
        session=session,
        entreprise_id=atelier.entreprise_id,
        execution_id=execution.id,
        client=None,
        connecteurs=dict(atelier.connecteurs),
        niveaux=niveaux(session, atelier.entreprise_id, execution.sop),
        maintenant=atelier.maintenant,
        plafonds=atelier.plafonds,
        cout_eur=execution.cout_eur,
    )

    def compter(appel: Appel) -> None:
        entree, sortie = PRIX_JETONS
        contexte.jetons += appel.jetons_entree + appel.jetons_sortie
        contexte.cout_eur += (appel.jetons_entree * entree + appel.jetons_sortie * sortie) / 1e6

    if atelier.transport is not None:
        contexte.client = ClientModele(atelier.transport, atelier.modele, compter)
    jeton = COURANT.set(contexte)
    try:
        config = {"configurable": {"thread_id": str(execution.id)}, "recursion_limit": 200}
        entree: Any = {"donnees": execution.piece} if decision is None else Command(resume=decision)
        if execution.debut is None:
            execution.debut = atelier.maintenant()
        reprises = graphe.checkpointer
        reprises.charger(contexte)
        etat = graphe.invoke(entree, config, durability="exit")
        attentes = etat.get("__interrupt__") or ()
        execution.donnees = {k: v for k, v in etat["donnees"].items() if k != "document"}
        execution.cout_eur = contexte.cout_eur
        for demande in [*contexte.echantillons, *(i.value for i in attentes)]:
            _ouvrir(session, atelier, execution, demande)
        if attentes:
            execution.etat = "en_attente"
            reprises.enregistrer(contexte)
        else:
            execution.etat = "refusee" if etat.get("arret") else "terminee"
            execution.fin = atelier.maintenant()
            reprises.effacer(contexte)
            _annoncer(session, execution, sop)
        session.flush()
    finally:
        COURANT.reset(jeton)


def _ouvrir(
    session: Session, atelier: Atelier, execution: Execution, demande: dict[str, Any]
) -> None:
    session.add(
        DemandeValidation(
            entreprise_id=atelier.entreprise_id,
            execution_id=execution.id,
            sop=execution.sop,
            etape=demande["etape"],
            genre=demande["genre"],
            role=demande["role"],
            motifs=demande["motifs"],
            proposition=demande["proposition"],
            contexte=demande["contexte"],
            champs=demande["champs"],
            echeance=atelier.maintenant() + delai(demande["delai"]),
        )
    )


def _annoncer(session: Session, execution: Execution, sop: Sop) -> None:
    """La fin d'une SOP est un événement : une autre peut l'attendre."""
    session.execute(
        insert(Evenement)
        .values(
            id=uuid4(),
            entreprise_id=execution.entreprise_id,
            nom=f"fin-{sop.sop}",
            cle=str(execution.id),
            contenu={
                **{k: v for k, v in (execution.donnees or {}).items() if k != "validation"},
                "etat": execution.etat,
                "dossier": execution.cle_dossier,
            },
            traite=False,
        )
        .on_conflict_do_nothing(constraint="uq_evenement")
    )


def declencher(session: Session, entreprise_id: UUID) -> int:
    """Transforme chaque événement en dossier des SOPs qui l'attendent."""
    ecoutes: dict[str, list[str]] = {}
    for contenu in session.scalars(
        select(SopVersion.contenu).where(
            SopVersion.entreprise_id == entreprise_id,
            SopVersion.statut.in_(("validee", "en_service")),
        )
    ):
        sop = lire_sop(contenu)
        if sop.declencheur.type == "evenement" and sop.declencheur.evenement:
            ecoutes.setdefault(sop.declencheur.evenement, []).append(sop.sop)
    evenements = session.scalars(
        select(Evenement)
        .where(
            Evenement.entreprise_id == entreprise_id,
            Evenement.traite.is_(False),
            Evenement.nom.in_(ecoutes),
        )
        .with_for_update(skip_locked=True)
    ).all()
    ajouts = 0
    for e in evenements:
        for nom in ecoutes[e.nom]:
            ajouts += deposer(session, entreprise_id, nom, [(e.cle, e.contenu)])
        e.traite = True
    session.flush()
    return ajouts


def _un_dossier(atelier: Atelier, nom: str | None) -> bool:
    """Prend un dossier en file et le fait avancer. Rend faux quand la file est vide."""
    with Session(atelier.moteur) as session:
        pauses = en_pause(session, atelier.entreprise_id)
        if None in pauses or nom in pauses:
            raise EnPause("Agents en pause : lever l'arrêt d'urgence d'abord")
        atelier.garde(session)
        requete = select(Execution).where(
            Execution.entreprise_id == atelier.entreprise_id, Execution.etat == "en_file"
        )
        if nom:
            requete = requete.where(Execution.sop == nom)
        if pauses:
            requete = requete.where(Execution.sop.not_in([p for p in pauses if p]))
        # Deux ouvriers ne prennent jamais le même dossier.
        execution = session.scalars(
            requete.order_by(Execution.cree_le).limit(1).with_for_update(skip_locked=True)
        ).first()
        if execution is None:
            return False
        try:
            # Point d'annulation : un échec efface le travail, mais garde le verrou du dossier.
            with session.begin_nested():
                avancer(atelier, session, execution)
        except Exception as erreur:
            session.refresh(execution)
            execution.etat = "en_erreur"
            execution.erreur = f"{type(erreur).__name__} : {str(erreur)[:500]}"
        session.commit()
        return True


def traiter(
    atelier: Atelier, nom: str | None = None, simultanees: int = 4, maximum: int | None = None
) -> int:
    """Vide la file, avec un nombre limité d'exécutions simultanées."""
    simultanees = max(1, min(simultanees, SIMULTANEES_MAXIMUM))
    reste = [maximum if maximum is not None else 10**9]
    verrou = threading.Lock()
    faits = [0]
    pannes: list[BaseException] = []

    def ouvrier() -> None:
        try:
            while True:
                with verrou:
                    if reste[0] <= 0 or pannes:
                        return
                    reste[0] -= 1
                if not _un_dossier(atelier, nom):
                    return
                with verrou:
                    faits[0] += 1
        except BaseException as erreur:
            pannes.append(erreur)

    fils = [threading.Thread(target=ouvrier, daemon=True) for _ in range(simultanees)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    if pannes:
        raise pannes[0]
    return faits[0]


def remettre_en_file(session: Session, entreprise_id: UUID, nom: str) -> int:
    """Après une panne corrigée. Rien n'avait été enregistré pour ces dossiers."""
    lignes = session.scalars(
        select(Execution).where(
            Execution.entreprise_id == entreprise_id,
            Execution.sop == nom,
            Execution.etat == "en_erreur",
        )
    ).all()
    for e in lignes:
        e.etat, e.erreur = "en_file", None
    session.flush()
    return len(lignes)


def etats(session: Session, entreprise_id: UUID, nom: str) -> dict[str, int]:
    requete = (
        select(Execution.etat, func.count())
        .where(Execution.entreprise_id == entreprise_id, Execution.sop == nom)
        .group_by(Execution.etat)
    )
    return {str(etat): nombre for etat, nombre in session.execute(requete)}
