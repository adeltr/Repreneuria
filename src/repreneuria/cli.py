"""Ligne de commande `repreneuria`."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer
import yaml
from cryptography.fernet import Fernet
from sqlalchemy import select

from repreneuria import (
    __version__,
    cli_design,
    cli_echelle,
    cli_execution,
    cli_ontologie,
    cli_sop,
    cli_sources,
)
from repreneuria.apres_rachat.ingestion.lecture import QUESTIONNAIRE, ingerer
from repreneuria.apres_rachat.remplissage import ranger_questionnaire
from repreneuria.avant_rachat import screening as module_screening
from repreneuria.avant_rachat.dependance import mesurer_ventes
from repreneuria.avant_rachat.finance import ebitda_normatif as normatif
from repreneuria.avant_rachat.marches import parametres_du_marche
from repreneuria.avant_rachat.rapport import rediger_synthese, rendre
from repreneuria.coeur import bdd
from repreneuria.coeur.domaine.modeles import Hypothese, Levier, LevierDeScenario, Scenario
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.moteur.scenario import simuler
from repreneuria.coeur.organisation.chargement import charger, lire_fichier
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise, Tache
from repreneuria.coeur.organisation.valeurs import VoieCapture
from repreneuria.coeur.organisation.valorisation import donnees_de_valeur, metriques_du_gabarit
from repreneuria.coeur.valeur.parametres import SCENARIOS, Marche, parametres_de_depart
from repreneuria.coeur.valeur.valeur import valoriser
from repreneuria.coeur.valeur.vers_leviers import leviers_des_taches
from repreneuria.donnees.canada import comptes as comptes_canada
from repreneuria.donnees.canada.comptes import lire_etats_financiers
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.pilote.importation import (
    dossier_du_pilote,
    importer,
    proposer_colonnes,
    supprimer,
)
from repreneuria.donnees.pilote.pseudonymes import Pseudonymes
from repreneuria.donnees.pilote.tables import DossierPilote
from repreneuria.donnees.reel.cessions import lister_annonces
from repreneuria.donnees.reel.comptes import lire_comptes
from repreneuria.donnees.reel.entreprises import lire_fiche, lister_pairs
from repreneuria.donnees.reel.metiers import charger_onet
from repreneuria.donnees.reel.ratios import comparer, lire_ratios
from repreneuria.donnees.synthetique.generation import (
    charger_entreprise_de_test,
    comptes_annuels,
    factures,
    generer,
)
from repreneuria.donnees.synthetique.profil import lire_profil
from repreneuria.donnees.systemes.correspondance import TypeExport
from repreneuria.donnees.systemes.lecture import Lecture
from repreneuria.erreurs_cli import erreurs_lisibles
from repreneuria.sops.schema import slug

app = typer.Typer(no_args_is_help=True, help="Reprise de PME et transformation par l'IA.")
app_bdd = typer.Typer(no_args_is_help=True, help="Base de données.")
app.add_typer(app_bdd, name="bdd")
app_organisation = typer.Typer(no_args_is_help=True, help="Ontologie d'une entreprise.")
app.add_typer(app_organisation, name="organisation")
app.add_typer(cli_ontologie.app, name="ontologie")
app.add_typer(cli_design.app, name="design")
app.add_typer(cli_sop.app, name="sop")
app.add_typer(cli_execution.app, name="execution")
app.add_typer(cli_echelle.app, name="echelle")
app_valeur = typer.Typer(no_args_is_help=True, help="Valeur des tâches.")
app.add_typer(app_valeur, name="valeur")
app_scenario = typer.Typer(no_args_is_help=True, help="Simulation du MOIC.")
app.add_typer(app_scenario, name="scenario")
app_externe = typer.Typer(no_args_is_help=True, help="Sources externes.")
app.add_typer(app_externe, name="externe")
app_donnees = typer.Typer(no_args_is_help=True, help="Données publiques.")
app.add_typer(app_donnees, name="donnees")
app_donnees.registered_commands += cli_sources.france.registered_commands
app.add_typer(cli_sources.canada, name="canada")

CACHE = Path("cache/externe")
DONNEES_TEST = Path("donnees_test")

app_pilote = typer.Typer(no_args_is_help=True, help="PME pilotes réelles.")
app.add_typer(app_pilote, name="pilote")

RACINE_PILOTES = Path("pilotes")
RAPPORTS = Path("rapports")

LIMITE_LEVIERS = "Limite : les leviers sur une même métrique s'ajoutent, sans interaction."


def _afficher_version(valeur: bool) -> None:
    if valeur:
        typer.echo(f"repreneuria {__version__}")
        raise typer.Exit


@app.callback()
def principal(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_afficher_version, is_eager=True, help="Version."),
    ] = False,
) -> None:
    """Point d'entrée commun à toutes les commandes."""


