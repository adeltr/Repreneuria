"""Pages web de la revue humaine d'une entreprise.

Seules (`ontologie revoir`), elles sont mono-utilisateur et locales. `echelle` les sert derrière
une connexion, et pose alors l'identité de la personne (`identite.py`)."""

from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, urlsplit
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy import Engine, inspect
from sqlalchemy.exc import DBAPIError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from repreneuria.apres_rachat.revue import service as sv
from repreneuria.apres_rachat.revue.identite import identite
from repreneuria.apres_rachat.tables import Contradiction, Observation, Passage
from repreneuria.avant_rachat.format import k_euros
from repreneuria.coeur import bdd
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Fait,
    JournalValidation,
    Outil,
    Role,
    Tache,
    Unite,
)
from repreneuria.donnees.systemes.tables import Document
from repreneuria.sops.registre import RegistreSops, SopInvalide, lire_strict
from repreneuria.sops.schema import slug

HOTES = ["localhost", "127.0.0.1", "testserver"]
JOURNAL_MAX = 500
_NATURES = {
    "document": "Document",
    "entretien": "Entretien",
    "questionnaire": "Questionnaire",
    "systeme": "Export",
    "referentiel": "Référentiel",
    "modele": "Modèle",
    "saisie": "Saisie humaine",
}


def _nature(source: str) -> str:
    genre, _, detail = source.partition(":")
    nom = _NATURES.get(genre, genre)
    return f"{nom} {detail}" if genre == "systeme" else nom


def _saisie(valeur: float | None) -> str:
    return "" if valeur is None else f"{round(valeur, 1):.10g}".replace(".", ",")


def _entier(valeur: float | None) -> str:
    return "—" if valeur is None else f"{valeur:,.0f}".replace(",", "\u202f")


def _est_une_regle_violee(erreur: DBAPIError) -> bool:
    """Classe 23 de PostgreSQL : unicité, borne ou lien. Le reste est une vraie panne."""
    details = erreur.orig.args[0] if erreur.orig and erreur.orig.args else None
    return isinstance(details, dict) and str(details.get("C", "")).startswith("23")


def _role(reference: str, intitules: Mapping[str, str]) -> str:
    cle = reference.removeprefix("role:")
    return intitules.get(cle, cle.replace("-", " ").capitalize())


def _gabarits() -> Environment:
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "pages"),
        autoescape=True,
        undefined=StrictUndefined,
    )
    env.filters.update(euros=k_euros, nature=_nature, saisie=_saisie, entier=_entier, role=_role)
    return env


def _nombre(texte: str, libelle: str) -> float:
    propre = texte.replace("\u202f", "").replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        nombre = float(propre)
    except ValueError:
        raise ValueError(f"« {libelle} » attend un nombre : {texte!r}") from None
    if nombre != nombre or abs(nombre) == float("inf"):
        raise ValueError(f"« {libelle} » attend un nombre fini")
    return nombre


def lire_champs(
    type_fait: str, formulaire: Mapping[str, str], depot: Depot, actuel: Fait | None = None
) -> dict[str, Any]:
    """Un nombre affiché arrondi et laissé tel quel n'est pas une correction."""
    champs: dict[str, Any] = {}
    for nom, libelle, nature in sv.CHAMPS[type_fait]:
        if nom not in formulaire:
            continue
        brut = formulaire[nom].strip()
        if actuel and nature in ("nombre", "entier") and brut == _saisie(getattr(actuel, nom)):
            continue
        valeur: Any = brut or None
        if brut and nature in ("nombre", "entier"):
            valeur = _nombre(brut, libelle)
            valeur = int(valeur) if nature == "entier" else valeur
        elif brut and nature == "oui_non":
            valeur = brut == "oui"
        elif brut and nature in sv.TABLES:
            valeur = depot.obtenir(sv.TABLES[nature], UUID(brut)).id
        if valeur is None and nom in sv.OBLIGATOIRES:
            raise ValueError(f"« {libelle} » est obligatoire")
        champs[nom] = valeur
    if champs.get("capture_confirmee", False) is None:
        champs["capture_confirmee"] = False
    if type_fait == "personne" and champs.get("est_personne_cle", False) is None:
        champs["est_personne_cle"] = False
    return champs


@dataclass(frozen=True)
class Pages:
    ouvrir: Callable[[], Any]
    page: Callable[..., HTMLResponse]
    suite: Callable[[str, str, str], Response]
    formulaire: Callable[[Request], Awaitable[dict[str, str]]]


