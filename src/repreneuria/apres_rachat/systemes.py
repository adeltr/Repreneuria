"""Faits lus dans les exports : rôles, outils, jeux de données, indicateurs, volumes.

Aucun modèle n'intervient : tout est compté par le code.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.avant_rachat.dependance import MesuresDependance, mesurer_ventes
from repreneuria.avant_rachat.moats import GrilleDonnees
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Compte,
    Indicateur,
    JeuDeDonnees,
    Outil,
    Role,
    Tache,
)
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.donnees.systemes.ingestion import lire_enregistrements
from repreneuria.donnees.systemes.tables import ImportSysteme

Lignes = Sequence[Mapping[str, Any]]
CONFIANCE_EXPORT = 0.95  # lu par script ; multiplié par la part de lignes acceptées
# Un jeu de données par usage, même si l'export le coupe en plusieurs fichiers
JEUX: Mapping[str, tuple[str, tuple[str, ...]]] = {
    "ventes": ("Historique des commandes et factures", ("commandes", "factures")),
    "devis": ("Historique des devis", ("devis",)),
    "clients": ("Fichier des clients", ("clients",)),
    "articles": ("Catalogue et prix", ("articles",)),
    "stocks": ("État des stocks", ("stocks",)),
    "fournisseurs": ("Fichier des fournisseurs", ("fournisseurs",)),
}
VOLUMES: Mapping[str, str] = {
    "commandes": "Commandes par an",
    "factures": "Factures par an",
    "devis": "Devis par an",
}


class Mesure(Modele):
    nom: str
    unite: str
    valeur: float
    periode: str
    code_metrique: str | None = None
    export: str


def _jour(texte: object) -> date | None:
    return date.fromisoformat(str(texte)[:10]) if texte else None


def periode(lignes: Lignes, champ: str = "date") -> tuple[date, date] | None:
    jours = [j for x in lignes if (j := _jour(x.get(champ)))]
    return (min(jours), max(jours)) if jours else None


def _annees(bornes: tuple[date, date]) -> float:
    """Une période à moins de 5 % d'un nombre entier d'années est arrondie à ce nombre."""
    exact = ((bornes[1] - bornes[0]).days + 1) / 365.25
    entier = round(exact)
    return float(entier) if entier and abs(exact - entier) <= 0.05 * entier else exact


def _moyenne(valeurs: Sequence[float]) -> float | None:
    return sum(valeurs) / len(valeurs) if valeurs else None


def _ecarts_en_jours(lignes: Lignes, debut: str, fin: str) -> list[float]:
    return [
        float((b - a).days)
        for x in lignes
        if (a := _jour(x.get(debut))) and (b := _jour(x.get(fin)))
    ]


def _delai_pondere(factures: Lignes) -> float | None:
    """Chaque facture réglée compte pour son montant, comme dans un DSO."""
    reglees = [
        (float(f["montant"]), float((fin - debut).days))
        for f in factures
        if (debut := _jour(f.get("date"))) and (fin := _jour(f.get("reglee_le")))
    ]
    total = sum(m for m, _ in reglees)
    return sum(m * jours for m, jours in reglees) / total if total > 0 else None


def _accepte(devis: Mapping[str, Any]) -> bool:
    return normaliser(str(devis.get("etat") or "")).startswith(("accept", "gagn", "sign"))


def mesurer(exports: Mapping[str, Lignes], cout_des_ventes: float | None) -> list[Mesure]:
    """Chaque mesure dit de quel export elle vient. Sans données, elle est absente."""
    mesures: list[Mesure] = []

    def ajouter(
        export: str, nom: str, unite: str, valeur: float | None, code: str | None = None
    ) -> None:
        if valeur is None:
            return
        bornes = periode(exports[export])
        quand = f"{bornes[0].isoformat()} à {bornes[1].isoformat()}" if bornes else "à l'export"
        mesures.append(
            Mesure(
                nom=nom,
                unite=unite,
                valeur=valeur,
                periode=quand,
                code_metrique=code,
                export=export,
            )
        )

    for export, nom in VOLUMES.items():
        lignes = exports.get(export, ())
        if bornes := periode(lignes):
            # Moins d'un an d'historique : ramené à l'année ; sinon, moyenne annuelle.
            ajouter(export, nom, "par an", len(lignes) / max(_annees(bornes), 1 / 12))
    factures = exports.get("factures", ())
    if factures:
        ventes = mesurer_ventes(
            (str(f["client"]), date.fromisoformat(str(f["date"])[:10]), float(f["montant"]))
            for f in factures
        )
        ajouter("factures", "Clients facturés", "clients", len({f["client"] for f in factures}))
        ajouter(
            "factures",
            "Part des trois premiers clients",
            "part",
            ventes.part_trois_premiers_clients,
        )
        ajouter(
            "factures",
            "Part du chiffre d'affaires répétée",
            "part",
            ventes.part_recurrente,
            "REPEAT_ORDER_SHARE",
        )
        ajouter(
            "factures",
            "Délai moyen de règlement",
            "jours",
            _delai_pondere(factures),
            "DSO",
        )
        ajouter(
            "factures",
            "Retard moyen de règlement",
            "jours",
            _moyenne(_ecarts_en_jours(factures, "echeance", "reglee_le")),
        )
    commandes = exports.get("commandes", ())
    ajouter(
        "commandes",
        "Montant moyen d'une commande",
        "euros",
        _moyenne([float(c["montant"]) for c in commandes]),
        "AVERAGE_ORDER_VALUE",
    )
    devis = exports.get("devis", ())
    ajouter(
        "devis",
        "Délai moyen de réponse à une demande de prix",
        "jours",
        _moyenne(_ecarts_en_jours(devis, "demande_le", "date")),
    )
    if any(d.get("etat") for d in devis):
        taux = sum(map(_accepte, devis)) / len(devis)
        ajouter("devis", "Part des devis acceptés", "part", taux, "QUOTE_WIN_RATE")
    stock = sum(float(s["valeur"]) for s in exports.get("stocks", ()))
    if cout_des_ventes and stock > 0:
        ajouter("stocks", "Rotation du stock", "fois par an", cout_des_ventes / stock, "STOCK_TURN")
    return mesures


def _cle_source(nom: str) -> str:
    return "systeme:" + normaliser(nom).replace(" ", "-")


def lire_systemes(session: Session, depot: Depot) -> dict[str, float]:
    """Ajoute les faits proposés et rend les volumes annuels, par type d'export."""
    imports = {i.type: i for i in depot.lister(ImportSysteme)}
    exports = {t: lire_enregistrements(session, depot, t) for t in imports if t != "comptes"}
    metriques = vocabulaire_actif(depot.entreprise().secteur).metriques

    def confiance(types: Sequence[str]) -> float:
        lues = sum(imports[t].lignes_lues for t in types)
        importees = sum(imports[t].lignes_importees for t in types)
        return round(CONFIANCE_EXPORT * importees / lues, 3) if lues else 0.0

    for ligne in exports.get("paie", ()):
        effectif = float(ligne.get("effectif") or 1)
        heures = ligne.get("heures")
        depot.ajouter(
            Role(
                intitule=str(ligne["role"]),
                effectif=effectif,
                cout_charge_moyen_an=float(ligne["cout_charge"]) / effectif,
                heures_an=float(heures) / effectif if heures else None,
                source="systeme:paie",
                confiance=confiance(["paie"]),
            )
        )
    outils: dict[str, Outil] = {}
    for nom in dict.fromkeys(i.systeme for i in imports.values() if i.systeme):
        types = [t for t, i in imports.items() if i.systeme == nom]
        outils[nom] = depot.ajouter(
            Outil(nom=nom, source=_cle_source(nom), confiance=confiance(types))
        )
    for nom, sources in JEUX.values():
        presents = [t for t in sources if exports.get(t)]
        if not presents:
            continue
        systeme = imports[presents[0]].systeme
        bornes = [b for t in presents if (b := periode(exports[t]))]
        depot.ajouter(
            JeuDeDonnees(
                nom=nom,
                # Profondeur de l'export remis : le logiciel peut en garder davantage.
                profondeur_annees=round(max(map(_annees, bornes)), 1) if bornes else None,
                structure="base",
                outil_id=outils[systeme].id if systeme else None,
                source=_cle_source(presents[0]),
                confiance=confiance(presents),
            )
        )
    comptes = depot.lister(Compte, ["propose", "valide"])
    dernier = max((c.exercice for c in comptes), default=None)
    achats = sum(
        abs(c.montant)
        for c in comptes
        if c.exercice == dernier and c.numero_pcg.startswith(("607", "6037"))
    )
    mesures = mesurer(exports, achats)
    for m in mesures:
        depot.ajouter(
            Indicateur(
                nom=m.nom,
                unite=m.unite,
                valeur=m.valeur,
                periode=m.periode,
                code_metrique=m.code_metrique if m.code_metrique in metriques else None,
                source=_cle_source(m.export),
                confiance=confiance([m.export]),
            )
        )
    return {
        t: m.valeur for t, nom in VOLUMES.items() for m in mesures if m.export == t and m.nom == nom
    }


