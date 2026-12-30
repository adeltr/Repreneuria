"""Ce que les SOPs rapportent vraiment, comparé à ce qui était prévu.

Le temps de référence vient des tâches validées, le temps humain des décisions enregistrées.
Rien n'est appliqué seul, sauf une baisse d'autonomie.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Role, Tache
from repreneuria.coeur.valeur.parametres import Parametres
from repreneuria.execution.moteur.traducteur import niveau_en_vigueur
from repreneuria.execution.tables import (
    DemandeValidation,
    Execution,
    ExecutionEtape,
    NiveauAutonomie,
)
from repreneuria.sops.schema import AUTONOMIE_MAXIMALE, Etape, Sop, slug

FENETRE = timedelta(days=30)
EXECUTIONS_POUR_MONTER = 50
TAUX_POUR_MONTER = 0.95
TAUX_QUI_DESCEND = 0.80
# Sous ce nombre de décisions, un taux ne dit rien : on ne descend pas sur deux erreurs.
DECISIONS_POUR_DESCENDRE = 20
AUTEUR = "mesure automatique"
LEVIERS_NON_COMPTES = ("delai-de-reponse", "couverture-complete", "croissance-sans-embauche")


class MesureEtape(Modele):
    etape: str
    type_agent: str | None
    niveau: int | None
    executions: int
    decisions: int  # validations et échantillons tranchés
    acceptees: int
    corrigees: int
    refusees: int
    escalades: int
    minutes_humaines: float
    cout_modeles_eur: float

    @property
    def taux_acceptation(self) -> float | None:
        return self.acceptees / self.decisions if self.decisions else None


class ValeurRealisee(Modele):
    dossiers: int
    minutes_de_reference: float
    minutes_humaines: float
    cout_modeles_eur: float
    valeur_eur: float  # sur les dossiers traités
    prevue_eur: float  # même nombre de dossiers
    annualisee_eur: float
    prevue_an_eur: float

    @property
    def part_liberee(self) -> float:
        if self.minutes_de_reference <= 0:
            return 0.0
        return 1 - self.minutes_humaines / self.minutes_de_reference


class PropositionAutonomie(Modele):
    sop: str
    etape: str
    de: int
    vers: int
    motif: str


def mesurer_etapes(
    session: Session, entreprise_id: UUID, sop: Sop, depuis: datetime | None = None
) -> list[MesureEtape]:
    executions = select(Execution.id).where(
        Execution.entreprise_id == entreprise_id, Execution.sop == sop.sop
    )
    traces = (
        select(ExecutionEtape)
        .where(ExecutionEtape.execution_id.in_(executions))
        .order_by(ExecutionEtape.cree_le)
    )
    demandes = select(DemandeValidation).where(
        DemandeValidation.entreprise_id == entreprise_id,
        DemandeValidation.sop == sop.sop,
        DemandeValidation.statut != "ouverte",
    )
    if depuis is not None:
        traces = traces.where(ExecutionEtape.cree_le >= depuis)
        demandes = demandes.where(DemandeValidation.decidee_le >= depuis)
    par_etape: dict[str, list[ExecutionEtape]] = defaultdict(list)
    for t in session.scalars(traces):
        par_etape[t.etape].append(t)
    decisions: dict[str, list[DemandeValidation]] = defaultdict(list)
    for d in session.scalars(demandes):
        decisions[d.etape].append(d)
    mesures = []
    for e in sop.etapes:
        if e.type not in ("agent", "humain"):
            continue
        jugees = [d for d in decisions[e.id] if _juge_l_agent(d)]
        mesures.append(
            MesureEtape(
                etape=e.id,
                type_agent=e.type_agent,
                niveau=par_etape[e.id][-1].niveau if par_etape[e.id] else e.autonomie,
                executions=len(par_etape[e.id]) or len(decisions[e.id]),
                decisions=len(jugees),
                acceptees=sum(d.statut == "acceptee" for d in jugees),
                corrigees=sum(d.statut == "corrigee" for d in jugees),
                refusees=sum(d.statut == "refusee" for d in jugees),
                escalades=sum(d.genre == "escalade" for d in decisions[e.id]),
                minutes_humaines=sum(d.minutes or 0 for d in decisions[e.id]),
                cout_modeles_eur=sum(t.cout_eur for t in par_etape[e.id]),
            )
        )
    return mesures


def _juge_l_agent(d: DemandeValidation) -> bool:
    """Un cas signalé dit que le dossier est difficile, pas que l'agent a tort. Il ne compte
    contre lui que si l'humain a corrigé une valeur qu'il avait donnée."""
    if d.genre in ("validation", "echantillon"):
        return True
    return d.genre == "escalade" and any(
        d.proposition.get(c) not in (None, "") for c in d.correction or {}
    )


def valeur_realisee(
    session: Session, depot: Depot, sop: Sop, parametres: Parametres
) -> ValeurRealisee:
    """Temps humain évité, converti par la voie de capture confirmée de chaque tâche."""
    mesures = {m.etape: m for m in mesurer_etapes(session, depot.entreprise_id, sop)}
    taches = {slug(t.libelle): t for t in depot.lister(Tache, ["valide"])}
    roles = {r.id: r for r in depot.lister(Role, ["valide"])}
    comptees = {t.removeprefix("tache:") for t in sop.valeur_prevue.taches}
    reference = humaines = valeur = 0.0
    # Le temps d'un contrôle revient à la tâche qui le précède.
    courante: str | None = None
    minutes: dict[str, float] = defaultdict(float)
    for e in sop.etapes:
        if e.tache:
            courante = slug(e.tache)
        if courante and e.id in mesures:
            minutes[courante] += mesures[e.id].minutes_humaines
    for e in sop.etapes:
        cle = slug(e.tache) if e.tache else ""
        tache = taches.get(cle)
        if cle not in comptees or tache is None or e.id not in mesures or not tache.duree_min:
            continue
        role = roles[tache.role_id] if tache.role_id in roles and tache.role_id else None
        if role is None or not role.cout_charge_moyen_an or not role.heures_an:
            continue
        attendues = tache.duree_min * mesures[e.id].executions
        horaire = role.cout_charge_moyen_an / role.heures_an
        part = parametres.taux_capture[tache.voie_capture]["central"] * tache.capture_confirmee
        reference += attendues
        humaines += minutes[cle]
        valeur += (attendues - minutes[cle]) / 60 * horaire * part
    cout = sum(m.cout_modeles_eur for m in mesures.values())
    dossiers = session.scalar(
        select(func.count())
        .select_from(Execution)
        .where(
            Execution.entreprise_id == depot.entreprise_id,
            Execution.sop == sop.sop,
            Execution.etat.in_(("terminee", "refusee")),
        )
    )
    nombre = int(dossiers or 0)
    par_an = sop.volumes.executions_an if sop.volumes else 0
    prevue = float(sop.valeur_prevue.gain_net_an_eur["central"])
    nette = valeur - cout
    return ValeurRealisee(
        dossiers=nombre,
        minutes_de_reference=reference,
        minutes_humaines=humaines,
        cout_modeles_eur=cout,
        valeur_eur=nette,
        prevue_eur=prevue * nombre / par_an if par_an else 0.0,
        annualisee_eur=nette / nombre * par_an if nombre else 0.0,
        prevue_an_eur=prevue,
    )


# --- autonomie


def reviser_autonomie(
    session: Session,
    entreprise_id: UUID,
    sop: Sop,
    niveaux: Mapping[str, int],
    maintenant: datetime,
) -> list[PropositionAutonomie]:
    """Descend tout de suite une étape qui se trompe trop. Propose les montées, sans les faire."""
    changements = {
        n.etape: n.cree_le
        for n in session.scalars(
            select(NiveauAutonomie)
            .where(NiveauAutonomie.entreprise_id == entreprise_id, NiveauAutonomie.sop == sop.sop)
            .order_by(NiveauAutonomie.cree_le)
        )
    }
    debut = maintenant - FENETRE
    lues: dict[datetime, dict[str, MesureEtape]] = {}
    propositions = []
    for e in sop.etapes:
        # Les décisions prises avant le dernier changement de niveau ont déjà servi.
        depuis = max(debut, changements.get(e.id, debut))
        if depuis not in lues:
            lues[depuis] = {m.etape: m for m in mesurer_etapes(session, entreprise_id, sop, depuis)}
        m = lues[depuis].get(e.id)
        if e.type != "agent" or m is None or (taux := m.taux_acceptation) is None:
            continue
        niveau = niveau_en_vigueur(e, niveaux)
        if taux < TAUX_QUI_DESCEND and m.decisions >= DECISIONS_POUR_DESCENDRE and niveau > 0:
            changer_niveau(
                session,
                entreprise_id,
                sop,
                e.id,
                niveau - 1,
                f"{taux * 100:.0f} % acceptées sans correction sur {m.decisions} décisions",
                AUTEUR,
            )
        elif (
            taux >= TAUX_POUR_MONTER
            and m.executions >= EXECUTIONS_POUR_MONTER
            and m.decisions >= DECISIONS_POUR_DESCENDRE
            and niveau < _plafond(e, sop)
        ):
            propositions.append(
                PropositionAutonomie(
                    sop=sop.sop,
                    etape=e.id,
                    de=niveau,
                    vers=niveau + 1,
                    motif=f"{taux * 100:.0f} % acceptées sans correction, "
                    f"{m.executions} exécutions",
                )
            )
    return propositions


def _plafond(etape: Etape, sop: Sop) -> int:
    plafond = AUTONOMIE_MAXIMALE[etape.type_agent or "redacteur"]
    if etape.exterieur:
        return 1
    return min(plafond, 2) if sop.differenciante else plafond


def changer_niveau(
    session: Session,
    entreprise_id: UUID,
    sop: Sop,
    etape: str,
    niveau: int,
    motif: str,
    auteur: str,
) -> None:
    """Monter demande un humain : la mesure automatique ne sait que descendre."""
    if not auteur.strip() or not motif.strip():
        raise ValueError("Un changement d'autonomie porte un auteur et un motif")
    e = next((x for x in sop.etapes if x.id == etape and x.type == "agent"), None)
    if e is None:
        raise LookupError(f"Étape d'agent inconnue : {etape}")
    if not 0 <= niveau <= _plafond(e, sop):
        raise ValueError(f"« {etape} » va de 0 à {_plafond(e, sop)}")
    lignes = session.scalars(
        select(NiveauAutonomie)
        .where(
            NiveauAutonomie.entreprise_id == entreprise_id,
            NiveauAutonomie.sop == sop.sop,
            NiveauAutonomie.etape == etape,
        )
        .order_by(NiveauAutonomie.cree_le.desc())
    ).first()
    actuel = lignes.niveau if lignes else (e.autonomie or 0)
    if auteur == AUTEUR and niveau > actuel:
        raise PermissionError("Une montée d'autonomie se décide par un humain")
    session.add(
        NiveauAutonomie(
            entreprise_id=entreprise_id,
            sop=sop.sop,
            etape=etape,
            niveau=niveau,
            motif=motif,
            auteur=auteur.strip(),
        )
    )
    session.flush()


def signaler_erreur_grave(
    session: Session, entreprise_id: UUID, sop: Sop, etape: str, motif: str, auteur: str
) -> int:
    """Une seule erreur grave suffit à descendre d'un niveau. Rend le nouveau niveau."""
    e = next((x for x in sop.etapes if x.id == etape and x.type == "agent"), None)
    if e is None:
        raise LookupError(f"Étape d'agent inconnue : {etape}")
    lignes = session.scalars(
        select(NiveauAutonomie.niveau)
        .where(
            NiveauAutonomie.entreprise_id == entreprise_id,
            NiveauAutonomie.sop == sop.sop,
            NiveauAutonomie.etape == etape,
        )
        .order_by(NiveauAutonomie.cree_le.desc())
    ).first()
    actuel = lignes if lignes is not None else (e.autonomie or 0)
    nouveau = max(0, actuel - 1)
    changer_niveau(session, entreprise_id, sop, etape, nouveau, f"Erreur grave : {motif}", auteur)
    return nouveau


# --- recalibrage


def proposer_recalibrage(
    mesures: Sequence[MesureEtape], valeur: ValeurRealisee, parametres: Parametres
) -> dict[str, Any]:
    """Nouvelles valeurs pour `parametres.yaml`. À relire : rien n'est écrit."""
    executions = sum(m.executions for m in mesures if m.type_agent)
    prevu = parametres.part_liberee["automatise"]["central"]
    return {
        "part_liberee_mesuree": round(valeur.part_liberee, 3),
        "part_liberee_actuelle": prevu,
        "cout_modele_execution_mesure": round(valeur.cout_modeles_eur / executions, 5)
        if executions
        else None,
        "cout_modele_execution_actuel": parametres.cout_modele_execution["central"],
        "dossiers": valeur.dossiers,
        "a_savoir": "Mesure prise sur un essai simulé ou sur un premier lot : la confirmer sur un "
        "mois complet avant de changer un paramètre",
    }
