"""Assemblage du screening d'une cible, à partir de ses seules données disponibles."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from repreneuria.avant_rachat import dependance as dep
from repreneuria.avant_rachat import finance as fin
from repreneuria.avant_rachat import intelligence as ext
from repreneuria.avant_rachat import moats, potentiel, simulation
from repreneuria.avant_rachat.constats import Constat, Etat, Question, Unite
from repreneuria.avant_rachat.format import en_monnaie, fois, k_euros, taux
from repreneuria.avant_rachat.marches import parametres_du_marche, regles
from repreneuria.avant_rachat.parametres import ParametresScreening
from repreneuria.coeur.domaine.modeles import Levier, Modele, TexteNonVide
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Compte, MetriqueEntree
from repreneuria.coeur.valeur.parametres import SCENARIOS, Marche, NomScenario, parametres_de_depart
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.reel import comptes as source_comptes
from repreneuria.donnees.reel.comptes import ComptesAnnuels
from repreneuria.donnees.reel.entreprises import Fiche

LIMITES = (
    "Le potentiel IA est une hypothèse. Il n'a été validé sur aucun cas réel.",
    "Les leviers sur une même métrique s'ajoutent, sans interaction entre eux.",
    "Les investissements sont supposés égaux aux amortissements de l'exercice.",
    "La trésorerie des comptes est celle du jour de clôture : elle varie dans l'année.",
)


class LeviersNonValides(PermissionError):
    """L'analyste n'a pas validé les leviers : aucune simulation (invariant 4)."""

    def __init__(self, leviers: Sequence[Levier]) -> None:
        self.leviers = tuple(leviers)
        super().__init__(
            "Simulation refusée : les leviers sont des hypothèses non validées\n"
            + "\n".join(
                f"- {x.libelle} : {x.code_metrique} {k_euros(x.delta_attendu)} ({x.base_confiance})"
                for x in leviers
            )
        )


class Cible(Modele):
    nom: TexteNonVide
    siren: str | None
    secteur: str
    code_naf: str | None  # code SCIAN au Canada
    marche: Marche = "france"


class LigneChiffres(Modele):
    libelle: str
    unite: Unite
    etat: Etat
    valeurs: tuple[float | None, ...]  # une par exercice, du plus récent au plus ancien


class Screening(Modele):
    cible: Cible
    etabli_le: date
    verdict: tuple[TexteNonVide, ...]
    forces: tuple[TexteNonVide, ...]
    risques: tuple[TexteNonVide, ...]
    synthese_redigee: str | None = None
    chiffres_cles: tuple[LigneChiffres, ...]
    finance: fin.AnalyseFinanciere
    intelligence: ext.Intelligence
    moats: tuple[moats.NoteMoat, ...]
    dependance: dep.Dependance
    potentiel: potentiel.PotentielIA
    moic: simulation.ResultatMoic | None
    moic_impossible: str | None
    moic_vise: float
    questions: tuple[Question, ...]
    limites: tuple[str, ...] = LIMITES


def secteur_du_naf(code_naf: str | None, marche: Marche = "france") -> str:
    """Commerce de gros : distribution. Tout le reste : générique, faute d'extension."""
    gros = "46" if marche == "france" else "41"
    return "distribution" if (code_naf or "").startswith(gros) else "generic"