def mesures_de_dependance(session: Session, depot: Depot) -> MesuresDependance:
    """Remplace les valeurs par défaut du screening par ce que l'entreprise a remis."""
    factures = lire_enregistrements(session, depot, "factures")
    ventes = mesurer_ventes(
        (str(f["client"]), date.fromisoformat(str(f["date"])[:10]), float(f["montant"]))
        for f in factures
    )
    commerciaux = {
        c["code"]: c.get("commercial") for c in lire_enregistrements(session, depot, "clients")
    }
    par_commercial: dict[str, float] = defaultdict(float)
    for f in factures:
        if qui := commerciaux.get(f["client"]):
            par_commercial[qui] += float(f["montant"])
    total = sum(float(f["montant"]) for f in factures)
    roles = {r.id: r for r in depot.lister(Role, ["propose", "valide"])}
    taches = [t for t in depot.lister(Tache, ["propose", "valide"]) if t.role_id in roles]
    uniques = [t for t in taches if t.role_id and roles[t.role_id].effectif <= 1]
    return ventes.model_copy(
        update={
            "part_suivie_par_une_personne": max(par_commercial.values()) / total
            if par_commercial and total > 0
            else None,
            "part_taches_a_personne_unique": len(uniques) / len(taches) if taches else None,
        }
    )