@contextmanager
def _depot(entreprise_id: UUID) -> Iterator[Depot]:
    moteur = bdd.creer_moteur()
    try:
        with erreurs_lisibles(), bdd.ouvrir_session(moteur) as session:
            depot = Depot(session, entreprise_id)
            depot.entreprise()
            yield depot
    finally:
        moteur.dispose()


def _afficher_lectures(lectures: Iterable[Lecture]) -> None:
    for lecture in lectures:
        importees = lecture.lues - len(lecture.rejets)
        typer.echo(f"{lecture.export.fichier:<24}{importees:>7} lignes sur {lecture.lues}")
        for rejet in lecture.rejets[:20]:
            typer.echo(f"  ligne {rejet.ligne} rejetée — {rejet.motif}")
        if len(lecture.rejets) > 20:
            typer.echo(f"  … et {len(lecture.rejets) - 20} autres rejets, gardés en base")


def _euros(montant: float) -> str:
    return f"{montant:,.0f}".replace(",", " ")


@app_bdd.command("migrer")
def bdd_migrer() -> None:
    """Applique les migrations à la base désignée par DATABASE_URL."""
    with erreurs_lisibles():
        bdd.migrer()
    typer.echo("Migrations appliquées.")


@app_organisation.command("charger")
def organisation_charger(fichier: Path) -> None:
    """Charge une entreprise décrite en YAML et affiche son identifiant."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            identifiant = charger(session, lire_fichier(fichier))
        moteur.dispose()
    typer.echo(identifiant)


@app_organisation.command("confirmer-capture")
def organisation_confirmer_capture(
    entreprise_id: UUID,
    tache_id: UUID,
    voie: VoieCapture,
    auteur: Annotated[str, typer.Option(help="Qui prend la décision.")],
) -> None:
    """Dit comment le temps libéré par une tâche devient du résultat."""
    with _depot(entreprise_id) as depot:
        depot.confirmer_capture(depot.obtenir(Tache, tache_id), voie, auteur)
    typer.echo("Voie de capture confirmée.")


@app_valeur.command("calculer")
def valeur_calculer(
    entreprise_id: UUID,
    inclure_proposes: Annotated[
        bool, typer.Option(help="Ajoute les faits non validés (estimation).")
    ] = False,
) -> None:
    """Affiche la valeur nette par tâche en trois scénarios, puis les leviers produits."""
    parametres = parametres_de_depart()
    with _depot(entreprise_id) as depot:
        valorisation = valoriser(donnees_de_valeur(depot, inclure_proposes), parametres)
        duree = _duree(depot)
        if valorisation.contient_non_valides:
            typer.echo("ATTENTION : contient des faits non validés.\n")
        colonnes = "".join(f"{s:>12}" for s in SCENARIOS)
        typer.echo(f"{'Tâche':<38}{'Coût/an':>12}{'Note':>6} {'Mode':<11}{colonnes}")
        for v in valorisation.taches:
            note = "—" if v.note is None else f"{v.note:.2f}"
            valeurs = "".join(f"{_euros(v.montants(s).valeur_nette):>12}" for s in SCENARIOS)
            typer.echo(
                f"{v.tache.libelle[:37]:<38}{_euros(v.cout_an):>12}{note:>6} "
                f"{v.mode or 'à noter':<11}{valeurs}"
            )
        totaux = "".join(f"{_euros(valorisation.total(s)):>12}" for s in SCENARIOS)
        typer.echo(f"{'Total (€/an)':<68}{totaux}")
        typer.echo("\nLeviers du scénario central")
        for levier in leviers_des_taches(valorisation, "central", duree, parametres):
            typer.echo(
                f"- [{levier.statut}] {levier.libelle} : "
                f"{levier.code_metrique} {_euros(levier.delta_attendu)} €"
            )


def _duree(depot: Depot) -> float:
    return next(
        (m.valeur for m in metriques_du_gabarit(depot) if m.code == "HOLD_YEARS" and m.valeur), 0.0
    )


@app_scenario.command("simuler")
def scenario_simuler(
    entreprise_id: UUID,
    multiple_sortie: Annotated[float | None, typer.Option(help="Hypothèse d'analyste.")] = None,
    duree: Annotated[float | None, typer.Option(help="Durée de détention, en années.")] = None,
) -> None:
    """Calcule le MOIC par le moteur, sans levier puis avec les leviers validés."""
    parametres = parametres_de_depart()
    with _depot(entreprise_id) as depot:
        metriques = metriques_du_gabarit(depot)
        horizon = _duree(depot) if duree is None else duree
        valorisation = valoriser(donnees_de_valeur(depot), parametres)
        hypotheses = [Hypothese(code_metrique="HOLD_YEARS", valeur=horizon)]
        if multiple_sortie is not None:
            hypotheses.append(Hypothese(code_metrique="EXIT_MULTIPLE", valeur=multiple_sortie))

        def moic(nom: str, leviers: list[Levier]) -> float:
            scenario = Scenario(
                id=nom,
                leviers=tuple(
                    LevierDeScenario(levier_id=x.id, delta=x.delta_attendu, type_delta=x.type_delta)
                    for x in leviers
                ),
                hypotheses=tuple(hypotheses),
            )
            resultats = simuler(scenario, metriques, leviers)
            return next(r.valeur for r in resultats if r.code_metrique == "MOIC")

        typer.echo(f"{'sans levier':<14}MOIC {moic('sans levier', []):.3f}")
        ecartes = 0
        for nom in SCENARIOS:
            tous = leviers_des_taches(valorisation, nom, horizon, parametres)
            valides = [x for x in tous if x.statut == "valide"]
            ecartes = len(tous) - len(valides)
            typer.echo(f"{nom:<14}MOIC {moic(nom, valides):.3f} ({len(valides)} levier(s))")
        typer.echo(f"{ecartes} levier(s) en hypothèse, non comptés. {LIMITE_LEVIERS}")


@app_externe.command("sources")
def externe_sources() -> None:
    """Liste le registre et ce qui manque à chaque source pour être admise."""
    for source in lire_registre().values():
        verifiee = source.verifiee_le or "jamais vérifiée"
        typer.echo(f"{source.id:<24}{source.statut:<11}{verifiee!s:<17}{source.nom}")
        if source.statut == "candidate":
            typer.echo(f"{'':<24}manque : {', '.join(source.points_manquants())}")


@app_donnees.command("entreprise")
def donnees_entreprise(siren: str) -> None:
    """Affiche la fiche publique d'une entreprise et ses annonces légales marquantes."""
    with erreurs_lisibles():
        client = ClientExterne(lire_registre(), CACHE)
        fiche = lire_fiche(client, siren)
        annonces = lister_annonces(
            client, siren, ["collective", "conciliation", "vente", "radiation"]
        )
    typer.echo(f"{fiche.nom} ({fiche.siren}) — {fiche.code_naf}, tranche {fiche.tranche_effectif}")
    typer.echo(f"{fiche.commune} ({fiche.departement}), {fiche.etablissements_ouverts} site(s)")
    for c in fiche.chiffres:
        ca = "—" if c.chiffre_affaires is None else _euros(c.chiffre_affaires)
        resultat = "—" if c.resultat_net is None else _euros(c.resultat_net)
        typer.echo(f"{c.exercice} : chiffre d'affaires {ca} €, résultat net {resultat} €")
    typer.echo(f"Annonces marquantes : {len(annonces)}")
    for a in annonces[:10]:
        typer.echo(f"- {a.parue_le} {a.libelle} {a.adresse or ''}")


