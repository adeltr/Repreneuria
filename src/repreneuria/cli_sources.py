"""Commandes `repreneuria donnees …` et `repreneuria canada …` : lire les sources publiques."""

import csv
from datetime import date
from pathlib import Path
from typing import Annotated

import typer

from repreneuria.coeur import bdd
from repreneuria.donnees.canada import comptes, contrats, emplois, entreprises, quebec
from repreneuria.donnees.canada import conjoncture as conjoncture_canada
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.externe.series import Serie
from repreneuria.donnees.reel import adresses, conjoncture, marches_publics, rome
from repreneuria.erreurs_cli import erreurs_lisibles

france = typer.Typer()
canada = typer.Typer(no_args_is_help=True, help="Sources publiques canadiennes.")
CACHE = Path("cache/externe")


def _client() -> ClientExterne:
    return ClientExterne(lire_registre(), CACHE)


def _pour_cent(x: float | None) -> str:
    return "inconnue" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def _montant(x: float) -> str:
    return f"{x:,.0f}".replace(",", "\u202f")


def _il_y_a(annees: int) -> date:
    aujourd_hui = date.today()
    return date(aujourd_hui.year - annees, aujourd_hui.month, 1)


def _afficher(serie: Serie) -> None:
    typer.echo(
        f"{serie.libelle} (code {serie.code}, {serie.source}) : "
        f"{_pour_cent(serie.evolution_annuelle)} sur un an, jusqu'à {serie.dernier_mois}"
    )


@france.command("marches")
def marches(siren: str, annees: Annotated[int, typer.Option(min=1, max=10)] = 3) -> None:
    """Marchés publics gagnés par une entreprise."""
    with erreurs_lisibles():
        m = marches_publics.lire_marches(_client(), siren, _il_y_a(annees))
    typer.echo(f"{m.nombre} marchés depuis {m.depuis}{'' if m.complet else ' (au moins)'}")
    if m.nombre and m.part_premier_acheteur is not None:
        typer.echo(f"{m.acheteurs} acheteurs ; premier : {m.part_premier_acheteur:.0%} des marchés")
    if m.montant_median:
        typer.echo(f"Montant médian : {_montant(m.montant_median)} €, souvent un plafond")


@france.command("conjoncture")
def conjoncture_france(code_naf: str) -> None:
    """Activité, prix et défaillances d'un secteur sur un an."""
    with erreurs_lisibles():
        client = _client()
        series = [conjoncture.activite(client, code_naf), conjoncture.prix(client, code_naf)]
        faillites = conjoncture.defaillances(client, code_naf)
    for s in series:
        if s is not None:
            _afficher(s)
    if faillites:
        typer.echo(f"Défaillances (section {faillites[0]}) : {_pour_cent(faillites[1])} sur un an")
    if not any(series) and not faillites:
        typer.echo("Aucune statistique mensuelle pour ce secteur")


@france.command("adresse")
def adresse(texte: str) -> None:
    """Vérifie l'adresse d'un site d'entreprise."""
    with erreurs_lisibles():
        a = adresses.geocoder(_client(), texte)
    typer.echo(f"{a.libelle} ({a.latitude}, {a.longitude})" if a else "Adresse non trouvée")


@france.command("metier")
def metier(intitule: str) -> None:
    """Propose des métiers ROME pour un intitulé de poste. À confirmer par un humain."""
    with erreurs_lisibles():
        proches = rome.metiers_proches(rome.telecharger(_client()), intitule)
    for m in proches:
        typer.echo(f"{m.code}  {m.metier}  (« {m.appellation} », proximité {m.proximite:.0%})")
    if not proches:
        typer.echo("Aucun métier proche : chercher avec un autre intitulé")


@france.command("rome")
def charger_rome() -> None:
    """Charge en base les savoir-faire du ROME."""
    with erreurs_lisibles():
        fichier = rome.telecharger(_client())
        moteur = bdd.creer_moteur()
        with bdd.ouvrir_session(moteur) as session:
            nombre = rome.charger_rome(session, fichier)
        moteur.dispose()
    typer.echo(f"{nombre} savoir-faire ROME chargés (France Travail, Licence Ouverte)")