def _chiffres_cles(finance: fin.AnalyseFinanciere) -> list[LigneChiffres]:
    e = finance.exercices

    def ligne(libelle: str, unite: Unite, valeurs: Sequence[float | None]) -> LigneChiffres:
        return LigneChiffres(libelle=libelle, unite=unite, etat="calcule", valeurs=tuple(valeurs))

    def ratio(haut: float, bas: float) -> float | None:
        return haut / bas if bas > 0 else None

    return [
        ligne("Chiffre d'affaires", "euros", [x.chiffre_affaires for x in e]),
        ligne("Marge brute", "euros", [x.marge_brute for x in e]),
        ligne("Taux de marge brute", "taux", [x.taux_marge_brute for x in e]),
        ligne("Valeur ajoutée", "euros", [x.valeur_ajoutee for x in e]),
        ligne("EBITDA des comptes", "euros", [x.ebitda for x in e]),
        ligne("Taux d'EBITDA", "taux", [x.taux_ebitda for x in e]),
        ligne("Résultat net", "euros", [x.resultat_net for x in e]),
        ligne("Masse salariale chargée", "euros", [x.personnel for x in e]),
        ligne(
            "Personnel sur valeur ajoutée",
            "taux",
            [ratio(x.personnel, x.valeur_ajoutee) for x in e],
        ),
        ligne("Capitaux propres", "euros", [x.capitaux_propres for x in e]),
        ligne("Dette nette", "euros", [x.dette_nette for x in e]),
        ligne("Dette nette sur EBITDA", "ratio", [ratio(x.dette_nette, x.ebitda) for x in e]),
        ligne("Besoin en fonds de roulement", "euros", [x.bfr for x in e]),
        ligne("Délai clients, taxes comprises", "jours", [x.dso for x in e]),
        ligne("Rotation des stocks", "jours", [x.dio for x in e]),
        ligne("Fournisseurs sur achats consommés", "jours", [x.dpo for x in e]),
    ]


def _forces_et_risques(
    finance: fin.AnalyseFinanciere,
    pairs: ext.Pairs | None,
    dependance: dep.Dependance,
    moic: simulation.ResultatMoic | None,
    situation: Sequence[Constat],
) -> tuple[list[str], list[str]]:
    dernier = finance.dernier
    forces: list[str] = []
    prioritaires = []
    capitaux = dernier.capitaux_propres
    if moic and capitaux is not None and moic.prix_des_titres < 0.8 * capitaux:
        prioritaires.append(
            f"Prix peu crédible pour le cédant : {k_euros(moic.prix_des_titres)} de titres pour "
            f"{k_euros(capitaux)} de capitaux propres. Le MOIC est sans doute surestimé"
        )
    categorie = next((c.valeur for c in situation if c.libelle.startswith("Catégorie")), None)
    if categorie in ("ETI", "GE"):
        prioritaires.append(
            f"Appartient sans doute à un groupe (catégorie {categorie}) : vérifier qui peut vendre"
        )
    risques = [
        f"{a.libelle} : {_valeur(a)}" if a.unite != "texte" else a.libelle for a in finance.alertes
    ]
    risques += [
        f"{c.libelle} ({c.jour})"
        for c in situation
        if c.source == "bodacc" and c.unite == "texte" and "la cible" in c.libelle
    ]
    for p in pairs.positions if pairs else ():
        d = p.distribution
        if d.indicateur.startswith("Taux"):
            texte = f"{d.indicateur} de {taux(p.cible)}, médiane des pairs {taux(d.mediane)}"
            if p.quartile >= 3:
                forces.append(texte)
            elif p.quartile == 1:
                risques.append(texte)
        elif p.quartile == 1:
            forces.append("Clients qui paient plus vite que chez trois quarts des pairs")
        elif p.quartile == 4:
            risques.append("Clients qui paient plus lentement que chez trois quarts des pairs")
    if dernier.dette_nette <= 0:
        forces.append(f"Trésorerie nette positive : {k_euros(-dernier.dette_nette)}")
    elif dernier.ebitda > 0 and dernier.dette_nette / dernier.ebitda < 1.5:
        forces.append(f"Peu de dette : {fois(dernier.dette_nette / dernier.ebitda)} l'EBITDA")
    if finance.croissance_annuelle is not None and finance.croissance_annuelle > 0.03:
        forces.append(f"Croissance de {taux(finance.croissance_annuelle)} par an")
    if moic and moic.moic_sans_ia < 1 <= moic.moic["central"]:
        risques.append(
            f"Sans gain IA, le capital est perdu : MOIC central de {fois(moic.moic_sans_ia)}"
        )
    if moic and moic.moic["bas"] < 1:
        risques.append(f"Perte en capital dans le scénario bas : MOIC {fois(moic.moic['bas'])}")
    if dependance.part_par_defaut >= 0.5:
        risques.append("Dépendance aux personnes clés encore inconnue pour l'essentiel")
    elif dependance.score >= 50:
        risques.append(f"Dépendance aux personnes clés élevée : {dependance.score:.0f} sur 100")
    return forces, prioritaires + risques