@app_donnees.command("comptes")
def donnees_comptes(siren: str) -> None:
    """Affiche les 3 derniers comptes annuels publics d'une entreprise."""
    with erreurs_lisibles():
        exercices = lire_comptes(ClientExterne(lire_registre(), CACHE), siren)
    typer.echo(f"{'':<50}" + "".join(f"{c.cloture!s:>16}" for c in exercices))
    libelles = {x.numero_pcg: x.libelle for c in reversed(exercices) for x in c.lignes}
    for numero, libelle in libelles.items():
        montants = "".join(f"{_euros(c.montant(numero)):>16}" for c in exercices)
        typer.echo(f"{numero:<6}{libelle[:43]:<44}{montants}")


@app_donnees.command("pairs")
def donnees_pairs(code_naf: str) -> None:
    """Situe les entreprises actives de 100 à 249 salariés d'un code d'activité."""
    with erreurs_lisibles():
        client = ClientExterne(lire_registre(), CACHE)
        pairs = lister_pairs(client, code_naf)
        depuis = date(date.today().year - 3, 1, 1)
        distributions = comparer(lire_ratios(client, [p.siren for p in pairs]), depuis)
    typer.echo(f"{len(pairs)} entreprises ; exercices clos depuis le {depuis}")
    typer.echo(f"{'':<30}{'effectif':>9}{'quartile 1':>12}{'médiane':>12}{'quartile 3':>12}")
    for d in distributions:
        bornes = (d.premier_quartile, d.mediane, d.troisieme_quartile)
        taux = d.indicateur.startswith("Taux")
        valeurs = "".join(f"{x:>12.1%}" if taux else f"{x:>12.0f}" for x in bornes)
        typer.echo(f"{d.indicateur:<30}{d.effectif:>9}{valeurs}")


