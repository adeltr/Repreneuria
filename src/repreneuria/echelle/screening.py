"""Screening d'une cible depuis le web : crée l'entreprise et garde son rapport."""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, select

from repreneuria.avant_rachat import screening
from repreneuria.avant_rachat.rapport import rendre
from repreneuria.coeur.bdd import moteur_acces, moteur_entreprise, ouvrir_session
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.reel.comptes import lire_comptes
from repreneuria.donnees.reel.entreprises import lire_fiche
from repreneuria.echelle.tables import Rapport

Evaluer = Callable[[Engine, UUID, str, str | None], UUID]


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
        with ouvrir_session(moteur_acces(moteur, organisation_id)) as s:
            connue = s.scalars(select(Entreprise.id).where(Entreprise.siren == fiche.siren)).first()
            identifiant = connue or uuid4()
            if connue is None:
                s.add(
                    Entreprise(
                        id=identifiant,
                        organisation_id=organisation_id,
                        nom=fiche.nom,
                        siren=fiche.siren,
                        code_naf=fiche.code_naf,
                        secteur=resultat.cible.secteur,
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

    return evaluer
