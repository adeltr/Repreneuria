"""Analyse financière à partir des comptes annuels."""

from collections.abc import Sequence
from datetime import date

from repreneuria.avant_rachat.constats import Constat, Etat, Question
from repreneuria.avant_rachat.format import k_euros
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.donnees.reel.comptes import ComptesAnnuels

CONSOMMATIONS = ("607", "6037", "601", "6031")
PERSONNEL = ("641", "645")
STOCKS = ("37", "31", "33", "34", "35")
DETTES = ("161", "163", "164", "168")
LIQUIDITES = ("512", "503")


class ComptesInexploitables(ValueError):
    """Les comptes ne permettent pas l'analyse."""


class Exercice(Modele):
    cloture: date
    chiffre_affaires: float
    consommations: float  # nettes de la production stockée
    charges_exploitation: float  # nettes de la production immobilisée et des subventions
    personnel: float
    marge_brute: float
    valeur_ajoutee: float
    ebitda: float
    amortissements: float
    resultat_exceptionnel: float
    resultat_net: float | None
    capitaux_propres: float | None
    dette_nette: float
    liquidites: float
    participations: float
    stocks: float
    clients: float
    fournisseurs: float

    @property
    def bfr(self) -> float:
        return self.stocks + self.clients - self.fournisseurs

    @property
    def taux_marge_brute(self) -> float:
        return self.marge_brute / self.chiffre_affaires

    @property
    def taux_ebitda(self) -> float:
        return self.ebitda / self.chiffre_affaires

    # Délais qui redonnent exactement les postes du bilan : ce sont les entrées du gabarit.
    @property
    def dso(self) -> float:
        return self.clients / self.chiffre_affaires * 365

    @property
    def dio(self) -> float:
        return self.stocks / self.consommations * 365 if self.consommations > 0 else 0.0

    @property
    def dpo(self) -> float:
        return self.fournisseurs / self.consommations * 365 if self.consommations > 0 else 0.0

    @property
    def delai_clients_hors_taxe(self) -> float:
        """Même définition que les ratios publiés : 360 jours, TVA à 20 % retirée."""
        return self.clients / 1.2 / self.chiffre_affaires * 360


class Retraitement(Modele):
    libelle: TexteNonVide
    montant: float | None  # effet sur l'EBITDA ; None tant qu'il n'est pas connu
    justification: TexteNonVide
    etat: Etat


class AnalyseFinanciere(Modele):
    exercices: tuple[Exercice, ...]  # du plus récent au plus ancien
    retraitements: tuple[Retraitement, ...]
    ebitda_retraite: float
    croissance_annuelle: float | None
    alertes: tuple[Constat, ...]
    source: str

    @property
    def dernier(self) -> Exercice:
        return self.exercices[0]


def lire_exercice(comptes: ComptesAnnuels) -> Exercice:
    m = comptes.montant

    def somme(numeros: tuple[str, ...]) -> float:
        return sum(m(n) for n in numeros)

    ca = comptes.chiffre_affaires
    if ca <= 0:
        raise ComptesInexploitables(f"Chiffre d'affaires nul en {comptes.cloture.year}")
    consommations = somme(CONSOMMATIONS) - m("713")
    personnel = somme(PERSONNEL)
    charges = m("61") + m("63") + personnel - m("72") - m("74")
    return Exercice(
        cloture=comptes.cloture,
        chiffre_affaires=ca,
        consommations=consommations,
        charges_exploitation=charges,
        personnel=personnel,
        marge_brute=ca - consommations,
        valeur_ajoutee=ca - consommations + m("72") - m("61"),
        ebitda=ca - consommations - charges,
        amortissements=m("6811"),
        resultat_exceptionnel=m("77") - m("67"),
        resultat_net=m("12") if comptes.present("12") else None,
        capitaux_propres=m("10") if comptes.present("10") else None,
        dette_nette=somme(DETTES) - somme(LIQUIDITES),
        liquidites=somme(LIQUIDITES),
        participations=m("26") + m("267"),
        stocks=somme(STOCKS),
        clients=m("411"),
        fournisseurs=m("401"),
    )


def _croissance(exercices: Sequence[Exercice]) -> float | None:
    recent, ancien = exercices[0], exercices[-1]
    annees = (recent.cloture - ancien.cloture).days / 365.25
    if annees < 0.9:
        return None
    return float((recent.chiffre_affaires / ancien.chiffre_affaires) ** (1 / annees) - 1)


# Relevé sur 114 distributeurs tombés en procédure et 134 témoins : trois signes ou plus chez
# 50 % des premiers, 9 % des seconds (docs/references/validation-experts.md, section 6).
SIGNES_ALERTE = 3


def _tresorerie_courte(e: Exercice) -> bool:
    return e.liquidites < 0.25 * (e.consommations + e.charges_exploitation) / 12


def signes_de_defaillance(e: Exercice) -> int:
    """Perte nette, EBITDA nul ou négatif, fonds propres sous 10 % des ventes, trésorerie courte."""
    return (
        (e.resultat_net is not None and e.resultat_net < 0)
        + (e.ebitda <= 0)
        + (e.capitaux_propres is not None and e.capitaux_propres < 0.10 * e.chiffre_affaires)
        + _tresorerie_courte(e)
    )