@app_donnees.command("referentiels")
def donnees_referentiels() -> None:
    """Charge les tâches de référence O*NET."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            nombre = charger_onet(session, ClientExterne(lire_registre(), CACHE))
        moteur.dispose()
    typer.echo(f"{nombre} tâches O*NET chargées (USDOL/ETA, CC BY 4.0).")


def _dossier_de_test(nom: str) -> Path:
    dossier = DONNEES_TEST / nom
    if not nom.isidentifier() or not dossier.is_dir():
        raise LookupError(f"Entreprise de test inconnue : {nom}")
    return dossier


@app_donnees.command("generer")
def donnees_generer(nom: str) -> None:
    """Régénère les données synthétiques d'une entreprise de test, à graine fixe."""
    with erreurs_lisibles():
        nombre = generer(_dossier_de_test(nom))
    typer.echo(f"{nombre} fichiers écrits dans {DONNEES_TEST / nom}")


@app_donnees.command("charger")
def donnees_charger(nom: str) -> None:
    """Charge en base les comptes, exports et documents d'une entreprise de test."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            identifiant, lectures, documents = charger_entreprise_de_test(
                session, _dossier_de_test(nom)
            )
        moteur.dispose()
    typer.echo(f"Entreprise {identifiant}")
    _afficher_lectures(lectures)
    typer.echo(f"{documents} documents, entretiens et questionnaire compris")


@app_pilote.command("nouvelle-cle")
def pilote_nouvelle_cle() -> None:
    """Affiche une clé à placer dans PILOTE_CLE. La perdre rend les noms irrécupérables."""
    typer.echo(Fernet.generate_key().decode())


@app_pilote.command("proposer")
def pilote_proposer(code: str, fichier: str, type_export: TypeExport) -> None:
    """Fait proposer par le modèle la correspondance d'un export, à relire et à valider."""
    with erreurs_lisibles():
        client = ClientModele.depuis_environnement(lambda _: None)
        colonnes = proposer_colonnes(client, RACINE_PILOTES, code, fichier, type_export)
    export = {"fichier": fichier, "type": type_export, "colonnes": colonnes}
    typer.echo("# Proposition à relire avant de la recopier dans correspondance.yaml")
    typer.echo(yaml.safe_dump([export], allow_unicode=True, sort_keys=False))