def creer_app(moteur: Engine, entreprise_id: UUID, hotes: Sequence[str] = tuple(HOTES)) -> FastAPI:
    app = FastAPI(title="Revue", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hotes))
    gabarits = _gabarits()

    @contextmanager
    def ouvrir() -> Iterator[sv.Revue]:
        with bdd.ouvrir_session(moteur) as session:
            depot = Depot(session, entreprise_id)
            depot.entreprise()
            yield sv.Revue(session, depot)

    def page(
        requete: Request, revue: sv.Revue, nom: str, statut: int = 200, **valeurs: Any
    ) -> HTMLResponse:
        connecte = identite(requete.scope)
        communs = {
            "connecte": connecte,
            "peut": lambda droit: connecte is None or droit in connecte.droits,
            "entreprise": revue.depot.entreprise(),
            "base": "",
            "message": requete.query_params.get("message", ""),
            "auteur": unquote(requete.cookies.get("auteur", "")),
            "execution": getattr(app.state, "execution", False),
        }
        contenu = gabarits.get_template(nom).render({**communs, **valeurs})
        return HTMLResponse(contenu, statut)

    def suite(chemin: str, message: str, auteur: str) -> Response:
        reponse = RedirectResponse(f"{chemin}?message={quote(message)}", 303)
        reponse.set_cookie("auteur", quote(auteur), samesite="strict", httponly=True)
        return reponse

    async def formulaire(requete: Request) -> dict[str, str]:
        donnees = dict(parse_qsl((await requete.body()).decode(), keep_blank_values=True))
        if connecte := identite(requete.scope):
            # Le nom vient de la connexion : celui d'un formulaire peut être inventé.
            donnees["auteur"] = connecte.nom
        return donnees

    def dans_son_unite(requete: Request, revue: sv.Revue, fait: Fait) -> None:
        connecte = identite(requete.scope)
        if connecte is None or connecte.unite_id is None:
            return
        if fait.id not in {e.fait.id for e in revue.file(None, connecte.unite_id)}:
            raise LookupError("Ce fait n'est pas à revoir dans votre unité")

    def unite_imposee(requete: Request, demandee: str) -> str:
        connecte = identite(requete.scope)
        return str(connecte.unite_id) if connecte and connecte.unite_id else demandee

    @app.middleware("http")
    async def meme_origine(requete: Request, suivant: Any) -> Response:
        """Un autre site ouvert dans le navigateur ne doit rien pouvoir valider ici."""
        if requete.method == "POST":
            origine = requete.headers.get("origin")
            if origine is None or urlsplit(origine).netloc != requete.headers.get("host"):
                return HTMLResponse("Requête refusée : origine inconnue", 403)
        reponse: Response = await suivant(requete)
        reponse.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'"
        )
        reponse.headers["Cache-Control"] = "no-store"
        return reponse

    @app.exception_handler(ValueError)
    @app.exception_handler(PermissionError)
    @app.exception_handler(RuntimeError)
    @app.exception_handler(LookupError)
    @app.exception_handler(DBAPIError)
    async def erreur_lisible(requete: Request, erreur: Exception) -> HTMLResponse:
        texte = str(erreur)
        if isinstance(erreur, DBAPIError):
            if not _est_une_regle_violee(erreur):
                raise erreur
            texte = "Cette valeur n'est pas admise par l'ontologie."

        def rendre() -> HTMLResponse:
            with ouvrir() as revue:
                statut = 404 if isinstance(erreur, LookupError) else 400
                return page(requete, revue, "base.html", statut, message=texte)

        return await run_in_threadpool(rendre)

    def _file(
        requete: Request, revue: sv.Revue, type_fait: str, unite: str, **valeurs: Any
    ) -> HTMLResponse:
        unite_id = UUID(unite) if unite else None
        defauts: dict[str, Any] = {"apercu": None, "confiance": 90, "impact": 50000}
        return page(
            requete,
            revue,
            "file.html",
            elements=revue.file(type_fait or None, unite_id),
            noms=sv.NOMS,
            unites=revue.depot.lister(Unite, ["propose", "valide"]),
            type=type_fait,
            unite=unite_id,
            contredits={c.fait_id for c in revue.contradictions()},
            **{**defauts, **valeurs},
        )

    @app.get("/")
    def file(requete: Request, type: str = "", unite: str = "") -> HTMLResponse:
        with ouvrir() as revue:
            return _file(requete, revue, type, unite_imposee(requete, unite))

    @app.post("/lot")
    async def lot(requete: Request) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            with ouvrir() as revue:
                confiance = _nombre(donnees["confiance"], "Confiance")
                impact = _nombre(donnees["impact"], "Impact")
                type_fait = donnees.get("type", "")
                unite = unite_imposee(requete, donnees.get("unite", ""))
                elements = revue.lot(
                    confiance / 100, impact, type_fait or None, UUID(unite) if unite else None
                )
                # Toujours montré avant d'être validé
                if donnees.get("etape") != "valider":
                    return _file(
                        requete,
                        revue,
                        type_fait,
                        unite,
                        apercu=elements,
                        confiance=f"{confiance:g}",
                        impact=f"{impact:.0f}",
                        auteur=donnees.get("auteur", ""),
                    )
                for e in elements:
                    revue.valider(e.fait, donnees["auteur"])
                return suite("/", f"{len(elements)} faits validés", donnees["auteur"])

        return await run_in_threadpool(traiter)

    def _page_fait(
        requete: Request, revue: sv.Revue, type_fait: str, fait: Fait | None
    ) -> HTMLResponse:
        if type_fait not in sv.CHAMPS:
            raise LookupError(f"Type de fait inconnu : {type_fait}")
        choix = {
            nom: sorted(
                ((x.id, sv.titre(x)) for x in revue.depot.lister(table, ["propose", "valide"])),
                key=lambda x: x[1],
            )
            for nom, table in sv.TABLES.items()
            if any(c[2] == nom for c in sv.CHAMPS[type_fait])
        }
        passages = {p.id for p in revue.depot.lister(Passage)} if fait else set()
        outils = {o.id: o.nom for o in revue.depot.lister(Outil)}
        temps = revue.temps(fait) if isinstance(fait, Tache) else []
        appuis = revue.appuis(fait) if fait else []
        return page(
            requete,
            revue,
            "fait.html",
            fait={c.key: getattr(fait, c.key) for c in inspect(type(fait)).column_attrs}
            if fait
            else None,
            titre=sv.titre(fait) if fait else f"Ajouter : {sv.NOMS[type_fait]}",
            nom_type=sv.NOMS[type_fait],
            champs=sv.CHAMPS[type_fait],
            obligatoires=sv.OBLIGATOIRES,
            choix=choix,
            est_tache=type_fait == "tache",
            part=sum(a.part_temps for a in temps) * 100 if temps else None,
            outils=[outils[x.outil_id] for x in revue.outils(fait)]
            if isinstance(fait, Tache)
            else [],
            contradictions=[c for c in revue.contradictions() if fait and c.fait_id == fait.id],
            appuis=[
                {
                    "id": o.id,
                    "source": o.source,
                    "citation": o.citation,
                    "confiance": o.confiance,
                    "lien": bool(passages) and o.source.startswith(("document:", "entretien:")),
                }
                for o in appuis
            ],
        )

    @app.get("/fait/{type_fait}/{identifiant}")
    def voir(requete: Request, type_fait: str, identifiant: UUID) -> HTMLResponse:
        with ouvrir() as revue:
            fait = revue.obtenir(type_fait, identifiant)
            dans_son_unite(requete, revue, fait)
            return _page_fait(requete, revue, type_fait, fait)

    @app.post("/fait/{type_fait}/{identifiant}")
    async def decider(requete: Request, type_fait: str, identifiant: UUID) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            with ouvrir() as revue:
                fait, auteur = revue.obtenir(type_fait, identifiant), donnees.get("auteur", "")
                dans_son_unite(requete, revue, fait)
                nom = sv.titre(fait)
                action = donnees.get("action")
                temps = revue.temps(fait) if isinstance(fait, Tache) else []
                affichee = _saisie(sum(a.part_temps for a in temps) * 100 if temps else None)
                if action == "valider":
                    revue.valider(fait, auteur)
                elif action == "rejeter":
                    revue.rejeter(fait, auteur)
                elif action == "corriger":
                    revue.corriger(fait, auteur, lire_champs(type_fait, donnees, revue.depot, fait))
                    part = donnees.get("part_temps", "").strip()
                    if isinstance(fait, Tache) and part and part != affichee:
                        revue.corriger_temps(fait, _nombre(part, "Part du temps") / 100, auteur)
                else:
                    raise ValueError("Action inconnue")
                fini = {"valider": "validé", "rejeter": "rejeté", "corriger": "corrigé"}[action]
                return suite("/", f"« {nom} » : {fini}", auteur)

        return await run_in_threadpool(traiter)

    @app.get("/ajouter/{type_fait}")
    def nouveau(requete: Request, type_fait: str) -> HTMLResponse:
        with ouvrir() as revue:
            return _page_fait(requete, revue, type_fait, None)

    @app.post("/ajouter/{type_fait}")
    async def ajouter(requete: Request, type_fait: str) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            with ouvrir() as revue:
                if type_fait not in sv.TABLES:
                    raise LookupError(f"Type de fait inconnu : {type_fait}")
                auteur = donnees.get("auteur", "")
                fait = sv.TABLES[type_fait](**lire_champs(type_fait, donnees, revue.depot))
                revue.ajouter(fait, auteur)
                if isinstance(fait, Tache) and (part := donnees.get("part_temps", "").strip()):
                    revue.corriger_temps(fait, _nombre(part, "Part du temps") / 100, auteur)
                return suite("/", f"« {sv.titre(fait)} » : ajouté", auteur)

        return await run_in_threadpool(traiter)

    def _passage(depot: Depot, source: str) -> Passage | None:
        document, _, rang = source.partition(":")[2].partition("#")
        return next(
            (
                p
                for p in depot.lister(Passage)
                if str(p.document_id) == document and str(p.rang) == rang
            ),
            None,
        )

    def _page_passage(
        requete: Request, revue: sv.Revue, passage: Passage | None, citation: str
    ) -> HTMLResponse:
        if passage is None:
            raise LookupError("Passage introuvable")
        avant, cite, apres = passage.texte.partition(citation) if citation else ("", "", "")
        return page(
            requete,
            revue,
            "source.html",
            document=revue.depot.obtenir(Document, passage.document_id),
            passage=passage,
            avant=avant if cite else passage.texte,
            cite=cite,
            apres=apres,
        )

    @app.get("/source/{observation_id}")
    def source(requete: Request, observation_id: UUID) -> HTMLResponse:
        with ouvrir() as revue:
            o = revue.depot.obtenir(Observation, observation_id)
            return _page_passage(requete, revue, _passage(revue.depot, o.source), o.citation)

    @app.get("/passage/{passage_id}")
    def lire(requete: Request, passage_id: UUID) -> HTMLResponse:
        with ouvrir() as revue:
            return _page_passage(requete, revue, revue.depot.obtenir(Passage, passage_id), "")

    @app.get("/contradictions")
    def contradictions(requete: Request) -> HTMLResponse:
        with ouvrir() as revue:
            liens = {f"{p.document_id}#{p.rang}": str(p.id) for p in revue.depot.lister(Passage)}

            def decrire(c: Contradiction) -> dict[str, Any]:
                return {
                    "id": c.id,
                    "objet": c.objet,
                    "entite": c.entite,
                    "fait_id": c.fait_id,
                    "versions": [
                        {**v, "lien": liens.get(v["source"].partition(":")[2])} for v in c.versions
                    ],
                }

            return page(
                requete,
                revue,
                "contradictions.html",
                ouvertes=[decrire(c) for c in revue.contradictions()],
                tranchees=revue.contradictions("tranchee"),
            )

    @app.post("/contradictions/{identifiant}")
    async def trancher(requete: Request, identifiant: UUID) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            with ouvrir() as revue:
                auteur = donnees.get("auteur", "")
                c = revue.depot.obtenir(Contradiction, identifiant)
                revue.trancher(c, donnees.get("decision", ""), auteur)
                return suite("/contradictions", "Décision enregistrée", auteur)

        return await run_in_threadpool(traiter)

    @app.get("/organisation")
    def organisation(requete: Request) -> HTMLResponse:
        with ouvrir() as revue:
            roles = revue.depot.lister(Role, ["propose", "valide"])
            connus = {r.id for r in roles}
            enfants: dict[UUID | None, list[Role]] = defaultdict(list)
            for r in roles:
                enfants[r.superieur_id if r.superieur_id in connus else None].append(r)
            return page(
                requete,
                revue,
                "organisation.html",
                racines=enfants[None],
                enfants=enfants,
                outils=revue.depot.lister(Outil, ["propose", "valide"]),
            )

    @app.get("/role/{identifiant}")
    def role(requete: Request, identifiant: UUID) -> HTMLResponse:
        with ouvrir() as revue:
            r = revue.depot.obtenir(Role, identifiant)
            outils = {o.id: o.nom for o in revue.depot.lister(Outil)}
            taches = [
                {
                    "fait": t,
                    "part": sum(a.part_temps for a in revue.temps(t)),
                    "outils": [outils[x.outil_id] for x in revue.outils(t)],
                }
                for t in revue.depot.lister(Tache, ["propose", "valide"])
                if t.role_id == r.id
            ]
            total = sum(float(str(t["part"])) for t in taches)
            return page(requete, revue, "role.html", role=r, taches=taches, total=total)

    @app.get("/sops")
    def sops(requete: Request) -> HTMLResponse:
        with ouvrir() as revue:
            liste = RegistreSops(revue.session, revue.depot).dernieres()
            return page(requete, revue, "sops.html", sops=liste)

    def _page_sop(
        requete: Request,
        revue: sv.Revue,
        identifiant: UUID,
        saisi: str | None = None,
        erreurs: tuple[str, ...] = (),
    ) -> HTMLResponse:
        registre = RegistreSops(revue.session, revue.depot)
        version = registre.obtenir(identifiant)
        contenu = saisi if saisi is not None else version.contenu
        sop, problemes = None, list(erreurs)
        try:
            sop = lire_strict(contenu)
            problemes = problemes or registre.problemes(sop)
        except SopInvalide as erreur:
            problemes = list(erreur.problemes)
        return page(
            requete,
            revue,
            "sop.html",
            400 if saisi is not None else 200,
            version=version,
            contenu=contenu,
            sop=sop,
            problemes=problemes,
            derniere=version in registre.dernieres(),
            roles={slug(r.intitule): r.intitule for r in revue.depot.lister(Role)},
        )

    @app.get("/sops/{identifiant}")
    def sop(requete: Request, identifiant: UUID) -> HTMLResponse:
        with ouvrir() as revue:
            return _page_sop(requete, revue, identifiant)

    @app.post("/sops/{identifiant}")
    async def decider_sop(requete: Request, identifiant: UUID) -> Response:
        donnees = await formulaire(requete)

        def traiter() -> Response:
            with ouvrir() as revue:
                registre = RegistreSops(revue.session, revue.depot)
                version, auteur = registre.obtenir(identifiant), donnees.get("auteur", "")
                if donnees.get("action") == "valider":
                    # Ce qui se valide est la version enregistrée, pas un texte modifié à l'écran.
                    if donnees.get("contenu", "").split() != version.contenu.split():
                        raise ValueError("Texte modifié : enregistrer d'abord une nouvelle version")
                    registre.valider(version, auteur)
                    return suite("/sops", f"« {version.nom} » : validée", auteur)
                if donnees.get("action") != "enregistrer":
                    raise ValueError("Action inconnue")
                try:
                    nouvelle = lire_strict(donnees.get("contenu", ""))
                    if nouvelle.sop != version.nom:
                        raise SopInvalide(["Le nom d'une SOP ne change pas entre deux versions"])
                except SopInvalide as erreur:
                    # La saisie n'est pas perdue : elle revient avec ce qu'il faut corriger.
                    return _page_sop(
                        requete, revue, identifiant, donnees.get("contenu", ""), erreur.problemes
                    )
                creee = registre.deposer(nouvelle, auteur)
                return suite(f"/sops/{creee.id}", f"Version {creee.version} enregistrée", auteur)

        return await run_in_threadpool(traiter)

    @app.get("/controle")
    def controle(requete: Request) -> HTMLResponse:
        with ouvrir() as revue:
            return page(
                requete,
                revue,
                "controle.html",
                controles=[
                    ("Faits validés", revue.controle(inclure_proposes=False)),
                    ("Faits validés et proposés", revue.controle()),
                ],
                manques=revue.a_completer(),
            )

    @app.get("/journal")
    def journal(requete: Request) -> HTMLResponse:
        with ouvrir() as revue:
            lignes = revue.depot.lister(JournalValidation)[::-1][:JOURNAL_MAX]
            return page(requete, revue, "journal.html", journal=lignes)

    # Pour les pages d'exécution (E7), ajoutées de l'extérieur : ce module ignore les agents.
    app.state.pages = Pages(ouvrir=ouvrir, page=page, suite=suite, formulaire=formulaire)
    return app
