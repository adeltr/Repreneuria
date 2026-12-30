"""Commandes `repreneuria echelle` : servir l'application, créer un client, préparer la base.

Elles se lancent sur le serveur, avec le compte propriétaire de la base (`DATABASE_URL`), sauf
`servir`, qui prend un compte sans droits propres.
"""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
from uuid import UUID

import typer
import uvicorn
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from repreneuria.coeur import bdd
from repreneuria.coeur.organisation.tables import Entreprise, Organisation
from repreneuria.echelle.acces.comptes import Comptes
from repreneuria.echelle.app import Reglages, creer_application
from repreneuria.echelle.auth.oidc import ServiceIdentite
from repreneuria.echelle.exemple import joindre_rapports, preparer_exemple
from repreneuria.echelle.screening import evaluer_au_canada, evaluer_cible
from repreneuria.erreurs_cli import erreurs_lisibles

app = typer.Typer(no_args_is_help=True, help="Plusieurs clients : comptes, serveur, limites.")
UTILISATEUR_WEB = "repreneuria_web"
NEGOCE = Path("donnees_test/negoce")
SIREN_EXEMPLE = "000000000"
FICHIERS = Path(os.environ.get("DOSSIER_FICHIERS", "."))


def _variable(nom: str) -> str:
    valeur = os.environ.get(nom, "").strip()
    if not valeur:
        raise bdd.ConfigurationManquante(f"{nom} n'est pas définie (voir docs/exploitation.md)")
    return valeur


def _organisation(s: Session, nom: str) -> Organisation:
    o = s.scalars(select(Organisation).where(Organisation.nom == nom)).one_or_none()
    if o is None:
        raise LookupError(f"Organisation inconnue : {nom}")
    return o


@app.command("preparer-base")
def preparer_base() -> None:
    """Applique les migrations et crée le compte de l'application. Rejouable."""
    with erreurs_lisibles():
        secret = _variable("MOT_DE_PASSE_WEB")
        bdd.migrer()
        moteur = bdd.creer_moteur()
        with moteur.begin() as c:
            existe = c.execute(
                text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": UTILISATEUR_WEB}
            ).scalar()
            # Un mot de passe ne se passe pas en paramètre d'une instruction de rôle.
            litteral = c.execute(text("SELECT quote_literal(:s)"), {"s": secret}).scalar()
            verbe = "ALTER" if existe else "CREATE"
            # NOINHERIT : sans `SET ROLE`, ce compte ne peut rien lire du tout.
            c.exec_driver_sql(
                f"{verbe} ROLE {UTILISATEUR_WEB} LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS "
                f"PASSWORD {str(litteral).replace('%', '%%')}"
            )
            c.exec_driver_sql(f"GRANT {bdd.ROLE_ENTREPRISE}, {bdd.ROLE_ACCES} TO {UTILISATEUR_WEB}")
            base = c.execute(text("SELECT quote_ident(current_database())")).scalar()
            c.exec_driver_sql(f"GRANT CONNECT ON DATABASE {base} TO {UTILISATEUR_WEB}")
        moteur.dispose()
    typer.echo("Base prête")


