"""Application servie à plusieurs organisations.

Chaque requête : identité lue en base, entreprise prise dans la session, droit exigé par la page,
puis pages de l'entreprise servies avec une connexion que PostgreSQL limite à elle.
"""

import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, urlsplit
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markdown_it import MarkdownIt
from sqlalchemy import Engine, select, text
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Match
from starlette.types import Message, Receive, Scope, Send

from repreneuria.apres_rachat.revue import app as revue
from repreneuria.apres_rachat.revue.identite import CLE, IdentitePage
from repreneuria.avant_rachat.format import en_monnaie, k_euros
from repreneuria.avant_rachat.marches import regles
from repreneuria.avant_rachat.screening import LeviersNonValides
from repreneuria.coeur.bdd import moteur_entreprise, ouvrir_session
from repreneuria.coeur.modeles.client import Transport
from repreneuria.coeur.organisation.tables import Role, Unite
from repreneuria.coeur.valeur.parametres import Marche
from repreneuria.donnees.canada.comptes import modele
from repreneuria.echelle import limites
from repreneuria.echelle.acces.comptes import Comptes, Connecte
from repreneuria.echelle.acces.droits import DROITS, PAGES
from repreneuria.echelle.auth.oidc import ConnexionRefusee, ServiceIdentite
from repreneuria.echelle.screening import DemandeCanada, Evaluer, EvaluerCanada
from repreneuria.echelle.suppression import supprimer_entreprise
from repreneuria.echelle.tables import Rapport
from repreneuria.execution.moteur.connecteurs import Connecteur
from repreneuria.execution.moteur.lanceur import Atelier
from repreneuria.execution.validation.pages import brancher
from repreneuria.sops.schema import slug

TAILLE_MAXIMALE = 1_000_000  # octets d'un formulaire
APPLICATIONS_GARDEES = 50
ENTETES = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
        "frame-ancestors 'none'; base-uri 'none'"
    ),
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


@dataclass
class Reglages:
    moteur: Engine
    identite: ServiceIdentite
    adresse: str  # adresse publique, par exemple https://app.exemple.fr
    evaluer: Evaluer
    evaluer_canada: EvaluerCanada | None = None
    racines: Sequence[Path] = ()  # dossiers de fichiers à effacer avec une entreprise
    connecteurs: Callable[[UUID], Mapping[str, Connecteur]] = lambda _: {}
    transport: Transport | None = None
    modele: str = "aucun"
    comptes: Comptes = field(init=False)

    def __post_init__(self) -> None:
        self.comptes = Comptes(self.moteur)

    @property
    def securise(self) -> bool:
        return self.adresse.startswith("https://")

    @property
    def cookie(self) -> str:
        # `__Host-` : le navigateur refuse ce cookie sans HTTPS ou venant d'un sous-domaine.
        return "__Host-session" if self.securise else "session"


class NonConnecte(PermissionError):
    """Aucune session valable."""