@app_pilote.command("importer")
def pilote_importer(
    code: str, auteur: Annotated[str, typer.Option(help="Qui réalise l'import.")]
) -> None:
    """Importe les exports décrits dans pilotes/<code>/correspondance.yaml."""
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            rapport = importer(session, RACINE_PILOTES, code, auteur)
        moteur.dispose()
    typer.echo(f"Entreprise {rapport.entreprise_id}")
    _afficher_lectures(rapport.lectures)
    for ecart in rapport.ecarts:
        typer.echo(f"À vérifier — {ecart}")


@app_pilote.command("documents")
def pilote_documents(code: str) -> None:
    """Range les documents, entretiens et questionnaire du pilote, noms masqués."""
    with erreurs_lisibles():
        dossier = dossier_du_pilote(RACINE_PILOTES, code)
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            pilote = session.scalars(select(DossierPilote).where(DossierPilote.code == code)).one()
            depot = Depot(session, pilote.entreprise_id)
            noms = Pseudonymes(dossier)
            nombre, refus = ingerer(session, depot, dossier / "documents", noms)
            if (dossier / QUESTIONNAIRE).is_file():
                roles = ranger_questionnaire(session, depot, dossier / QUESTIONNAIRE)
                typer.echo(f"Questionnaire : {roles} rôles")
            noms.enregistrer()
        moteur.dispose()
    typer.echo(f"{nombre} documents rangés, noms masqués")
    for x in refus:
        typer.echo(f"Refusé : {x}")
    typer.echo(
        "Relire quelques documents masqués avant de lancer un modèle : aucun masquage "
        "automatique n'est sûr à 100 %."
    )


@app_pilote.command("supprimer")
def pilote_supprimer(code: str) -> None:
    """Efface définitivement un pilote, en base et sur disque, après confirmation."""
    typer.echo(f"Tout sera effacé : données en base et dossier {RACINE_PILOTES / code}.")
    if typer.prompt("Retaper le code du pilote pour confirmer") != code:
        typer.echo("Rien n'a été effacé.")
        raise typer.Exit(1)
    with erreurs_lisibles():
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            supprimer(session, RACINE_PILOTES, code)
        moteur.dispose()
    typer.echo(f"{code} est effacé. Les sauvegardes de la base ne sont pas concernées.")


