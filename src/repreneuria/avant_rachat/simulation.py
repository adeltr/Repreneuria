"""MOIC du screening. Tout MOIC vient du moteur de scénarios : ce module ne fait que préparer
ses entrées et lire ses résultats."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from repreneuria.avant_rachat.dependance import Dependance
from repreneuria.avant_rachat.finance import AnalyseFinanciere
from repreneuria.avant_rachat.format import taux
from repreneuria.avant_rachat.parametres import ParametresScreening
from repreneuria.avant_rachat.potentiel import PotentielIA
from repreneuria.coeur.domaine.modeles import (
    Hypothese,
    Levier,
    LevierDeScenario,
    Metrique,
    Modele,
    Scenario,
)
from repreneuria.coeur.gabarits.registre import gabarit_du_secteur
from repreneuria.coeur.moteur.scenario import simuler
from repreneuria.coeur.valeur.parametres import SCENARIOS, NomScenario, Parametres
from repreneuria.coeur.valeur.vers_leviers import montee_en_charge
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif

IA, DEPENDANCE = "potentiel-ia", "dependance"


class SimulationImpossible(ValueError):
    """Les chiffres ne permettent pas de calculer un MOIC qui ait un sens."""


class HypothesesAnalyste(Modele):
    multiple_entree: float
    multiple_sortie: float
    dette: float
    duree: int
    taux_interet: float
    croissance: dict[NomScenario, float]


class Contribution(Modele):
    libelle: str
    moic: float


class Sensibilite(Modele):
    multiple_entree: float
    part_du_potentiel_ia: float
    moic: float


class ResultatMoic(Modele):
    hypotheses: HypothesesAnalyste
    flux_annuel: float
    prix_des_titres: float  # valeur d'entreprise moins la dette nette des comptes
    fonds_propres: float
    ebitda_sortie: dict[NomScenario, float]
    moic: dict[NomScenario, float]
    moic_sans_ia: float
    decomposition: tuple[Contribution, ...]
    sensibilite: tuple[Sensibilite, ...]
    leviers: tuple[Levier, ...]
    leviers_valides_par: str


def hypotheses_par_defaut(
    finance: AnalyseFinanciere, croissance_des_pairs: float | None, p: ParametresScreening
) -> HypothesesAnalyste:
    bas, haut = p.croissance_bornes
    centrale = min(haut, max(bas, croissance_des_pairs or 0.0))
    ecart = p.croissance_ecart_scenarios
    return HypothesesAnalyste(
        multiple_entree=p.multiple,
        multiple_sortie=p.multiple,
        dette=max(0.0, p.dette_sur_ebitda * finance.ebitda_retraite),
        duree=p.duree,
        taux_interet=p.taux_interet,
        croissance={"bas": centrale - ecart, "central": centrale, "haut": centrale + ecart},
    )


def flux_annuel(finance: AnalyseFinanciere, h: HypothesesAnalyste, p: ParametresScreening) -> float:
    """Flux disponible avant variation du BFR. Investissements estimés aux amortissements."""
    interets = h.dette * h.taux_interet
    amortissements = finance.dernier.amortissements
    impot = max(0.0, finance.ebitda_retraite - amortissements - interets) * p.taux_impot
    return finance.ebitda_retraite - amortissements - interets - impot


def preparer_leviers(
    potentiel: PotentielIA,
    dependance: Dependance,
    secteur: str,
    scenario: NomScenario,
    duree: int,
    parametres: Parametres,
) -> list[Levier]:
    """Deux leviers, au statut `hypothese` : le moteur les refuse tant qu'ils y restent."""
    facteur = montee_en_charge(duree, parametres)
    commun = {
        "type_delta": "absolute",
        "delai_impact_jours": parametres.delai_impact_jours,
        "source": "analyste",
        "statut": "hypothese",
    }
    leviers = [
        Levier.model_validate(
            {
                **commun,
                "id": IA,
                "noeud_id": "OPEX",
                "libelle": "Potentiel IA estimé",
                "mecanisme": "Temps libéré par des agents dans les fonctions de l'entreprise",
                "categorie": "COST_OPS",
                "code_metrique": "OPEX",
                "delta_attendu": -potentiel.gain_net[scenario] * facteur,
                "effort": "eleve",
                "confiance": 0.3,
                "base_confiance": (
                    f"Profil de secteur « {potentiel.profil} » appliqué à la masse salariale "
                    f"des comptes ; aucune tâche observée. Montée en charge : {facteur:.0%}."
                ),
            }
        ),
        Levier.model_validate(
            {
                **commun,
                "id": DEPENDANCE,
                "noeud_id": "REVENUE",
                "libelle": "Marge perdue au départ de personnes clés",
                "mecanisme": "Clients qui suivent la personne ; exprimé en marge",
                "categorie": "VOLUME",
                "code_metrique": "REVENUE",
                "delta_attendu": -dependance.perte[scenario],
                "effort": "moyen",
                "confiance": 0.3,
                "base_confiance": (
                    f"Score de {dependance.score:.0f} sur 100, dont "
                    f"{dependance.part_par_defaut:.0%} du poids par défaut."
                ),
            }
        ),
    ]
    for levier in leviers:
        vocabulaire_actif(secteur).controler_levier(levier)
    return leviers


def valider_leviers(leviers: Sequence[Levier], analyste: str) -> list[Levier]:
    """Décision explicite de l'analyste, sans laquelle aucune simulation n'a lieu."""
    if not analyste.strip():
        raise ValueError("La validation des leviers porte le nom de l'analyste")
    return [x.model_copy(update={"statut": "valide"}) for x in leviers]