@app.command("creer-organisation")
def creer_organisation(
    nom: str,
    proprietaire: Annotated[str, typer.Option(help="Nom du premier propriétaire.")],
    courriel: Annotated[str, typer.Option(help="Son courriel, vérifié à la connexion.")],
    si_absente: Annotated[bool, typer.Option(help="Ne rien faire si elle existe.")] = False,
) -> None:
    """Crée un client et invite son premier propriétaire."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as s:
            connue = select(Organisation.id).where(Organisation.nom == nom)
            if si_absente and s.scalars(connue).first():
                typer.echo("Organisation déjà créée")
                return
            o = Organisation(nom=nom)
            s.add(o)
            s.flush()
            identifiant = o.id
        Comptes(moteur).inviter(identifiant, courriel, proprietaire, "proprietaire")
        moteur.dispose()
    typer.echo(f"Organisation {identifiant} créée. {proprietaire} peut se connecter")


@app.command("limiter")
def limiter(
    organisation: str,
    executions: Annotated[int | None, typer.Option(min=0, help="Par mois. Vide : sans.")] = None,
    budget: Annotated[float | None, typer.Option(min=0, help="Euros de modèles par mois.")] = None,
) -> None:
    """Fixe les limites mensuelles d'une organisation."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as s:
            o = s.scalars(
                select(Organisation).where(Organisation.nom == organisation)
            ).one_or_none()
            if o is None:
                raise LookupError(f"Organisation inconnue : {organisation}")
            o.executions_mois_max, o.budget_modeles_mois_eur = executions, budget
        moteur.dispose()
    typer.echo("Limites enregistrées")


@app.command("rattacher")
def rattacher(entreprise: UUID, organisation: str) -> None:
    """Confie à une organisation une entreprise créée en ligne de commande."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as s:
            o = s.scalars(
                select(Organisation).where(Organisation.nom == organisation)
            ).one_or_none()
            e = s.get(Entreprise, entreprise)
            if o is None or e is None:
                raise LookupError("Organisation ou entreprise inconnue")
            if e.organisation_id not in (None, o.id):
                raise ValueError("Cette entreprise appartient déjà à une autre organisation")
            e.organisation_id = o.id
        moteur.dispose()
    typer.echo("Entreprise rattachée")


@app.command("exemple")
def exemple(organisation: str) -> None:
    """Ajoute l'entreprise simulée à une organisation, pour visiter l'application."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        # Le parcours enregistre au fil de l'eau : la session reste ouverte jusqu'au bout.
        with Session(moteur) as s, TemporaryDirectory() as sortie:
            o = _organisation(s, organisation)
            deja = s.scalars(
                select(Entreprise.id).where(
                    Entreprise.organisation_id == o.id, Entreprise.siren == SIREN_EXEMPLE
                )
            ).first()
            if deja is None:
                identifiant = preparer_exemple(s, NEGOCE, Path(sortie))
                joindre_rapports(s, identifiant, NEGOCE)
                s.get_one(Entreprise, identifiant).organisation_id = o.id
                s.commit()
        moteur.dispose()
    typer.echo("Entreprise simulée prête" if deja is None else "Entreprise simulée déjà présente")


def reglages() -> Reglages:
    adresse = _variable("ADRESSE_PUBLIQUE").rstrip("/")
    if not adresse.startswith(("https://", "http://localhost")):
        raise ValueError("ADRESSE_PUBLIQUE commence par https:// (http:// pour localhost seul)")
    return Reglages(
        moteur=bdd.creer_moteur(),
        identite=ServiceIdentite(
            emetteur=_variable("OIDC_EMETTEUR"),
            client_id=_variable("OIDC_CLIENT"),
            secret=_variable("OIDC_SECRET"),
            retour=f"{adresse}/connexion/retour",
            interne=os.environ.get("OIDC_INTERNE", "").strip() or None,
        ),
        adresse=adresse,
        evaluer=evaluer_cible(FICHIERS / "cache/externe"),
        evaluer_canada=evaluer_au_canada(FICHIERS / "cache/externe"),
        racines=[FICHIERS / "pilotes", FICHIERS / "dossiers"],
    )


@app.command("servir")
def servir(
    hote: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1024, max=65535)] = 8000,
) -> None:
    """Sert l'application. Toujours derrière un serveur HTTPS, sauf en local."""
    with erreurs_lisibles():
        r = reglages()
        with r.moteur.connect() as c:
            puissant = c.execute(
                text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
            ).scalar()
        if puissant and r.securise:
            raise ValueError("Se connecter avec repreneuria_web, pas avec un compte administrateur")
    uvicorn.run(
        creer_application(r), host=hote, port=port, log_level="warning", server_header=False
    )