def creer_application(r: Reglages) -> FastAPI:
    app = FastAPI(title="Repreneuria", docs_url=None, redoc_url=None, openapi_url=None)
    hote = urlsplit(r.adresse).hostname or "localhost"
    hotes = [hote] if r.securise else [hote, *revue.HOTES]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*hotes, "localhost"])
    gabarits = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "pages"),
        autoescape=True,
        undefined=StrictUndefined,
    )
    gabarits.filters["euros"] = k_euros
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    entreprises: OrderedDict[UUID, FastAPI] = OrderedDict()
    verrou = threading.Lock()

    def page(requete: Request, nom: str, statut: int = 200, **valeurs: Any) -> HTMLResponse:
        communs = {"message": requete.query_params.get("message", ""), "connecte": None}
        contenu = gabarits.get_template(nom).render({**communs, **valeurs})
        return HTMLResponse(contenu, statut)

    def suite(chemin: str, message: str) -> Response:
        return RedirectResponse(f"{chemin}?message={quote(message)}", 303)

    def connecte(requete: Request) -> Connecte:
        jeton = requete.cookies.get(r.cookie, "")
        c = r.comptes.lire(jeton) if jeton else None
        if c is None:
            raise NonConnecte("Se connecter d'abord")
        requete.scope["repreneuria.compte"] = c
        return c

    def exiger(c: Connecte, droit: str) -> None:
        """Droit sur toute l'organisation, et pas seulement sur une entreprise."""
        if c.role_organisation is None or droit not in DROITS[c.role_organisation]:
            raise PermissionError("Votre rôle ne permet pas cette action")

    def active(c: Connecte) -> tuple[UUID, IdentitePage]:
        """L'entreprise de la session, si la personne y a toujours accès."""
        droits = r.comptes.role(c, c.entreprise_id) if c.entreprise_id else None
        if c.entreprise_id is None or droits is None:
            raise LookupError("Choisir d'abord une entreprise")
        return c.entreprise_id, droits

    async def formulaire(requete: Request) -> dict[str, str]:
        return dict(parse_qsl((await requete.body()).decode(), keep_blank_values=True))

    def _application(entreprise_id: UUID) -> FastAPI:
        with verrou:
            if entreprise_id in entreprises:
                entreprises.move_to_end(entreprise_id)
                return entreprises[entreprise_id]
            moteur = moteur_entreprise(r.moteur, entreprise_id)
            pages = revue.creer_app(moteur, entreprise_id, hotes)
            brancher(
                pages,
                Atelier(
                    moteur,
                    entreprise_id,
                    r.connecteurs(entreprise_id),
                    r.transport,
                    r.modele,
                    garde=limites.verifier,
                ),
            )
            entreprises[entreprise_id] = pages
            if len(entreprises) > APPLICATIONS_GARDEES:
                entreprises.popitem(last=False)
            return pages

    # --- barrières communes

    @app.middleware("http")
    async def barriere(requete: Request, suivant: Any) -> Response:
        if requete.method not in ("GET", "HEAD"):
            origine = requete.headers.get("origin")
            if origine is None or urlsplit(origine).netloc != requete.headers.get("host"):
                return HTMLResponse("Requête refusée : origine inconnue", 403)
            taille = requete.headers.get("content-length", "")
            if not taille.isdigit() or int(taille) > TAILLE_MAXIMALE:
                return HTMLResponse("Formulaire trop long", 413)
        reponse: Response = await suivant(requete)
        for nom, valeur in ENTETES.items():
            reponse.headers.setdefault(nom, valeur)
        if r.securise:
            reponse.headers["Strict-Transport-Security"] = "max-age=31536000"
        c = requete.scope.get("repreneuria.compte")
        if isinstance(c, Connecte):
            await run_in_threadpool(
                r.comptes.journaliser,
                c,
                requete.method,
                requete.url.path,
                reponse.status_code,
            )
        return reponse

    @app.exception_handler(NonConnecte)
    async def non_connecte(requete: Request, erreur: Exception) -> Response:
        if requete.method == "GET":
            return RedirectResponse("/connexion", 303)
        return page(requete, "erreur.html", 401, message="Session expirée : se reconnecter")

    @app.exception_handler(ConnexionRefusee)
    @app.exception_handler(PermissionError)
    async def refus(requete: Request, erreur: Exception) -> Response:
        return page(requete, "erreur.html", 403, message=str(erreur))

    @app.exception_handler(ValueError)
    @app.exception_handler(LookupError)
    @app.exception_handler(RuntimeError)
    async def erreur_lisible(requete: Request, erreur: Exception) -> Response:
        statut = 404 if isinstance(erreur, LookupError) else 400
        return page(requete, "erreur.html", statut, message=str(erreur).strip("'\""))

    # --- sans identité

    @app.get("/sante")
    def sante() -> Response:
        with ouvrir_session(r.moteur) as s:
            s.execute(text("SELECT 1"))
        return Response("ok", media_type="text/plain")

    @app.get("/connexion")
    def connexion(requete: Request) -> Response:
        return page(requete, "connexion.html", sortie=None)

    @app.get("/connexion/partir")
    def partir() -> Response:
        depart = r.identite.depart()
        r.comptes.retenir_depart(depart)
        reponse = RedirectResponse(depart.adresse, 303)
        # Lie le retour à ce navigateur : un lien de retour envoyé par un autre ne marche pas.
        reponse.set_cookie(
            "etat",
            depart.etat,
            max_age=600,
            httponly=True,
            samesite="lax",
            secure=r.securise,
            path="/connexion",
        )
        return reponse

    @app.get("/connexion/retour")
    def retour(requete: Request, code: str = "", state: str = "") -> Response:
        if not code or not state or requete.cookies.get("etat") != state:
            raise ConnexionRefusee("Connexion interrompue : recommencer")
        nonce, verificateur = r.comptes.reprendre_depart(state)
        jeton = r.comptes.ouvrir(r.identite.arrivee(code, nonce, verificateur))
        reponse = RedirectResponse("/entreprises", 303)
        reponse.set_cookie(
            r.cookie, jeton, httponly=True, samesite="lax", secure=r.securise, path="/"
        )
        reponse.delete_cookie("etat", path="/connexion")
        return reponse

    # --- organisation

    @app.post("/deconnexion")
    def deconnexion(requete: Request) -> Response:
        connecte(requete)
        r.comptes.fermer(requete.cookies[r.cookie])
        sortie = r.identite.adresse_de_sortie(f"{r.adresse}/connexion")
        reponse = page(requete, "connexion.html", sortie=sortie)
        reponse.delete_cookie(r.cookie, path="/", secure=r.securise, httponly=True)
        return reponse

    @app.get("/entreprises")
    def lister(requete: Request) -> Response:
        c = connecte(requete)
        droits = DROITS[c.role_organisation] if c.role_organisation else frozenset()
        return page(
            requete,
            "entreprises.html",
            connecte=c,
            entreprises=r.comptes.entreprises(c),
            peut_evaluer="evaluer" in droits,
            canada=r.evaluer_canada is not None,
            modele_comptes=modele((date.today().year - 1, date.today().year - 2)),
            peut_administrer="administrer" in droits,
        )

    @app.post("/entreprises/choisir")
    async def choisir(requete: Request) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            c = connecte(requete)
            entreprise = UUID(donnees.get("entreprise", ""))
            r.comptes.choisir(requete.cookies[r.cookie], c, entreprise)
            droits = r.comptes.role(c, entreprise)
            assert droits is not None
            if "revoir" in droits.droits:
                return RedirectResponse("/", 303)
            chemin = "/validations" if "decider" in droits.droits else "/rapports"
            return RedirectResponse(chemin, 303)

        return await run_in_threadpool(traiter)

    @app.post("/entreprises/supprimer")
    async def supprimer(requete: Request) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            c = connecte(requete)
            exiger(c, "administrer")
            identifiant = UUID(donnees.get("entreprise", ""))
            supprimer_entreprise(
                r.moteur,
                c.organisation_id,
                identifiant,
                donnees.get("confirmation", ""),
                list(r.racines),
            )
            with verrou:
                entreprises.pop(identifiant, None)
            return suite("/entreprises", "Entreprise supprimée")

        return await run_in_threadpool(traiter)

    @app.post("/screening")
    async def evaluer(requete: Request) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            c = connecte(requete)
            exiger(c, "evaluer")
            valide_par = c.nom if donnees.get("leviers") == "valides" else None
            champs: dict[str, str]
            try:
                if donnees.get("marche") == "canada":
                    if r.evaluer_canada is None:
                        raise LookupError("Le marché canadien n'est pas ouvert ici")
                    noms = ("nom", "scian", "province", "comptes")
                    champs = {"marche": "canada", **{n: donnees.get(n, "").strip() for n in noms}}
                    demande = DemandeCanada(
                        nom=champs["nom"],
                        scian=champs["scian"] or None,
                        province=champs["province"] or None,
                        comptes=champs["comptes"],
                    )
                    identifiant = r.evaluer_canada(r.moteur, c.organisation_id, demande, valide_par)
                else:
                    champs = {"siren": donnees.get("siren", "").replace(" ", "")}
                    identifiant = r.evaluer(
                        r.moteur, c.organisation_id, champs["siren"], valide_par
                    )
            except LeviersNonValides as erreur:
                # Rien n'est simulé avant qu'un humain ait relu les leviers.
                marche: Marche = "canada" if "marche" in champs else "france"
                with en_monnaie(regles(marche).monnaie):
                    return page(
                        requete, "leviers.html", connecte=c, champs=champs, leviers=erreur.leviers
                    )
            r.comptes.choisir(requete.cookies[r.cookie], c, identifiant)
            return suite("/rapports", "Rapport prêt")

        return await run_in_threadpool(traiter)

    @app.get("/rapports")
    def rapports(requete: Request) -> Response:
        c = connecte(requete)
        entreprise, droits = active(c)
        if "consulter" not in droits.droits:
            raise PermissionError("Votre rôle ne permet pas de lire les rapports")
        with ouvrir_session(moteur_entreprise(r.moteur, entreprise)) as s:
            lus = s.scalars(
                select(Rapport)
                .where(Rapport.entreprise_id == entreprise)
                .order_by(Rapport.cree_le.desc())
            )
            # `html: False` : une balise glissée dans un rapport s'affiche, elle ne s'exécute pas.
            contenus = [(x.titre, x.auteur, markdown.render(x.contenu)) for x in lus]
        return page(requete, "rapports.html", connecte=c, rapports=contenus)

    @app.get("/utilisateurs")
    def utilisateurs(requete: Request) -> Response:
        c = connecte(requete)
        exiger(c, "administrer")
        choix = []
        for identifiant, nom, _ in r.comptes.entreprises(c):
            with ouvrir_session(moteur_entreprise(r.moteur, identifiant)) as s:
                roles = s.scalars(select(Role.intitule).order_by(Role.intitule)).all()
                unites = s.execute(select(Unite.id, Unite.nom).order_by(Unite.nom)).all()
            choix.append((identifiant, nom, [(slug(x), x) for x in roles], unites))
        return page(
            requete,
            "utilisateurs.html",
            connecte=c,
            utilisateurs=r.comptes.utilisateurs(c),
            choix=choix,
        )

    @app.post("/utilisateurs")
    async def inviter(requete: Request) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            c = connecte(requete)
            exiger(c, "administrer")
            role = donnees.get("role", "")
            entreprise = donnees.get("entreprise", "")
            metier, unite = donnees.get("role_metier", ""), donnees.get("unite", "")
            r.comptes.inviter(
                c.organisation_id,
                donnees.get("courriel", ""),
                donnees.get("nom", ""),
                role,  # type: ignore[arg-type]
                UUID(entreprise) if entreprise else None,
                f"role:{metier}" if metier and role == "valideur" else None,
                UUID(unite) if unite and role == "analyste" else None,
            )
            return suite("/utilisateurs", "Accès enregistré")

        return await run_in_threadpool(traiter)

    @app.post("/utilisateurs/{identifiant}/retirer")
    async def retirer(requete: Request, identifiant: UUID) -> Response:
        def traiter() -> Response:
            c = connecte(requete)
            exiger(c, "administrer")
            r.comptes.retirer(c, identifiant)
            return suite("/utilisateurs", "Accès retiré")

        return await run_in_threadpool(traiter)

    # --- pages d'une entreprise

    def _page_demandee(pages: FastAPI, portee: Scope) -> str | None:
        """Modèle de chemin de la page visée, tel qu'écrit dans le tableau des droits."""
        for route in pages.routes:
            trouve, _ = route.matches(portee)
            if trouve == Match.FULL:
                return str(getattr(route, "path", ""))
        return None

    async def entreprise(portee: Scope, recevoir: Receive, envoyer: Send) -> None:
        requete = Request(portee, recevoir)
        c = await run_in_threadpool(connecte, requete)
        try:
            identifiant, droits = await run_in_threadpool(active, c)
        except LookupError:
            await RedirectResponse("/entreprises", 303)(portee, recevoir, envoyer)
            return
        pages = await run_in_threadpool(_application, identifiant)
        interne = {**portee, "app": pages, "root_path": "", CLE: droits}
        chemin = _page_demandee(pages, interne)
        if chemin is None:
            raise LookupError("Page introuvable")
        droit = PAGES.get((portee["method"], chemin))
        if droit is None or droit not in droits.droits:
            raise PermissionError("Votre rôle ne permet pas cette action")
        await pages(interne, recevoir, envoyer)

    async def repartir(portee: Scope, recevoir: Receive, envoyer: Send) -> None:
        """Les erreurs des barrières se rendent ici : une page déjà commencée n'est plus touchée."""
        commencee = False

        async def suivre(message: Message) -> None:
            nonlocal commencee
            commencee = commencee or message["type"] == "http.response.start"
            await envoyer(message)

        try:
            await entreprise(portee, recevoir, suivre)
        except (PermissionError, LookupError) as erreur:
            if commencee:
                raise
            requete = Request(portee, recevoir)
            if isinstance(erreur, NonConnecte):
                reponse = await non_connecte(requete, erreur)
            elif isinstance(erreur, LookupError):
                reponse = await erreur_lisible(requete, erreur)
            else:
                reponse = await refus(requete, erreur)
            await reponse(portee, recevoir, envoyer)

    app.mount("/", repartir)
    app.state.application = _application
    return app
