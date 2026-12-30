"""Commandes `repreneuria ontologie` : remplir, interroger, revoir, noter."""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer
import uvicorn
from sqlalchemy import select
from sqlalchemy.orm import Session

from repreneuria.apres_rachat import remplissage
from repreneuria.apres_rachat.entretiens.agent import Guide, mener, transcrire
from repreneuria.apres_rachat.entretiens.plan import RoleAEntendre, proposer_plan
from repreneuria.apres_rachat.evaluation import Evaluation, evaluer
from repreneuria.apres_rachat.evaluation import Note as NoteObjet
from repreneuria.apres_rachat.ingestion.detecteur import depuis_environnement
from repreneuria.apres_rachat.ingestion.lecture import ENTRETIENS, mots_connus
from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere, Masque
from repreneuria.apres_rachat.questionnaire import modele_vierge
from repreneuria.apres_rachat.revue.app import creer_app
from repreneuria.apres_rachat.revue.essai import relire
from repreneuria.apres_rachat.systemes import grille_donnees, mesures_de_dependance
from repreneuria.apres_rachat.tables import Observation
from repreneuria.avant_rachat import dependance
from repreneuria.avant_rachat.parametres import parametres_screening
from repreneuria.coeur import bdd
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.modeles.tables import JournalAppels
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise, Role, Tache
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.donnees.pilote.importation import dossier_du_pilote
from repreneuria.donnees.pilote.pseudonymes import Pseudonymes
from repreneuria.donnees.pilote.tables import DossierPilote
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test
from repreneuria.donnees.synthetique.profil import lire_profil
from repreneuria.donnees.systemes.ingestion import empreinte_texte
from repreneuria.donnees.systemes.tables import Document
from repreneuria.erreurs_cli import erreurs_lisibles

app = typer.Typer(no_args_is_help=True, help="Ontologie après rachat, depuis quatre sources.")
DONNEES_TEST = Path("donnees_test")
RACINE_PILOTES = Path("pilotes")
Cible = Annotated[str, typer.Argument(help="Code d'un pilote, ou nom d'une entreprise de test.")]


def est_de_test(cible: str) -> bool:
    return cible.isidentifier() and (DONNEES_TEST / cible / "profil.yaml").is_file()


def _trouver(session: Session, cible: str) -> UUID | None:
    if est_de_test(cible):
        fiche = lire_profil(DONNEES_TEST / cible / "profil.yaml").entreprise
        # Une entreprise de test peut être chargée plusieurs fois : la dernière remplie compte.
        requete = (
            select(Entreprise.id)
            .join(Document, Document.entreprise_id == Entreprise.id)
            .where(Entreprise.nom == fiche["nom"], Entreprise.siren == fiche["siren"])
            .order_by(Document.cree_le.desc())
            .limit(1)
        )
        return session.scalars(requete).first()
    pilote = session.scalars(select(DossierPilote).where(DossierPilote.code == cible)).first()
    return pilote.entreprise_id if pilote else None


@contextmanager
def ouvrir_entreprise(cible: str) -> Iterator[tuple[Session, Depot]]:
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        try:
            with Session(moteur) as session:
                identifiant = _trouver(session, cible)
                if identifiant is None:
                    raise LookupError(f"Entreprise introuvable : {cible} (l'importer d'abord)")
                yield session, Depot(session, identifiant)
                session.commit()
        finally:
            moteur.dispose()


@app.command("remplir")
def remplir(
    cible: Cible,
    enregistrer_reponses: Annotated[
        Path | None,
        typer.Option(help="Garde les réponses du modèle, pour les rejouer (test seulement)."),
    ] = None,
) -> None:
    """Propose les faits de l'ontologie. Peut être relancé après un arrêt."""
    if enregistrer_reponses and not est_de_test(cible):
        raise typer.BadParameter("Réservé à une entreprise de test : les réponses la citent.")
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with Session(moteur) as session:
            identifiant = _trouver(session, cible)
            if est_de_test(cible) and (
                identifiant is None or Depot(session, identifiant).lister(Tache)
            ):
                identifiant, _, _ = charger_entreprise_de_test(session, DONNEES_TEST / cible)
                session.commit()
            if identifiant is None:
                raise LookupError(f"Pilote inconnu : {cible} (repreneuria pilote importer)")
            depot = Depot(session, identifiant)
            annuaire = (
                AnnuaireEphemere()
                if est_de_test(cible)
                else Pseudonymes(dossier_du_pilote(RACINE_PILOTES, cible))
            )
            client = ClientModele.depuis_environnement(JournalAppels(session, depot))
            if enregistrer_reponses:
                client.enregistrer_dans(enregistrer_reponses)

            def avancement(fait: int, total: int) -> None:
                if fait % 10 == 0 or fait == total:
                    typer.echo(f"{fait} passages lus sur {total}")

            bilan = remplissage.remplir(session, depot, client, annuaire, avancement)
            if isinstance(annuaire, Pseudonymes):
                annuaire.enregistrer()
                session.commit()
        moteur.dispose()
    typer.echo(f"{sum(bilan.faits.values())} faits proposés : " + _compter(bilan.faits))
    typer.echo(f"{bilan.rejets} éléments du modèle rejetés, car absents du texte")
    typer.echo(f"{bilan.contradictions} contradictions à trancher")
    typer.echo(f"Suite : repreneuria ontologie revoir {cible}")