def _jouer(
    metriques: Sequence[Metrique],
    leviers: Sequence[Levier],
    hypotheses: Mapping[str, float],
    parts: Mapping[str, float] | None = None,
) -> dict[str, float]:
    scenario = Scenario(
        id="screening",
        leviers=tuple(
            LevierDeScenario(
                levier_id=x.id,
                delta=x.delta_attendu * (parts or {}).get(x.id, 1.0),
                type_delta=x.type_delta,
            )
            for x in leviers
        ),
        hypotheses=tuple(Hypothese(code_metrique=c, valeur=v) for c, v in hypotheses.items()),
    )
    return {r.code_metrique: r.valeur for r in simuler(scenario, metriques, leviers)}


def calculer(
    entreprise_id: UUID,
    secteur: str,
    finance: AnalyseFinanciere,
    leviers: Mapping[NomScenario, Sequence[Levier]],
    h: HypothesesAnalyste,
    p: ParametresScreening,
    analyste: str,
) -> ResultatMoic:
    dernier = finance.dernier
    if finance.ebitda_retraite <= 0:
        raise SimulationImpossible("EBITDA nul ou négatif : un multiple d'EBITDA n'a pas de sens")
    if finance.ebitda_retraite < p.marge_minimale * dernier.chiffre_affaires:
        raise SimulationImpossible(
            f"EBITDA inférieur à {taux(p.marge_minimale, 0)} du chiffre d'affaires : "
            "un multiple n'en dit pas la valeur"
        )
    if finance.ebitda_retraite * h.multiple_entree <= dernier.dette_nette:
        raise SimulationImpossible("La dette nette dépasse le prix : les titres ne valent rien")
    if h.dette >= finance.ebitda_retraite * h.multiple_entree:
        raise SimulationImpossible("La dette couvre tout le prix : aucun fonds propre investi")
    flux = flux_annuel(finance, h, p)
    metriques = gabarit_du_secteur(secteur).instancier(
        entreprise_id,
        {
            "REVENUE": dernier.chiffre_affaires,
            "COGS": dernier.consommations,
            # Les retraitements corrigent les charges d'exploitation.
            "OPEX": dernier.marge_brute - finance.ebitda_retraite,
            "REVENUE_GROWTH": h.croissance["central"],
            "OPEX_GROWTH": h.croissance["central"],
            "DSO": dernier.dso,
            "DIO": dernier.dio,
            "DPO": dernier.dpo,
            "ENTRY_MULTIPLE": h.multiple_entree,
            "EXIT_MULTIPLE": h.multiple_sortie,
            "HOLD_YEARS": h.duree,
            "NET_DEBT_ENTRY": h.dette,
            "FCF_ANNUAL": flux,
        },
    )

    def croissance(rythme: float) -> dict[str, float]:
        # Même rythme pour les charges : aucun gain de marge supposé par la croissance.
        return {"REVENUE_GROWTH": rythme, "OPEX_GROWTH": rythme}

    par_scenario = {
        s: _jouer(metriques, leviers[s], croissance(h.croissance[s])) for s in SCENARIOS
    }
    central = {x.id: x for x in leviers["central"]}
    # Chaque étape ajoute un effet à la précédente ; l'ordre influe un peu sur le partage.
    etapes: list[tuple[str, list[Levier], dict[str, float]]] = [
        (
            "Mise de départ",
            [],
            {**croissance(0), "FCF_ANNUAL": 0, "EXIT_MULTIPLE": h.multiple_entree},
        ),
        ("Désendettement", [], {**croissance(0), "EXIT_MULTIPLE": h.multiple_entree}),
        ("Croissance", [], {"EXIT_MULTIPLE": h.multiple_entree}),
        ("Variation du multiple", [], {}),
        ("Gain IA", [central[IA]], {}),
        ("Perte liée à la dépendance", [central[IA], central[DEPENDANCE]], {}),
    ]
    decomposition, precedent = [], 0.0
    for libelle, retenus, hypotheses in etapes:
        moic = _jouer(metriques, retenus, hypotheses)["MOIC"]
        decomposition.append(Contribution(libelle=libelle, moic=moic - precedent))
        precedent = moic
    sensibilite = [
        Sensibilite(
            multiple_entree=multiple,
            part_du_potentiel_ia=part,
            moic=_jouer(metriques, leviers["central"], {"ENTRY_MULTIPLE": multiple}, {IA: part})[
                "MOIC"
            ],
        )
        for multiple in (h.multiple_entree - 1, h.multiple_entree, h.multiple_entree + 1)
        if finance.ebitda_retraite * multiple > h.dette
        for part in (0.0, 0.5, 1.0)
    ]
    return ResultatMoic(
        hypotheses=h,
        flux_annuel=flux,
        prix_des_titres=finance.ebitda_retraite * h.multiple_entree - dernier.dette_nette,
        fonds_propres=par_scenario["central"]["EQUITY_ENTRY"],
        ebitda_sortie={s: par_scenario[s]["EBITDA_EXIT"] for s in SCENARIOS},
        moic={s: par_scenario[s]["MOIC"] for s in SCENARIOS},
        moic_sans_ia=_jouer(metriques, [central[DEPENDANCE]], {})["MOIC"],
        decomposition=tuple(decomposition),
        sensibilite=tuple(sensibilite),
        leviers=tuple(leviers["central"]),
        leviers_valides_par=analyste.strip(),
    )