def _alertes(exercices: Sequence[Exercice], source: str, lu_le: date, mois: int) -> list[Constat]:
    dernier = exercices[0]
    alertes = []

    def ajouter(libelle: str, valeur: float, unite: str) -> None:
        alertes.append(
            Constat.model_validate(
                {
                    "libelle": libelle,
                    "valeur": valeur,
                    "unite": unite,
                    "etat": "calcule",
                    "source": source,
                    "jour": dernier.cloture,
                }
            )
        )

    age = (lu_le - dernier.cloture).days / 30.4
    if age > mois:
        ajouter("Derniers comptes publics anciens, âge en mois", round(age), "nombre")
    if dernier.ebitda <= 0:
        ajouter("EBITDA négatif", dernier.ebitda, "euros")
    if dernier.capitaux_propres is not None and dernier.capitaux_propres < 0:
        ajouter("Capitaux propres négatifs", dernier.capitaux_propres, "euros")
    if dernier.ebitda > 0 and dernier.dette_nette / dernier.ebitda > 4:
        ajouter(
            "Dette nette supérieure à 4 fois l'EBITDA",
            dernier.dette_nette / dernier.ebitda,
            "ratio",
        )
    if dernier.participations > 0.2 * max(dernier.capitaux_propres or 0, 1):
        ajouter(
            "Filiales importantes : ces comptes ne montrent pas le groupe. Participations",
            dernier.participations,
            "euros",
        )
    if (signes := signes_de_defaillance(dernier)) >= SIGNES_ALERTE:
        ajouter("Profil proche d'entreprises tombées en procédure, signes sur 4", signes, "nombre")
    if _tresorerie_courte(dernier):
        ajouter("Trésorerie inférieure à une semaine de charges", dernier.liquidites, "euros")
    if len(exercices) > 1:
        avant = exercices[-1]
        if (baisse := dernier.taux_marge_brute - avant.taux_marge_brute) < -0.02:
            ajouter(f"Taux de marge brute en recul depuis {avant.cloture.year}", baisse, "taux")
        if (hausse := dernier.dso - avant.dso) > 7:
            ajouter(f"Délai clients allongé depuis {avant.cloture.year}", hausse, "jours")
        if dernier.chiffre_affaires < 0.9 * avant.chiffre_affaires:
            recul = dernier.chiffre_affaires / avant.chiffre_affaires - 1
            ajouter(f"Chiffre d'affaires en recul depuis {avant.cloture.year}", recul, "taux")
    return alertes


def analyser(
    comptes: Sequence[ComptesAnnuels],
    source: str,
    lu_le: date,
    anciennete_maximale_mois: int,
    retraitements_analyste: Sequence[Retraitement] = (),
) -> AnalyseFinanciere:
    if not comptes:
        raise ComptesInexploitables("Aucun exercice à analyser")
    exercices = tuple(
        lire_exercice(c) for c in sorted(comptes, key=lambda c: c.cloture, reverse=True)
    )
    dernier = exercices[0]
    retraitements = [
        Retraitement(
            libelle="Produits et charges exceptionnels",
            montant=0,
            justification=(
                "Déjà hors de l'EBITDA, qui s'arrête à l'exploitation. "
                f"Résultat exceptionnel de l'exercice : {k_euros(dernier.resultat_exceptionnel)}"
            ),
            etat="calcule",
        ),
        *retraitements_analyste,
        *(
            Retraitement(libelle=libelle, montant=None, justification=raison, etat="a_confirmer")
            for libelle, raison in (
                ("Rémunération du dirigeant", "Absente des comptes publics"),
                ("Loyers versés à une société du dirigeant", "Lire les baux"),
                ("Charges personnelles passées dans l'entreprise", "Lire le grand livre"),
                ("Crédit-bail et locations de longue durée", "Lire l'annexe et les contrats"),
            )
        ),
    ]
    return AnalyseFinanciere(
        exercices=exercices,
        retraitements=tuple(retraitements),
        ebitda_retraite=dernier.ebitda + sum(r.montant or 0 for r in retraitements),
        croissance_annuelle=_croissance(exercices),
        alertes=tuple(_alertes(exercices, source, lu_le, anciennete_maximale_mois)),
        source=source,
    )


def ebitda_normatif(montant: float, comptes: Sequence[ComptesAnnuels]) -> Retraitement:
    """Remplace l'EBITDA publié par celui d'une année normale, posé par l'analyste."""
    publie = lire_exercice(max(comptes, key=lambda c: c.cloture)).ebitda
    return Retraitement(
        libelle="Passage à l'EBITDA normatif",
        montant=montant - publie,
        justification="Posé par l'analyste : année normale, hors creux ou pic d'activité",
        etat="estime",
    )


QUESTIONS = (
    Question(sujet="EBITDA", texte="Quelle est la rémunération totale du dirigeant et des siens ?"),
    Question(sujet="EBITDA", texte="À qui sont versés les loyers, et à quel prix au m² ?"),
    Question(sujet="EBITDA", texte="Quels contrats de crédit-bail ou de location sont en cours ?"),
    Question(sujet="Dette", texte="Quels comptes courants d'associés figurent dans les dettes ?"),
)