@canada.command("cibles-quebec")
def cibles_quebec(
    activite: Annotated[list[str], typer.Option(help="Début de code d'activité, répétable.")],
    effectif: Annotated[list[str] | None, typer.Option(help="D, E, F, G ou H.")] = None,
    sortie: Annotated[Path | None, typer.Option(help="Fichier CSV à écrire.")] = None,
) -> None:
    """Entreprises du Québec par activité et effectif. Usage académique seulement."""
    with erreurs_lisibles():
        trouvees = quebec.chercher(quebec.telecharger(_client()), activite, effectif or ("F",))
        if sortie:
            with sortie.open("w", encoding="utf-8", newline="") as flux:
                ecrit = csv.DictWriter(flux, list(quebec.EntrepriseQuebec.model_fields))
                ecrit.writeheader()
                ecrit.writerows(e.model_dump() for e in trouvees)
    typer.echo(f"{len(trouvees)} entreprises. {quebec.MENTION}")
    for e in trouvees[:20]:
        typer.echo(f"{e.neq}  {e.nom}  |  {e.activite}  |  {e.effectif}  |  {e.ville}")


@canada.command("modele-comptes")
def modele_comptes(sortie: Path) -> None:
    """Écrit le tableau à faire remplir par le cédant, sur trois exercices."""
    with erreurs_lisibles():
        if sortie.exists():
            raise FileExistsError(f"{sortie} existe déjà : choisir un autre nom")
        annee = date.today().year - 1
        sortie.write_text(comptes.modele((annee, annee - 1, annee - 2)), "utf-8")
    typer.echo(f"À remplir : {sortie}")
    typer.echo(f'Puis : repreneuria screening "<nom>" --marche canada --comptes {sortie}')


@canada.command("societe")
def societe(numero: str) -> None:
    """Fiche d'une société de régime fédéral, par son numéro."""
    with erreurs_lisibles():
        s = entreprises.lire_societe(_client(), numero)
    typer.echo(f"{s.nom} ({s.numero}) : {s.statut}, {s.loi}")
    typer.echo(f"{s.ville or 'Ville inconnue'} ({s.province or '?'})")
    typer.echo(f"Dernier rapport annuel déposé : {s.dernier_rapport_annuel or 'aucun'}")


@canada.command("contrats")
def contrats_federaux(nom: str, annees: Annotated[int, typer.Option(min=1, max=10)] = 3) -> None:
    """Contrats fédéraux gagnés, cherchés par nom d'entreprise."""
    with erreurs_lisibles():
        c = contrats.lire_contrats(_client(), nom, _il_y_a(annees))
    limite = "" if c.complet else " (au moins)"
    typer.echo(f"{c.nombre} contrats{limite} depuis {c.depuis}, {_montant(c.total)} $ CA")
    typer.echo(f"{c.ministeres} ministères. Graphies trouvées : {', '.join(c.noms_trouves) or '—'}")


@canada.command("conjoncture")
def conjoncture_du_canada(scian: str) -> None:
    """PIB du secteur sur un an, et taux directeur."""
    with erreurs_lisibles():
        client = _client()
        _afficher(conjoncture_canada.activite(client, scian))
        jour, taux = conjoncture_canada.taux_directeur(client)
    typer.echo(f"Taux directeur : {taux * 100:.2f} % au {jour}".replace(".", ","))


@canada.command("emplois")
def marche_du_travail(cnp: str, province: Annotated[str | None, typer.Option()] = None) -> None:
    """Offres et salaires d'un métier (code CNP 2021) sur le dernier mois."""
    with erreurs_lisibles():
        m = emplois.marche(emplois.dernier_fichier(_client()), cnp, province)
    typer.echo(f"{m.metier or 'Métier sans offre'} : {m.offres} offres, {m.postes} postes")
    if m.salaire_horaire_median:
        typer.echo(
            f"Salaire horaire médian : {m.salaire_horaire_median:.2f} $ CA, "
            f"sur {m.salaires_lus} offres".replace(".", ",")
        )
