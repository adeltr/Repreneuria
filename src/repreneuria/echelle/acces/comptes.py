"""Comptes, sessions et droits effectifs. Passe toujours par le rôle `repreneuria_acces`."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Engine, delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.revue.identite import IdentitePage
from repreneuria.coeur.bdd import moteur_acces, ouvrir_session
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.echelle.acces.droits import DROITS, DROITS_UNITE
from repreneuria.echelle.auth.oidc import ConnexionRefusee, Depart, Identite, empreinte
from repreneuria.echelle.tables import (
    ConnexionEnCours,
    JournalAcces,
    Membre,
    RoleAcces,
    RoleOrganisation,
    SessionWeb,
    Utilisateur,
)

INACTIVITE = timedelta(minutes=60)
DUREE_MAXIMALE = timedelta(hours=12)
DUREE_CONNEXION = timedelta(minutes=10)


@dataclass(frozen=True)
class Connecte:
    """La personne connectée. `entreprise_id` vient de sa session, vérifiée à chaque requête."""

    utilisateur_id: UUID
    organisation_id: UUID
    nom: str
    courriel: str
    role_organisation: RoleOrganisation | None
    entreprise_id: UUID | None


@dataclass
class Comptes:
    moteur: Engine
    maintenant: Callable[[], datetime] = lambda: datetime.now(UTC)

    # --- connexion

    def retenir_depart(self, depart: Depart) -> None:
        with ouvrir_session(moteur_acces(self.moteur)) as s:
            s.execute(
                delete(ConnexionEnCours).where(ConnexionEnCours.expire_le < self.maintenant())
            )
            s.add(
                ConnexionEnCours(
                    empreinte=empreinte(depart.etat),
                    nonce=depart.nonce,
                    verificateur=depart.verificateur,
                    expire_le=self.maintenant() + DUREE_CONNEXION,
                )
            )

    def reprendre_depart(self, etat: str) -> tuple[str, str]:
        """Rend le nonce et le vérificateur. Un même état ne sert qu'une fois."""
        with ouvrir_session(moteur_acces(self.moteur)) as s:
            ligne = s.execute(
                delete(ConnexionEnCours)
                .where(ConnexionEnCours.empreinte == empreinte(etat))
                .returning(
                    ConnexionEnCours.nonce,
                    ConnexionEnCours.verificateur,
                    ConnexionEnCours.expire_le,
                )
            ).one_or_none()
        if ligne is None or ligne.expire_le < self.maintenant():
            raise ConnexionRefusee("Connexion expirée : recommencer")
        return ligne.nonce, ligne.verificateur

    def ouvrir(self, identite: Identite) -> str:
        """Ouvre une session et rend son jeton. Personne n'entre sans avoir été invité."""
        with ouvrir_session(moteur_acces(self.moteur)) as s:
            utilisateur = s.scalars(
                select(Utilisateur).where(
                    Utilisateur.emetteur == identite.emetteur, Utilisateur.sujet == identite.sujet
                )
            ).one_or_none()
            if utilisateur is None and identite.courriel and identite.courriel_verifie:
                utilisateur = s.scalars(
                    select(Utilisateur)
                    .where(Utilisateur.courriel == identite.courriel, Utilisateur.sujet.is_(None))
                    .with_for_update()
                ).one_or_none()
                if utilisateur is not None:
                    utilisateur.emetteur, utilisateur.sujet = identite.emetteur, identite.sujet
            if utilisateur is None or not utilisateur.actif:
                raise ConnexionRefusee("Aucun accès pour ce compte : demander une invitation")
            jeton = secrets.token_urlsafe(32)
            s.execute(delete(SessionWeb).where(SessionWeb.fin_le < self.maintenant()))
            s.add(
                SessionWeb(
                    empreinte=empreinte(jeton),
                    utilisateur_id=utilisateur.id,
                    expire_le=self.maintenant() + INACTIVITE,
                    fin_le=self.maintenant() + DUREE_MAXIMALE,
                )
            )
        return jeton

    def lire(self, jeton: str) -> Connecte | None:
        maintenant = self.maintenant()
        with ouvrir_session(moteur_acces(self.moteur)) as s:
            trouve = s.execute(
                select(SessionWeb, Utilisateur)
                .join(Utilisateur, Utilisateur.id == SessionWeb.utilisateur_id)
                .where(SessionWeb.empreinte == empreinte(jeton))
            ).one_or_none()
            if trouve is None:
                return None
            session, u = trouve
            if not u.actif or min(session.expire_le, session.fin_le) <= maintenant:
                s.delete(session)
                return None
            # Prolongée au plus une fois par minute, pour ne pas écrire à chaque page.
            if session.expire_le - maintenant < INACTIVITE - timedelta(minutes=1):
                session.expire_le = maintenant + INACTIVITE
            return Connecte(
                utilisateur_id=u.id,
                organisation_id=u.organisation_id,
                nom=u.nom,
                courriel=u.courriel,
                role_organisation=u.role_organisation,
                entreprise_id=session.entreprise_id,
            )

    def fermer(self, jeton: str) -> None:
        with ouvrir_session(moteur_acces(self.moteur)) as s:
            s.execute(delete(SessionWeb).where(SessionWeb.empreinte == empreinte(jeton)))

    # --- droits

    def role(self, c: Connecte, entreprise_id: UUID) -> IdentitePage | None:
        """Droits sur cette entreprise, relus en base à chaque requête. None : aucun accès."""
        with ouvrir_session(moteur_acces(self.moteur, c.organisation_id)) as s:
            # La sécurité au niveau des lignes ne montre que les entreprises de l'organisation.
            if s.get(Entreprise, entreprise_id) is None:
                return None
            if c.role_organisation is not None:
                return IdentitePage(nom=c.nom, droits=DROITS[c.role_organisation])
            membre = s.scalars(
                select(Membre).where(
                    Membre.entreprise_id == entreprise_id,
                    Membre.utilisateur_id == c.utilisateur_id,
                )
            ).one_or_none()
            if membre is None:
                return None
            limite = membre.role == "analyste" and membre.unite_id is not None
            # Un valideur sans rôle précisé ne reçoit rien, plutôt que tout.
            metier = (membre.role_metier or "role:aucun") if membre.role == "valideur" else None
            return IdentitePage(
                nom=c.nom,
                droits=DROITS_UNITE if limite else DROITS[membre.role],
                role_metier=metier,
                unite_id=membre.unite_id if limite else None,
            )

    def entreprises(self, c: Connecte) -> list[tuple[UUID, str, str]]:
        """Identifiant, nom et rôle, pour celles auxquelles la personne a accès."""
        with ouvrir_session(moteur_acces(self.moteur, c.organisation_id)) as s:
            toutes = s.execute(select(Entreprise.id, Entreprise.nom).order_by(Entreprise.nom)).all()
            if c.role_organisation is not None:
                return [(i, nom, c.role_organisation) for i, nom in toutes]
            roles: dict[UUID, RoleAcces] = {
                m.entreprise_id: m.role
                for m in s.scalars(select(Membre).where(Membre.utilisateur_id == c.utilisateur_id))
            }
            return [(i, nom, roles[i]) for i, nom in toutes if i in roles]

    def choisir(self, jeton: str, c: Connecte, entreprise_id: UUID) -> None:
        if self.role(c, entreprise_id) is None:
            raise LookupError("Entreprise introuvable")
        with ouvrir_session(moteur_acces(self.moteur, c.organisation_id)) as s:
            session = s.get(SessionWeb, empreinte(jeton))
            assert session is not None
            session.entreprise_id = entreprise_id

    # --- administration

    def utilisateurs(self, c: Connecte) -> list[tuple[Utilisateur, list[tuple[str, Membre]]]]:
        with Session(moteur_acces(self.moteur, c.organisation_id), expire_on_commit=False) as s:
            noms: dict[UUID, str] = {
                i: nom for i, nom in s.execute(select(Entreprise.id, Entreprise.nom))
            }
            membres = s.scalars(select(Membre)).all()
            comptes = s.scalars(select(Utilisateur).order_by(Utilisateur.nom)).all()
            return [
                (u, [(noms[m.entreprise_id], m) for m in membres if m.utilisateur_id == u.id])
                for u in comptes
            ]

    def inviter(
        self,
        organisation_id: UUID,
        courriel: str,
        nom: str,
        role: RoleAcces,
        entreprise_id: UUID | None = None,
        role_metier: str | None = None,
        unite_id: UUID | None = None,
    ) -> Utilisateur:
        """Sans entreprise : rôle sur toute l'organisation. Avec : sur elle seule."""
        courriel, nom = courriel.strip().lower(), nom.strip()
        if "@" not in courriel or not nom:
            raise ValueError("Une invitation demande un nom et un courriel")
        if role not in DROITS:
            raise ValueError(f"Rôle inconnu : {role}")
        if role == "valideur" and not role_metier:
            raise ValueError("Un valideur se rattache à un rôle de l'entreprise")
        if entreprise_id is None and role not in ("proprietaire", "analyste"):
            raise ValueError("Un valideur ou un lecteur se rattache à une entreprise")
        with (
            Session(moteur_acces(self.moteur, organisation_id), expire_on_commit=False) as s,
            s.begin(),
        ):
            u = s.scalars(select(Utilisateur).where(Utilisateur.courriel == courriel)).one_or_none()
            if u is None:
                u = Utilisateur(organisation_id=organisation_id, courriel=courriel, nom=nom)
                s.add(u)
                try:
                    s.flush()
                except DBAPIError as erreur:
                    # Connu d'une autre organisation : ne pas le dire.
                    raise ValueError("Ce courriel ne peut pas être invité") from erreur
            u.actif = True
            if entreprise_id is None:
                u.role_organisation = role  # type: ignore[assignment]
                return u
            if s.get(Entreprise, entreprise_id) is None:
                raise LookupError("Entreprise introuvable")
            m = s.scalars(
                select(Membre).where(
                    Membre.entreprise_id == entreprise_id, Membre.utilisateur_id == u.id
                )
            ).one_or_none()
            if m is None:
                m = Membre(entreprise_id=entreprise_id, utilisateur_id=u.id)
                s.add(m)
            m.role, m.role_metier, m.unite_id = role, role_metier, unite_id
            return u

    def retirer(self, c: Connecte, utilisateur_id: UUID) -> None:
        """Coupe l'accès tout de suite, sessions ouvertes comprises."""
        if utilisateur_id == c.utilisateur_id:
            raise ValueError("Un propriétaire ne se retire pas lui-même")
        with ouvrir_session(moteur_acces(self.moteur, c.organisation_id)) as s:
            u = s.get(Utilisateur, utilisateur_id)
            if u is None:
                raise LookupError("Utilisateur introuvable")
            u.actif, u.role_organisation = False, None
            s.execute(delete(Membre).where(Membre.utilisateur_id == u.id))
            s.execute(delete(SessionWeb).where(SessionWeb.utilisateur_id == u.id))

    def journaliser(self, c: Connecte, methode: str, chemin: str, statut: int) -> None:
        with ouvrir_session(moteur_acces(self.moteur, c.organisation_id)) as s:
            s.add(
                JournalAcces(
                    organisation_id=c.organisation_id,
                    utilisateur=c.courriel,
                    entreprise=c.entreprise_id,
                    methode=methode,
                    chemin=chemin[:300],
                    statut=statut,
                )
            )