def _compter(faits: dict[str, int]) -> str:
    return ", ".join(f"{n} {nom.replace('_', ' ')}" for nom, n in faits.items())


@app.command("revoir")
def revoir(cible: Cible, port: Annotated[int, typer.Option(min=1024, max=65535)] = 8000) -> None:
    """Ouvre la revue humaine sur cette machine seulement."""
    with ouvrir_entreprise(cible) as (_, depot):
        identifiant = depot.entreprise_id
    typer.echo(f"Revue ouverte : http://localhost:{port} (Ctrl+C pour arrêter)")
    uvicorn.run(
        creer_app(bdd.creer_moteur(), identifiant), host="127.0.0.1", port=port, log_level="warning"
    )


@app.command("plan")
def plan(cible: Cible) -> None:
    """Propose qui interroger. À valider par le responsable côté entreprise."""
    with ouvrir_entreprise(cible) as (_, depot):
        roles = depot.lister(Role, ["propose", "valide"])
        if not roles:
            raise LookupError("Aucun rôle : lancer d'abord `ontologie remplir`")
        racines = {r.id for r in roles if r.superieur_id is None}
        lignes = proposer_plan(
            [
                RoleAEntendre(
                    intitule=r.intitule,
                    effectif=r.effectif,
                    est_direction=r.effectif <= 1
                    and (r.id in racines or r.superieur_id in racines),
                )
                for r in roles
            ]
        )
        entendus = [
            str(o.contenu["role"]) for o in depot.lister(Observation) if o.type == "personne"
        ]
    for x in lignes:
        faits = entendus.count(x.role)
        motif = "direction" if x.motif == "direction" else "rôle"
        typer.echo(f"{x.entretiens}  {x.role} ({motif}), {faits} déjà mené(s)")
    typer.echo(f"{sum(x.entretiens for x in lignes)} entretiens au total")


def _taches_connues(depot: Depot, role: str) -> tuple[str, ...]:
    trouves = [r for r in depot.lister(Role) if r.intitule == role]
    if not trouves:
        raise LookupError(f"Rôle inconnu : {role}")
    return tuple(
        t.libelle for t in depot.lister(Tache, ["propose", "valide"]) if t.role_id == trouves[0].id
    )


@app.command("entretien")
def entretien(cible: Cible, role: Annotated[str, typer.Option(help="Intitulé exact.")]) -> None:
    """Mène un entretien à l'écran, une question à la fois, et le range avec les documents."""
    with ouvrir_entreprise(cible) as (session, depot):
        outils = vocabulaire_actif(depot.entreprise().secteur).extension.outils
        guide = Guide(role=role, taches_connues=_taches_connues(depot, role), outils=outils)
        annuaire = (
            AnnuaireEphemere()
            if est_de_test(cible)
            else Pseudonymes(dossier_du_pilote(RACINE_PILOTES, cible))
        )
        texte = transcrire(role, mener(guide, lambda question: str(typer.prompt(question))))
        masque = Masque(annuaire, depuis_environnement(), mots_connus(depot))
        masque.apprendre(texte)
        texte = masque.masquer(texte)
        rang = sum(1 for d in depot.lister(Document) if d.type == ENTRETIENS) + 1
        cle = re.sub(r"\W+", "-", role.lower()).strip("-")
        session.add(
            Document(
                entreprise_id=depot.entreprise_id,
                nom=f"{ENTRETIENS}/{cle}-ecran-{rang}.md",
                type=ENTRETIENS,
                empreinte=empreinte_texte(texte),
                texte=texte,
            )
        )
        if isinstance(annuaire, Pseudonymes):
            annuaire.enregistrer()
        if depot.lister(Tache):
            typer.echo("L'ontologie est déjà remplie : reporter ces réponses dans la revue.")
    typer.echo("Entretien rangé, noms masqués.")