def _valeur(constat: Constat) -> str:
    if not isinstance(constat.valeur, float | int):
        return str(constat.valeur)
    return {
        "euros": k_euros(constat.valeur),
        "taux": taux(constat.valeur),
        "ratio": fois(constat.valeur),
        "jours": f"{constat.valeur:.0f} jours",
    }.get(constat.unite, f"{constat.valeur:.0f}")


def _verdict(
    moic: simulation.ResultatMoic | None,
    impossible: str | None,
    vise: float,
    defaut: float,
    capitaux: float | None,
) -> list[str]:
    if moic is None:
        return [
            f"MOIC non calculable. {impossible}.",
            "Un expert partirait de l'actif net et d'un EBITDA normatif, celui d'une année normale"
            + (f". Capitaux propres des comptes : {k_euros(capitaux)}." if capitaux else "."),
            "Relancer avec --ebitda-normatif pour simuler ce cas. Le reste est valable.",
        ]
    central = moic.moic["central"]
    place = "au-dessus" if central >= vise else "en dessous"
    ia = central - moic.moic_sans_ia
    return [
        f"MOIC central de {fois(central)}, {place} de l'objectif de {fois(vise)} ; "
        f"de {fois(moic.moic['bas'])} à {fois(moic.moic['haut'])} selon les scénarios.",
        f"Sans aucun gain IA, le MOIC central est de {fois(moic.moic_sans_ia)} : "
        f"l'IA en apporte {fois(ia)}, à titre d'hypothèse.",
        f"{taux(defaut, 0)} du score de dépendance repose sur des valeurs par défaut : "
        "la data room peut changer ce résultat.",
    ]


def evaluer(cible: Cible, *arguments: Any, **options: Any) -> Screening:
    """Voir `_evaluer`. Les montants s'écrivent dans la monnaie du marché."""
    with en_monnaie(regles(cible.marche).monnaie):
        return _evaluer(cible, *arguments, **options)


