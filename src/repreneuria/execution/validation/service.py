"""Décisions humaines : accepter, corriger, refuser. Rien ne s'exécute par défaut."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from repreneuria.execution.moteur.lanceur import Atelier, EnPause, avancer, delai, en_pause
from repreneuria.execution.tables import (
    DemandeValidation,
    Evenement,
    Execution,
    Memoire,
    Pause,
    Suppleance,
)
from repreneuria.sops.schema import lire_sop
from repreneuria.sops.tables import SopVersion
from repreneuria.sops.validation import choix_de

Action = Literal["accepter", "corriger", "refuser"]
MEMOIRE_LONGUEUR = 200


class DecisionInvalide(ValueError):
    """La décision est incomplète, ou la demande déjà tranchée."""


def typer_champ(nom: str, declare: str, valeur: Any) -> Any:
    """La saisie d'un humain suit le même schéma que la sortie d'un agent."""
    choix = choix_de(declare)
    if choix:
        if valeur not in choix:
            raise DecisionInvalide(f"« {nom} » attend l'une de ces valeurs : {', '.join(choix)}")
        return valeur
    try:
        if declare == "float":
            return float(str(valeur).replace("\u202f", "").replace(" ", "").replace(",", "."))
        if declare == "int":
            return int(valeur)
        if declare == "bool":
            if str(valeur).casefold() not in ("oui", "non", "true", "false"):
                raise ValueError
            return str(valeur).casefold() in ("oui", "true")
        if declare == "date":
            return datetime.fromisoformat(str(valeur)).date().isoformat()
    except (TypeError, ValueError):
        raise DecisionInvalide(f"« {nom} » attend un {declare} : {valeur!r}") from None
    return str(valeur)


def decider(
    atelier: Atelier,
    session: Session,
    demande_id: UUID,
    auteur: str,
    action: Action,
    corrections: Mapping[str, Any] | None = None,
    motif: str | None = None,
    minutes: float | None = None,
) -> Execution:
    """Enregistre la décision et fait repartir le dossier, dans la même transaction."""
    if not auteur.strip():
        raise DecisionInvalide("Une décision porte le nom de son auteur")
    demande = session.scalars(
        select(DemandeValidation)
        .where(
            DemandeValidation.entreprise_id == atelier.entreprise_id,
            DemandeValidation.id == demande_id,
        )
        .with_for_update()
    ).one_or_none()
    if demande is None:
        raise LookupError("Demande introuvable")
    if demande.statut != "ouverte":
        raise DecisionInvalide("Cette demande est déjà tranchée")
    pauses = en_pause(session, atelier.entreprise_id)
    if None in pauses or demande.sop in pauses:
        raise EnPause("Agents en pause : la décision ne peut pas faire repartir le dossier")
    if action == "refuser" and not (motif or "").strip():
        raise DecisionInvalide("Un refus porte un motif")
    changes = _changements(demande, corrections or {}) if action == "corriger" else {}
    if action == "corriger" and not changes and demande.genre != "humain":
        raise DecisionInvalide("Aucune valeur corrigée")
    connus = {**demande.contexte, **changes}
    vides = [c for c in demande.champs if demande.genre == "humain" and connus.get(c) in (None, "")]
    if vides and action != "refuser":
        raise DecisionInvalide(f"À remplir : {', '.join(vides)}")

    demande.statut = {
        "accepter": "acceptee",
        "corriger": "corrigee",
        "refuser": "refusee",
    }[action]  # type: ignore[assignment]
    demande.auteur, demande.motif_decision = auteur.strip(), (motif or "").strip() or None
    demande.correction, demande.minutes = changes or None, minutes
    demande.decidee_le = atelier.maintenant()
    _memoriser(session, atelier, demande, changes)
    execution = session.scalars(
        select(Execution).where(Execution.id == demande.execution_id).with_for_update()
    ).one()
    if demande.genre == "echantillon":
        if action != "accepter":
            # Le dossier est déjà passé : quelqu'un doit reprendre ce qui a été enregistré.
            session.add(
                Evenement(
                    entreprise_id=atelier.entreprise_id,
                    nom="a-reprendre-apres-controle",
                    cle=str(demande.id),
                    contenu={"dossier": execution.cle_dossier, "correction": changes},
                )
            )
    else:
        avancer(
            atelier,
            session,
            execution,
            {"statut": demande.statut, "correction": changes},
        )
    session.flush()
    return execution


def _changements(demande: DemandeValidation, corrections: Mapping[str, Any]) -> dict[str, Any]:
    if inconnus := set(corrections) - set(demande.champs):
        raise DecisionInvalide(f"Champs non modifiables ici : {', '.join(sorted(inconnus))}")
    types = {c: typer_champ(c, demande.champs[c], v) for c, v in corrections.items()}
    avant = {**demande.contexte, **demande.proposition}
    return {c: v for c, v in types.items() if avant.get(c) != v}


def _memoriser(
    session: Session, atelier: Atelier, demande: DemandeValidation, changes: Mapping[str, Any]
) -> None:
    """Une correction instruit l'agent, dans cette entreprise seulement."""
    if demande.genre == "humain" or not changes:
        return
    contenu = session.scalars(
        select(SopVersion.contenu)
        .join(Execution, Execution.id == demande.execution_id)
        .where(
            SopVersion.entreprise_id == atelier.entreprise_id,
            SopVersion.nom == Execution.sop,
            SopVersion.version == Execution.version,
        )
    ).one()
    etape = next((e for e in lire_sop(contenu).etapes if e.id == demande.etape), None)
    if etape is None or etape.agent is None:
        return
    for champ, valeur in changes.items():
        session.add(
            Memoire(
                entreprise_id=atelier.entreprise_id,
                agent=etape.agent,
                champ=champ,
                propose=str(demande.proposition.get(champ, ""))[:MEMOIRE_LONGUEUR],
                corrige=str(valeur)[:MEMOIRE_LONGUEUR],
            )
        )


