"""Screening d'une cible depuis le web : crée l'entreprise et garde son rapport."""

from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, and_, select

from repreneuria.avant_rachat import screening
from repreneuria.avant_rachat.marches import parametres_du_marche
from repreneuria.avant_rachat.rapport import rendre
from repreneuria.coeur.bdd import moteur_acces, moteur_entreprise, ouvrir_session
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.donnees.canada.comptes import SOURCE as SOURCE_CANADA
from repreneuria.donnees.canada.comptes import lire_etats_financiers
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.reel.comptes import ComptesAnnuels, lire_comptes
from repreneuria.donnees.reel.entreprises import lire_fiche
from repreneuria.echelle.tables import Rapport

Evaluer = Callable[[Engine, UUID, str, str | None], UUID]


EvaluerCanada = Callable[[Engine, UUID, "DemandeCanada", str | None], UUID]


class DemandeCanada(Modele):
    nom: TexteNonVide
    scian: str | None = None
    province: str | None = None
    comptes: TexteNonVide  # le tableau, collé tel quel


def evaluer_cible(cache: Path) -> Evaluer:
    def evaluer(moteur: Engine, organisation_id: UUID, siren: str, valide_par: str | None) -> UUID:
        """`valide_par` vide : lève `LeviersNonValides`, avec ce qu'il faut relire."""
        client = ClientExterne(lire_registre(), cache, academique=False)
        fiche = lire_fiche(client, siren)
        exercices = lire_comptes(client, fiche.siren)
        resultat = screening.evaluer(
            screening.Cible(
                nom=fiche.nom,
                siren=fiche.siren,
                secteur=screening.secteur_du_naf(fiche.code_naf),
                code_naf=fiche.code_naf,
            ),
            exercices,
            "signaux-faibles",
            None,
            date.today(),
            valide_par,
            client=client,
            fiche=fiche,
        )
        return _garder(moteur, organisation_id, resultat, exercices, valide_par)

    return evaluer


def evaluer_au_canada(cache: Path) -> EvaluerCanada:
    def evaluer(
        moteur: Engine, organisation_id: UUID, demande: DemandeCanada, valide_par: str | None
    ) -> UUID:
        exercices = lire_etats_financiers(demande.comptes)
        resultat = screening.evaluer(
            screening.Cible(
                nom=demande.nom,
                siren=None,
                secteur=screening.secteur_du_naf(demande.scian, "canada"),
                code_naf=demande.scian,
                marche="canada",
            ),
            exercices,
            SOURCE_CANADA,
            None,
            date.today(),
            valide_par,
            client=ClientExterne(lire_registre(), cache, academique=False),
            p=parametres_du_marche("canada", demande.province),
        )
        return _garder(moteur, organisation_id, resultat, exercices, valide_par)

    return evaluer


def _garder(
    moteur: Engine,
    organisation_id: UUID,
    resultat: screening.Screening,
    exercices: Sequence[ComptesAnnuels],
    valide_par: str | None,
) -> UUID:
    cible = resultat.cible
    # Sans SIREN, seul le nom reconnaît une cible canadienne déjà évaluée.
    meme = (
        Entreprise.siren == cible.siren
        if cible.siren
        else and_(Entreprise.nom == cible.nom, Entreprise.marche == cible.marche)
    )
    with ouvrir_session(moteur_acces(moteur, organisation_id)) as s:
        connue = s.scalars(select(Entreprise.id).where(meme)).first()
        identifiant = connue or uuid4()
        if connue is None:
            s.add(
                Entreprise(
                    id=identifiant,
                    organisation_id=organisation_id,
                    nom=cible.nom,
                    siren=cible.siren,
                    code_naf=cible.code_naf,
                    secteur=cible.secteur,
                    marche=cible.marche,
                )
            )
    with ouvrir_session(moteur_entreprise(moteur, identifiant)) as s:
        if connue is None:
            screening.enregistrer(Depot(s, identifiant), resultat, exercices)
        s.add(
            Rapport(
                entreprise_id=identifiant,
                titre=f"Screening du {resultat.etabli_le}",
                contenu=rendre(resultat),
                auteur=valide_par or "",
            )
        )
    return identifiant