def grille_donnees(
    session: Session, depot: Depot, exclusivite: int, utilite_ia: int, droits: int
) -> GrilleDonnees | None:
    """Profondeur, structure et fraîcheur sont lues ; les trois autres notes sont humaines."""
    ventes = [
        x
        for t in ("commandes", "factures", "devis")
        for x in lire_enregistrements(session, depot, t)
    ]
    bornes = periode(ventes)
    if bornes is None:
        return None
    imports = [
        i for i in depot.lister(ImportSysteme) if i.type in ("commandes", "factures", "devis")
    ]
    annees = _annees(bornes)
    lues, bonnes = sum(i.lignes_lues for i in imports), sum(i.lignes_importees for i in imports)
    jours = len({str(x["date"])[:10] for x in ventes}) / ((bornes[1] - bornes[0]).days + 1)
    return GrilleDonnees(
        exclusivite=exclusivite,
        profondeur=3 if annees >= 8 else 2 if annees >= 4 else 1 if annees >= 2 else 0,
        structure=3 if bonnes >= 0.98 * lues else 2 if bonnes >= 0.90 * lues else 1,
        fraicheur=3 if jours >= 0.6 else 2 if jours >= 0.15 else 1,
        utilite_ia=utilite_ia,
        droits=droits,
        faits=(
            f"{len(ventes)} ventes et devis, du {bornes[0].isoformat()} au {bornes[1].isoformat()}",
            f"{bonnes} lignes exploitables sur {lues}",
        ),
    )