# --- file


def roles_couverts(session: Session, entreprise_id: UUID, role: str) -> list[str]:
    """Le rôle, et ceux qu'il supplée."""
    supplees = session.scalars(
        select(Suppleance.role).where(
            Suppleance.entreprise_id == entreprise_id, Suppleance.suppleant == role
        )
    )
    return [role, *supplees]


def ouvertes(
    session: Session, entreprise_id: UUID, role: str | None = None
) -> list[DemandeValidation]:
    """Demandes d'un rôle, et de ceux qu'il supplée. Les plus urgentes d'abord."""
    requete = select(DemandeValidation).where(
        DemandeValidation.entreprise_id == entreprise_id, DemandeValidation.statut == "ouverte"
    )
    if role:
        requete = requete.where(
            DemandeValidation.role.in_(roles_couverts(session, entreprise_id, role))
        )
    # Un échantillon ne bloque personne : il passe après.
    return sorted(
        session.scalars(requete), key=lambda d: (d.genre == "echantillon", d.echeance, d.cree_le)
    )


def charge_par_role(session: Session, entreprise_id: UUID) -> list[tuple[str, int]]:
    requete = (
        select(DemandeValidation.role, func.count())
        .where(
            DemandeValidation.entreprise_id == entreprise_id, DemandeValidation.statut == "ouverte"
        )
        .group_by(DemandeValidation.role)
        .order_by(func.count().desc())
    )
    return [(str(r), int(n)) for r, n in session.execute(requete)]


def relancer_les_retards(atelier: Atelier, session: Session) -> dict[str, int]:
    """Première échéance : relance. Deuxième : responsable de la SOP. Jamais d'exécution."""
    maintenant = atelier.maintenant()
    comptes = {"relancees": 0, "escaladees": 0}
    retards = session.scalars(
        select(DemandeValidation).where(
            DemandeValidation.entreprise_id == atelier.entreprise_id,
            DemandeValidation.statut == "ouverte",
            DemandeValidation.genre != "echantillon",
            DemandeValidation.echeance < maintenant,
        )
    ).all()
    for d in retards:
        d.relances += 1
        d.echeance = maintenant + delai("24h")
        if d.relances == 1:
            comptes["relancees"] += 1
            continue
        execution = session.get(Execution, d.execution_id)
        assert execution is not None
        sop, _ = atelier.graphe(session, execution.sop, execution.version)
        chefs = [x.vers for x in sop.escalades if x.vers != sop.responsable]
        suivant = sop.responsable if d.role != sop.responsable else next(iter(chefs), d.role)
        d.role = suivant or d.role
        d.motifs = [*d.motifs, "Échéance dépassée"]
        comptes["escaladees"] += 1
    session.flush()
    return comptes


def arreter(
    session: Session, entreprise_id: UUID, auteur: str, motif: str, sop: str | None = None
) -> None:
    """Arrêt d'urgence d'une SOP, ou de tous les agents."""
    if not auteur.strip() or not motif.strip():
        raise DecisionInvalide("Un arrêt porte un auteur et un motif")
    session.add(Pause(entreprise_id=entreprise_id, sop=sop, motif=motif, auteur=auteur))
    session.flush()


def reprendre(session: Session, entreprise_id: UUID, auteur: str, sop: str | None = None) -> int:
    if not auteur.strip():
        raise DecisionInvalide("Une reprise porte le nom de son auteur")
    pauses: Sequence[Pause] = session.scalars(
        select(Pause).where(
            Pause.entreprise_id == entreprise_id,
            Pause.levee_par.is_(None),
            Pause.sop.is_(None) if sop is None else Pause.sop == sop,
        )
    ).all()
    for p in pauses:
        p.levee_par = auteur.strip()
    session.flush()
    return len(pauses)


def suppleer(session: Session, entreprise_id: UUID, role: str, suppleant: str, auteur: str) -> None:
    if role == suppleant:
        raise DecisionInvalide("Un rôle ne se supplée pas lui-même")
    ligne = session.scalars(
        select(Suppleance).where(Suppleance.entreprise_id == entreprise_id, Suppleance.role == role)
    ).one_or_none()
    if ligne is None:
        session.add(
            Suppleance(entreprise_id=entreprise_id, role=role, suppleant=suppleant, auteur=auteur)
        )
    else:
        ligne.suppleant, ligne.auteur = suppleant, auteur
    session.flush()