@app.command("screening")
def screening(
    cible: Annotated[str, typer.Argument(help="SIREN, ou nom d'une entreprise de test.")],
    valide_par: Annotated[
        str | None, typer.Option(help="Analyste qui valide les leviers avant simulation.")
    ] = None,
    secteur: Annotated[str | None, typer.Option(help="Force le secteur.")] = None,
    multiple_entree: Annotated[float | None, typer.Option(min=0.1)] = None,
    multiple_sortie: Annotated[float | None, typer.Option(min=0.1)] = None,
    dette: Annotated[float | None, typer.Option(min=0, help="Dette de rachat, en euros.")] = None,
    duree: Annotated[int | None, typer.Option(min=1, max=15)] = None,
    ebitda_normatif: Annotated[
        float | None, typer.Option(help="EBITDA d'une année normale, en euros.")
    ] = None,
    confidentiel: Annotated[
        bool, typer.Option(help="Cible en négociation : sources officielles seulement.")
    ] = False,
    redaction_modele: Annotated[
        bool, typer.Option(help="Fait rédiger la synthèse par le modèle de langage.")
    ] = False,
    marche: Annotated[Marche, typer.Option(help="Marché de la cible.")] = "france",
    comptes: Annotated[
        Path | None, typer.Option(help="Canada : états financiers remis par le cédant (CSV).")
    ] = None,
    scian: Annotated[str | None, typer.Option(help="Canada : code d'activité SCIAN.")] = None,
    province: Annotated[str | None, typer.Option(help="Canada : QC, ON, AB ou BC.")] = None,
    taux_impot: Annotated[float | None, typer.Option(min=0, max=1, help="Exemple : 0.265")] = None,
    enregistrer: Annotated[
        bool, typer.Option(help="Garde comptes et MOATs en base, à valider.")
    ] = False,
) -> None:
    """Évalue une cible et écrit son rapport en Markdown et en JSON."""
    ajustements = {
        nom: valeur
        for nom, valeur in (
            ("multiple_entree", multiple_entree),
            # Sans précision, on revend au multiple payé : aucune hausse supposée.
            ("multiple_sortie", multiple_sortie or multiple_entree),
            ("dette", dette),
            ("duree", duree),
        )
        if valeur is not None
    }
    with erreurs_lisibles():
        client = ClientExterne(lire_registre(), CACHE, confidentiel=confidentiel)
        fiche, mesures = None, None
        if marche == "france" and (comptes or scian or province):
            raise ValueError("--comptes, --scian et --province vont avec --marche canada")
        p = parametres_du_marche(marche, province, taux_impot)
        if marche == "canada":
            if comptes is None:
                raise ValueError(
                    "Au Canada, les comptes ne sont pas publics : les faire remplir "
                    "(canada modele-comptes) puis les passer avec --comptes"
                )
            exercices = lire_etats_financiers(comptes.read_text("utf-8-sig"))
            source, dossier = comptes_canada.SOURCE, RAPPORTS / f"canada-{slug(cible)}"
            nom, siren, naf = cible, None, scian
        elif cible.replace(" ", "").isdigit():
            fiche = lire_fiche(client, cible)
            exercices = lire_comptes(client, fiche.siren)
            source, dossier = "signaux-faibles", RAPPORTS / fiche.siren
            nom, siren, naf = fiche.nom, fiche.siren, fiche.code_naf
        else:
            racine = _dossier_de_test(cible)
            profil = lire_profil(racine / "profil.yaml")
            exercices = comptes_annuels(racine)
            source, dossier = "balance de l'entreprise de test", racine / "rapports"
            nom, siren, naf = profil.entreprise["nom"], None, profil.entreprise["code_naf"]
            mesures = mesurer_ventes(factures(racine))
        resultat = module_screening.evaluer(
            module_screening.Cible(
                nom=nom,
                siren=siren,
                secteur=secteur or module_screening.secteur_du_naf(naf, marche),
                code_naf=naf,
                marche=marche,
            ),
            exercices,
            source,
            None,
            date.today(),
            valide_par,
            client=client,
            fiche=fiche,
            mesures=mesures,
            ajustements=ajustements,
            p=p,
            retraitements=[normatif(ebitda_normatif, exercices)] if ebitda_normatif else [],
        )
        if redaction_modele:
            modele = ClientModele.depuis_environnement(lambda _: None)
            resultat = rediger_synthese(modele, resultat)
        dossier.mkdir(parents=True, exist_ok=True)
        (dossier / "screening.json").write_text(resultat.model_dump_json(indent=1) + "\n", "utf-8")
        (dossier / "screening.md").write_text(rendre(resultat), "utf-8")
        if enregistrer:
            moteur = bdd.creer_moteur()
            with bdd.ouvrir_session(moteur) as session:
                entreprise = Entreprise(
                    nom=nom,
                    siren=siren,
                    code_naf=naf,
                    secteur=resultat.cible.secteur,
                    marche=marche,
                )
                session.add(entreprise)
                session.flush()
                module_screening.enregistrer(Depot(session, entreprise.id), resultat, exercices)
                typer.echo(f"Enregistré sous {entreprise.id}, à valider")
            moteur.dispose()
    for phrase in resultat.verdict:
        typer.echo(f"- {phrase}")
    typer.echo(f"Rapport : {dossier / 'screening.md'}")