def _evaluer(
    cible: Cible,
    comptes: Sequence[ComptesAnnuels],
    source: str,
    intelligence: ext.Intelligence | None,
    lu_le: date,
    analyste: str | None,
    *,
    client: ClientExterne | None = None,
    fiche: Fiche | None = None,
    mesures: dep.MesuresDependance | None = None,
    indices: Sequence[moats.IndiceMoat] = (),
    grille: moats.GrilleDonnees | None = None,
    retraitements: Sequence[fin.Retraitement] = (),
    ajustements: Mapping[str, float] | None = None,
    p: ParametresScreening | None = None,
) -> Screening:
    """`ajustements` remplace des hypothèses : multiple_entree, multiple_sortie, dette, duree."""
    p = p or parametres_du_marche(cible.marche)
    parametres = parametres_de_depart()
    finance = fin.analyser(comptes, source, lu_le, p.anciennete_maximale_mois, retraitements)
    if intelligence is not None:
        pass
    elif client is not None and cible.marche == "canada":
        intelligence = ext.etudier_canada(client, cible.nom, cible.code_naf, lu_le)
    elif client is not None and fiche is not None:
        intelligence = ext.etudier(client, fiche, finance, lu_le, p.pairs_minimum)
    elif client is not None and cible.code_naf:
        pairs = ext.comparer_aux_pairs(
            client, cible.code_naf, None, finance, lu_le, p.pairs_minimum
        )
        intelligence = ext.Intelligence(
            situation=(),
            marche_local=(),
            signaux=(),
            conjoncture=tuple(ext.conjoncture(finance, pairs, lu_le)),
            pairs=pairs,
        )
    else:
        intelligence = ext.Intelligence(
            situation=(), marche_local=(), signaux=(), conjoncture=(), pairs=None
        )
    pairs = intelligence.pairs
    notes = moats.noter(finance, pairs, indices, grille)
    # Hors distribution, matières et sous-traitance passent souvent en charges externes : la
    # marge brute surestimerait ce que l'entreprise perd avec un client.
    dernier = finance.dernier
    exposee = dernier.marge_brute if cible.secteur == "distribution" else dernier.valeur_ajoutee
    dependance = dep.evaluer(
        mesures or dep.MesuresDependance(), exposee, finance.ebitda_retraite, p
    )
    ia = potentiel.estimer(finance.dernier.personnel, cible.secteur, parametres, p)

    h = simulation.hypotheses_par_defaut(finance, pairs.croissance_mediane if pairs else None, p)
    if ajustements:
        h = simulation.HypothesesAnalyste.model_validate({**h.model_dump(), **ajustements})
    leviers: dict[NomScenario, list[Levier]] = {
        s: simulation.preparer_leviers(ia, dependance, cible.secteur, s, h.duree, parametres)
        for s in SCENARIOS
    }
    if not (analyste or "").strip():
        raise LeviersNonValides(leviers["central"])
    assert analyste is not None
    moic, impossible = None, None
    try:
        moic = simulation.calculer(
            uuid5(NAMESPACE_URL, cible.siren or cible.nom),
            cible.secteur,
            finance,
            {s: simulation.valider_leviers(x, analyste) for s, x in leviers.items()},
            h,
            p,
            analyste,
        )
    except simulation.SimulationImpossible as erreur:
        impossible = str(erreur)
    forces, risques = _forces_et_risques(finance, pairs, dependance, moic, intelligence.situation)
    return Screening(
        cible=cible,
        etabli_le=lu_le,
        verdict=tuple(
            _verdict(
                moic, impossible, p.moic_vise, dependance.part_par_defaut, dernier.capitaux_propres
            )
        ),
        forces=tuple(forces[:5]),
        risques=tuple(risques[:5]),
        chiffres_cles=tuple(_chiffres_cles(finance)),
        finance=finance,
        intelligence=intelligence,
        moats=tuple(notes),
        dependance=dependance,
        potentiel=ia,
        moic=moic,
        moic_impossible=impossible,
        moic_vise=p.moic_vise,
        questions=(*fin.QUESTIONS, *dep.questions(dependance), *moats.questions(notes)),
    )


def enregistrer(depot: Depot, screening: Screening, comptes: Sequence[ComptesAnnuels]) -> None:
    """Garde comptes, entrées du gabarit et MOATs en base, tous au statut `propose`."""
    propre = screening.cible.marche == "canada"
    source = "document:etats_financiers" if propre else f"systeme:{source_comptes.SOURCE}"
    # Deux clôtures dans la même année : seule la plus récente est gardée.
    par_annee = {c.cloture.year: c for c in sorted(comptes, key=lambda c: c.cloture)}
    for annee, annuel in par_annee.items():
        for x in annuel.lignes:
            depot.ajouter(Compte(**x.model_dump(), exercice=annee, source=source, confiance=1))
    dernier = screening.finance.dernier
    for code, valeur in (
        ("REVENUE", dernier.chiffre_affaires),
        ("COGS", dernier.consommations),
        ("OPEX", dernier.marge_brute - screening.finance.ebitda_retraite),
        ("DSO", dernier.dso),
        ("DIO", dernier.dio),
        ("DPO", dernier.dpo),
    ):
        depot.ajouter(MetriqueEntree(code=code, valeur=valeur, source=source, confiance=0.9))
    moats.enregistrer(depot, screening.moats)
