"""Pages de validation et tableau de bord, ajoutées à l'interface de revue."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from starlette.concurrency import run_in_threadpool

from repreneuria.apres_rachat.revue.app import Pages
from repreneuria.apres_rachat.revue.identite import identite
from repreneuria.coeur.organisation.tables import Role
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.execution.mesure import service as mesure
from repreneuria.execution.moteur.lanceur import Atelier, en_pause, etats, niveaux, version_active
from repreneuria.execution.tables import DemandeValidation, Execution
from repreneuria.execution.validation import service
from repreneuria.sops.registre import RegistreSops
from repreneuria.sops.schema import lire_sop, slug

MINUTES_MAXIMUM = 30.0  # au-delà, la page est restée ouverte pendant une pause
NOMS_LEVIERS = {
    "erreurs-et-reprises": "Erreurs et reprises",
    "penalites-et-escomptes": "Pénalités et escomptes",
    "encaissement-plus-rapide": "Encaissement plus rapide",
    "stock-ajuste": "Stock ajusté",
    "delai-de-reponse": "Délai de réponse",
    "couverture-complete": "Couverture complète",
    "croissance-sans-embauche": "Croissance sans embauche",
    "moindre-dependance": "Moindre dépendance",
    "sous-traitance-evitee": "Sous-traitance évitée",
}


NOMS_CHAMPS = {
    "numero": "Numéro",
    "date_piece": "Date de la pièce",
    "categorie": "Catégorie",
    "decision": "Décision",
    "ecart_montant": "Écart de montant",
    "motif_ecart": "Motif de l'écart",
}


def brancher(app: FastAPI, atelier: Atelier, simule: bool = False) -> None:
    """`simule` : les dossiers et les décisions sont inventés, et la page le dit."""
    outils: Pages = app.state.pages
    app.state.execution = True

    def roles(revue: Any) -> dict[str, str]:
        return {slug(r.intitule): r.intitule for r in revue.depot.lister(Role)}

    def role_impose(requete: Request) -> str | None:
        connecte = identite(requete.scope)
        return connecte.role_metier if connecte else None

    def demande_visible(requete: Request, revue: Any, identifiant: UUID) -> DemandeValidation:
        """Un valideur n'atteint que les demandes adressées à son rôle, ou à ceux qu'il supplée."""
        d: DemandeValidation = revue.depot.obtenir(DemandeValidation, identifiant)
        impose = role_impose(requete)
        if impose and d.role not in service.roles_couverts(
            revue.session, atelier.entreprise_id, impose
        ):
            raise LookupError("Demande introuvable")
        return d

    @app.get("/validations")
    def validations(requete: Request, role: str = "") -> HTMLResponse:
        impose = role_impose(requete)
        role = impose or role
        with outils.ouvrir() as revue:
            charge = service.charge_par_role(revue.session, atelier.entreprise_id)
            return outils.page(
                requete,
                revue,
                "validations.html",
                demandes=service.ouvertes(revue.session, atelier.entreprise_id, role or None),
                charge=[x for x in charge if impose is None or x[0] == impose],
                role=role,
                roles=roles(revue),
            )

    @app.get("/validations/{identifiant}")
    def validation(requete: Request, identifiant: UUID) -> HTMLResponse:
        with outils.ouvrir() as revue:
            d = demande_visible(requete, revue, identifiant)
            execution = revue.depot.obtenir(Execution, d.execution_id)
            return outils.page(
                requete,
                revue,
                "validation.html",
                d=d,
                valeurs={c: _exact({**d.contexte, **d.proposition}.get(c)) for c in d.champs},
                noms=NOMS_CHAMPS,
                document=execution.piece.get("document"),
                ouvert=atelier.maintenant().isoformat(),
                roles=roles(revue),
            )

    @app.post("/validations/{identifiant}")
    async def decider(requete: Request, identifiant: UUID) -> Response:
        donnees = await outils.formulaire(requete)

        def traiter() -> Response:
            with outils.ouvrir() as revue:
                action = donnees.get("action", "")
                if action not in ("accepter", "corriger", "refuser"):
                    raise ValueError("Action inconnue")
                d = demande_visible(requete, revue, identifiant)
                saisies = {
                    k.removeprefix("champ."): v.replace("\r\n", "\n")
                    for k, v in donnees.items()
                    if k.startswith("champ.")
                }
                # Une étape humaine se remplit toujours ; un champ laissé vide ne change rien.
                if d.genre == "humain" and action == "accepter":
                    action = "corriger"
                corrections = {
                    k: v for k, v in saisies.items() if v.strip() or d.champs.get(k) == "str"
                }
                service.decider(
                    atelier,
                    revue.session,
                    identifiant,
                    donnees.get("auteur", ""),
                    action,  # type: ignore[arg-type]
                    corrections if action == "corriger" else None,
                    donnees.get("motif"),
                    _minutes(donnees.get("ouvert", ""), atelier),
                )
                return outils.suite("/validations", "Décision enregistrée", donnees["auteur"])

        return await run_in_threadpool(traiter)

    @app.get("/agents")
    def agents(requete: Request) -> HTMLResponse:
        with outils.ouvrir() as revue:
            session, entreprise = revue.session, atelier.entreprise_id
            sections = []
            for v in RegistreSops(session, revue.depot).dernieres():
                compte = etats(session, entreprise, v.nom)
                if not compte:
                    continue
                sop = lire_sop(version_active(session, entreprise, v.nom).contenu)
                sections.append(
                    {
                        "sop": sop,
                        "etats": compte,
                        "etapes": mesure.mesurer_etapes(session, entreprise, sop),
                        "valeur": mesure.valeur_realisee(
                            session, revue.depot, sop, parametres_de_depart()
                        ),
                        "leviers": [
                            {"nom": NOMS_LEVIERS[x], "etat": _etat_levier(x)}
                            for x in sop.leviers
                            if x in NOMS_LEVIERS
                        ],
                        "propositions": mesure.reviser_autonomie(
                            session,
                            entreprise,
                            sop,
                            niveaux(session, entreprise, sop.sop),
                            atelier.maintenant(),
                        ),
                    }
                )
            return outils.page(
                requete,
                revue,
                "agents.html",
                sops=sections,
                simule=simule,
                pauses=en_pause(session, entreprise),
                charge=service.charge_par_role(session, entreprise),
                roles=roles(revue),
            )

    @app.post("/agents/autonomie")
    async def autonomie(requete: Request) -> Response:
        donnees = await outils.formulaire(requete)

        def traiter() -> Response:
            with outils.ouvrir() as revue:
                nom, auteur = donnees["sop"], donnees.get("auteur", "")
                sop = lire_sop(version_active(revue.session, atelier.entreprise_id, nom).contenu)
                actuels = niveaux(revue.session, atelier.entreprise_id, nom)
                # La proposition est recalculée : une vieille page ne donne aucun droit.
                proposees = mesure.reviser_autonomie(
                    revue.session, atelier.entreprise_id, sop, actuels, atelier.maintenant()
                )
                p = next((x for x in proposees if x.etape == donnees["etape"]), None)
                if p is None or str(p.vers) != donnees["niveau"]:
                    raise ValueError("Cette proposition n'est plus valable")
                mesure.changer_niveau(
                    revue.session, atelier.entreprise_id, sop, p.etape, p.vers, p.motif, auteur
                )
                return outils.suite("/agents", "Niveau d'autonomie relevé", auteur)

        return await run_in_threadpool(traiter)

    @app.post("/agents/pause")
    async def pause(requete: Request) -> Response:
        donnees = await outils.formulaire(requete)

        def traiter() -> Response:
            with outils.ouvrir() as revue:
                auteur = donnees.get("auteur", "")
                if donnees.get("action") == "reprendre":
                    service.reprendre(revue.session, atelier.entreprise_id, auteur)
                    return outils.suite("/agents", "Agents relancés", auteur)
                service.arreter(
                    revue.session, atelier.entreprise_id, auteur, donnees.get("motif", "")
                )
                return outils.suite("/agents", "Tous les agents sont arrêtés", auteur)

        return await run_in_threadpool(traiter)


def _exact(valeur: Any) -> Any:
    """Tous les chiffres : une valeur arrondie à l'écran reviendrait faussée."""
    if isinstance(valeur, float):
        return repr(valeur).removesuffix(".0").replace(".", ",")
    return valeur


def _etat_levier(levier: str) -> str:
    if levier in mesure.LEVIERS_NON_COMPTES:
        return "Potentiel non compté, à mesurer"
    return "Pas encore de mesure"


def _minutes(ouvert: str, atelier: Atelier) -> float | None:
    """Temps passé sur la page : c'est la mesure du travail humain."""
    try:
        debut = datetime.fromisoformat(ouvert)
    except ValueError:
        return None
    if debut.tzinfo is None:
        debut = debut.replace(tzinfo=UTC)
    minutes = (atelier.maintenant() - debut).total_seconds() / 60
    return min(max(minutes, 0.0), MINUTES_MAXIMUM)