@app.command("questionnaire")
def questionnaire(cible: Cible, sortie: Annotated[Path, typer.Option()]) -> None:
    """Écrit un formulaire de répartition du temps par rôle, avec les tâches connues."""
    with ouvrir_entreprise(cible) as (_, depot):
        sortie.mkdir(parents=True, exist_ok=True)
        roles = depot.lister(Role, ["propose", "valide"])
        for r in roles:
            cle = re.sub(r"\W+", "-", r.intitule.lower()).strip("-")
            formulaire = modele_vierge(r.intitule, _taches_connues(depot, r.intitule))
            (sortie / f"{cle}.csv").write_text(formulaire, "utf-8-sig")
    typer.echo(f"{len(roles)} formulaires écrits dans {sortie}")


@app.command("dependance")
def score_de_dependance(cible: Cible) -> None:
    """Refait le score de dépendance avec les données de l'entreprise."""
    with ouvrir_entreprise(cible) as (session, depot):
        resultat = dependance.evaluer(
            mesures_de_dependance(session, depot), 0, 0, parametres_screening()
        )
    for x in resultat.lignes:
        etat = "par défaut" if x.etat == "a_confirmer" else "mesuré"
        typer.echo(f"{dependance.NOMS[x.critere]} : {x.points:.0f} sur {x.poids:.0f} ({etat})")
    typer.echo(f"Score : {resultat.score:.0f} sur 100")


NoteSur3 = Annotated[int, typer.Option(min=0, max=3)]


@app.command("relire-essai")
def relire_essai(cible: Cible) -> None:
    """Simule la relecture humaine d'une entreprise de test, d'après sa vérité terrain."""
    if not est_de_test(cible):
        raise typer.BadParameter("Réservé à une entreprise de test : un pilote se relit vraiment.")
    with ouvrir_entreprise(cible) as (session, depot):
        verite = json.loads((DONNEES_TEST / cible / "verite.json").read_text("utf-8"))
        nombre = relire(session, depot, verite)
    typer.echo(f"{nombre} tâches validées par une relecture simulée")


@app.command("moat-donnees")
def moat_donnees(
    cible: Cible, exclusivite: NoteSur3, utilite_ia: NoteSur3, droits: NoteSur3
) -> None:
    """Note le MOAT de données. Trois critères se lisent dans les exports, trois se jugent."""
    with ouvrir_entreprise(cible) as (session, depot):
        grille = grille_donnees(session, depot, exclusivite, utilite_ia, droits)
    if grille is None:
        typer.echo("Aucune vente exportée : rien à noter")
        return
    typer.echo(
        f"Profondeur {grille.profondeur}, structure {grille.structure}, "
        f"fraîcheur {grille.fraicheur} (lues sur 3)"
    )
    for fait in grille.faits:
        typer.echo(f"- {fait}")
    typer.echo(f"MOAT de données : {grille.note()} sur 3")


def rendre_evaluation(e: Evaluation) -> str:
    """Tableau des notes, puis ce qui manque et ce qui est en trop."""

    def lignes(notes: tuple[NoteObjet, ...]) -> list[str]:
        return [
            "| Objet | Attendus | Trouvés | Rappel | Précision |",
            "|---|---|---|---|---|",
            *(
                f"| {n.objet} | {n.attendus} | {n.trouves} | {n.rappel:.0%} | {n.precision:.0%} |"
                for n in notes
            ),
        ]

    corps = [
        "# Évaluation de l'ontologie proposée",
        "",
        "## Après rapprochement des quatre sources",
        "",
        *lignes(e.notes),
        "",
    ]
    if e.ecart_moyen_part is not None:
        corps += [
            f"Écart moyen sur la part de temps : {e.ecart_moyen_part * 100:.1f} points, "
            f"sur {e.parts_comparees} tâches.",
            "",
        ]
    corps += [
        "## Ce que le modèle a lu, sans le questionnaire",
        "",
        *lignes(e.extraction),
        "",
        f"Éléments du modèle rejetés, car absents du texte : {e.elements_rejetes}.",
    ]
    for titre, champ in (("Manquants", "manquants"), ("En trop", "en_trop")):
        corps += ["", f"## {titre}", ""]
        for n in e.notes:
            if liste := getattr(n, champ):
                corps.append(f"- **{n.objet}** : {' ; '.join(liste)}")
    return "\n".join(corps) + "\n"


@app.command("evaluer")
def noter(cible: Cible) -> None:
    """Note l'ontologie proposée face à la vérité terrain d'une entreprise de test."""
    if not est_de_test(cible):
        raise typer.BadParameter("Seule une entreprise de test a une vérité terrain.")
    dossier = DONNEES_TEST / cible
    with ouvrir_entreprise(cible) as (_, depot):
        verite = json.loads((dossier / "verite.json").read_text("utf-8"))
        texte = rendre_evaluation(evaluer(depot, verite))
    (dossier / "rapports").mkdir(exist_ok=True)
    chemin = dossier / "rapports/ontologie.md"
    chemin.write_text(texte, "utf-8")
    typer.echo(texte.split("\n## Manquants")[0])
    typer.echo(f"Détail : {chemin}")
