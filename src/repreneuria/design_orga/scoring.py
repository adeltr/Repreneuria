"""E5.5 — Où placer les agents, et combien cela rapporte.

La valeur vient du modèle de valeur, le MOIC du moteur de scénarios. Une tâche sans voie de
capture confirmée n'affiche aucun euro.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date
from uuid import UUID

from repreneuria.avant_rachat import dependance as dep
from repreneuria.avant_rachat import finance as fin
from repreneuria.avant_rachat import potentiel, simulation
from repreneuria.avant_rachat.format import etp, fois, k_euros, taux
from repreneuria.avant_rachat.parametres import ParametresScreening
from repreneuria.coeur.domaine.modeles import Levier, Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Compte
from repreneuria.coeur.valeur.leviers import EncaissementPlusRapide
from repreneuria.coeur.valeur.parametres import SCENARIOS, Mode, NomScenario, Parametres
from repreneuria.coeur.valeur.valeur import ValeurTache, Valorisation
from repreneuria.coeur.valeur.vers_leviers import leviers_des_taches, montee_en_charge
from repreneuria.design_orga.libelles import AGENTS, SERVICES, VOIES
from repreneuria.design_orga.parametres import ParametresDesign
from repreneuria.design_orga.tables import NotationTache
from repreneuria.design_orga.vue import Vue
from repreneuria.donnees.reel.comptes import ComptesAnnuels, LigneDeCompte

MODES: Mapping[Mode, str] = {
    "humain": "humain",
    "augmente": "assisté",
    "automatise": "automatisé",
}
VENTES = ("707", "706", "701")


class LigneTache(Modele):
    id: UUID
    libelle: str
    role: str
    processus: str
    cout: float
    note: float
    mode: Mode
    type_agent: str | None
    service: str | None
    voie: str
    confirmee: bool
    etp_liberes: float  # scénario central, avant supervision
    valeur: dict[NomScenario, float]  # nulle sans confirmation
    priorite: float | None
    evolution: str | None = None  # travail qui disparaît en partie sans agent, et pourquoi


class SopCandidate(Modele):
    processus: str
    taches: tuple[str, ...]
    agents: tuple[str, ...]
    services: tuple[str, ...]
    etp_liberes: float
    valeur: dict[NomScenario, float]
    priorite: float
    a_confirmer: int  # tâches sans voie de capture confirmée


class ComparaisonMoic(Modele):
    avant: dict[NomScenario, float]
    dependance_seule: dict[NomScenario, float]
    apres: dict[NomScenario, float]
    gain_ia_avant: float
    gain_ia_apres: float
    dependance_avant: float
    dependance_apres: float
    explications: tuple[str, ...]


class Scoring(Modele):
    taches: tuple[LigneTache, ...]
    sops: tuple[SopCandidate, ...]
    total: dict[NomScenario, float]
    tresorerie_potentielle: float
    marge_par_point_de_transformation: float | None
    comparaison: ComparaisonMoic | None
    raison_sans_moic: str | None
    contient_non_valides: bool


def comptes_annuels(depot: Depot, siren: str = "000000000") -> list[ComptesAnnuels]:
    """Balance validée ou proposée, au format du screening."""
    par_annee: dict[int, list[Compte]] = defaultdict(list)
    for c in depot.lister(Compte, ["valide", "propose"]):
        par_annee[c.exercice].append(c)
    return [
        ComptesAnnuels(
            siren=siren,
            cloture=date(annee, 12, 31),
            chiffre_affaires=sum(c.montant for c in lignes if c.numero_pcg in VENTES),
            lignes=tuple(
                LigneDeCompte(numero_pcg=c.numero_pcg, libelle=c.libelle, montant=c.montant)
                for c in lignes
            ),
        )
        for annee, lignes in sorted(par_annee.items(), reverse=True)
    ]


def lignes(
    valorisation: Valorisation,
    vue: Vue,
    notations: Mapping[UUID, NotationTache],
    parametres: Parametres,
) -> list[LigneTache]:
    """Par priorité, puis par temps libéré."""
    taches = {t.id: t for t in vue.taches}
    resultat = []
    for v in valorisation.taches:
        vues, notation = taches.get(v.tache.id), notations.get(v.tache.id)
        role = vue.role(vues.role_id) if vues else None
        if vues is None or role is None or v.mode is None or v.note is None:
            continue
        libere = (
            parametres.part_liberee[v.mode]["central"]
            * vues.part
            * role.effectif
            * v.part_restante("central")
        )
        resultat.append(
            LigneTache(
                id=v.tache.id,
                libelle=v.tache.libelle,
                role=role.intitule,
                processus=v.tache.processus or "Sans processus",
                cout=v.cout_an,
                note=v.note,
                mode=v.mode,
                type_agent=notation.type_agent if notation and v.mode != "humain" else None,
                service=notation.service if notation else None,
                voie=v.tache.voie_capture
                if v.est_comptee
                else notation.voie_capture
                if notation
                else "confort",
                confirmee=v.est_comptee,
                etp_liberes=libere,
                valeur={s: _comptable(v, s) for s in SCENARIOS},
                priorite=v.priorite(),
                evolution=_evolution(v),
            )
        )
    return sorted(resultat, key=lambda x: (-(x.priorite or 0), -x.etp_liberes, x.libelle))


def _evolution(v: ValeurTache) -> str | None:
    if v.evolution is None:
        return None
    return (
        f"{v.evolution.libelle} : {taux(1 - v.part_restante('central'), 0)} de « "
        f"{v.tache.libelle} » disparaîtrait sans agent et n'est pas compté (hypothèse, "
        f"de {taux(1 - v.part_restante('haut'), 0)} à {taux(1 - v.part_restante('bas'), 0)}). "
        f"{v.evolution.base}"
    )


def _comptable(v: ValeurTache, scenario: NomScenario) -> float:
    """Le temps rendu à la vente ne compte qu'après mesure de ce qu'il rapporte."""
    if v.tache.voie_capture == "reaffectation_vente":
        return 0.0
    return v.montants(scenario).valeur_nette


def sops_candidates(taches: Sequence[LigneTache]) -> list[SopCandidate]:
    """Une SOP enchaîne les tâches d'un même processus qu'un agent peut prendre ou aider."""
    par_processus: dict[str, list[LigneTache]] = defaultdict(list)
    for t in taches:
        if t.mode != "humain":
            par_processus[t.processus].append(t)
    sops = [
        SopCandidate(
            processus=nom,
            taches=tuple(t.libelle for t in groupe),
            agents=tuple(sorted({t.type_agent for t in groupe if t.type_agent})),
            services=tuple(sorted({t.service for t in groupe if t.service})),
            etp_liberes=sum(t.etp_liberes for t in groupe),
            valeur={s: sum(t.valeur[s] for t in groupe) for s in SCENARIOS},
            priorite=sum(t.priorite or 0 for t in groupe),
            a_confirmer=sum(not t.confirmee for t in groupe),
        )
        for nom, groupe in par_processus.items()
    ]
    return sorted(sops, key=lambda s: (-s.valeur["central"], -s.etp_liberes))


def encaissement(vue: Vue, ca: float, taches: Sequence[LigneTache], p: ParametresDesign) -> float:
    """Trésorerie qu'une relance systématique libérerait. Hypothèse, jamais comptée ici."""
    retard = max(0.0, vue.indicateurs.get("Retard moyen de règlement", 0))
    visees = frozenset(t.id for t in taches if t.service == "recouvrement")
    levier = EncaissementPlusRapide(
        cle="encaissement",
        libelle="Relances systématiques",
        taches=visees,
        origine_chiffres="Retard moyen lu dans les factures",
        jours_gagnes=retard * p.part_du_retard_reprise,
    )
    return -levier.delta() * ca / 365


def comparer_moic(
    entreprise_id: UUID,
    secteur: str,
    finance: fin.AnalyseFinanciere,
    valorisation: Valorisation,
    mesures: dep.MesuresDependance,
    parametres: Parametres,
    ps: ParametresScreening,
    analyste: str,
    realise: Mapping[str, float] | None = None,
) -> ComparaisonMoic:
    """`realise` : par processus, valeur annuelle mesurée (E7.4), qui remplace la prévision.

    Mêmes hypothèses financières avant et après : seuls le gain IA et la dépendance changent."""
    h = simulation.hypotheses_par_defaut(finance, None, ps)
    dernier = finance.dernier
    exposee = dernier.marge_brute if secteur == "distribution" else dernier.valeur_ajoutee
    estime = potentiel.estimer(dernier.personnel, secteur, parametres, ps)
    avant_dep = dep.evaluer(dep.MesuresDependance(), exposee, finance.ebitda_retraite, ps)
    apres_dep = dep.evaluer(mesures, exposee, finance.ebitda_retraite, ps)

    def moic(
        dependance: dep.Dependance, ia: Mapping[NomScenario, float] | None
    ) -> dict[NomScenario, float]:
        leviers: dict[NomScenario, list[Levier]] = {}
        for s in SCENARIOS:
            prets = simulation.preparer_leviers(estime, dependance, secteur, s, h.duree, parametres)
            if ia is not None:
                prets = [
                    x.model_copy(
                        update={
                            "delta_attendu": ia[s],
                            "base_confiance": "Somme des leviers de tâches validés",
                        }
                    )
                    if x.id == simulation.IA
                    else x
                    for x in prets
                ]
            leviers[s] = simulation.valider_leviers(prets, analyste)
        return simulation.calculer(entreprise_id, secteur, finance, leviers, h, ps, analyste).moic

    gains = {
        s: sum(
            -mesuree * montee_en_charge(h.duree, parametres)
            if (mesuree := (realise or {}).get(x.id.split(":")[1])) is not None
            else x.delta_attendu
            for x in leviers_des_taches(valorisation, s, h.duree, parametres)
            if x.statut == "valide"
        )
        for s in SCENARIOS
    }
    comptees = [t for t in valorisation.taches if t.est_comptee]
    ecart = -gains["central"] - estime.gain_net["central"]
    sens = "de plus" if ecart >= 0 else "de moins"
    explications = [
        f"Avant rachat, le gain IA était estimé à {k_euros(estime.gain_net['central'])} par an "
        "d'après la masse salariale et des métiers types. Tâche par tâche, il est de "
        f"{k_euros(-gains['central'])} : {k_euros(abs(ecart))} {sens}.",
        f"{len(comptees)} tâches sur {len(valorisation.taches)} ont une voie de capture "
        "confirmée. Les autres valent zéro, même si un agent leur fait gagner du temps.",
        f"Le score de dépendance passe de {avant_dep.score:.0f} à {apres_dep.score:.0f} sur 100 : "
        "les données de l'entreprise remplacent des valeurs prudentes.",
        "Le gain par tâche suppose qu'un agent libère de 60 à 85 % du temps d'une tâche "
        "automatisée et de 20 à 40 % d'une tâche assistée. Ces parts ne sont mesurées sur aucun "
        "cas réel : tant qu'elles ne le sont pas, retenir la deuxième ligne pour décider.",
        *(f"{texte}." for v in valorisation.taches if (texte := _evolution(v))),
    ]
    return ComparaisonMoic(
        avant=moic(avant_dep, None),
        dependance_seule=moic(apres_dep, None),
        apres=moic(apres_dep, gains),
        gain_ia_avant=estime.gain_net["central"],
        gain_ia_apres=-gains["central"],
        dependance_avant=avant_dep.score,
        dependance_apres=apres_dep.score,
        explications=tuple(explications),
    )


def _agents(types: Sequence[str]) -> str:
    return ", ".join(AGENTS[a] for a in types) or "—"


def rendre(s: Scoring, seuil_etp: float = 1.0) -> str:
    def euros(t: LigneTache | SopCandidate, scenario: NomScenario) -> str:
        if isinstance(t, LigneTache) and not t.confirmee:
            return "à confirmer"
        if isinstance(t, SopCandidate) and t.a_confirmer == len(t.taches):
            return "à confirmer"
        return k_euros(t.valeur[scenario])

    corps = ["# Scoring : où placer les agents", ""]
    if s.comparaison:
        c = s.comparaison
        corps += [
            "## MOIC recalculé",
            "",
            "| | Bas | Central | Haut |",
            "|---|---|---|---|",
            "| Estimation d'avant rachat | "
            + " | ".join(fois(c.avant[x]) for x in SCENARIOS)
            + " |",
            "| Dépendance mesurée, gain IA inchangé | "
            + " | ".join(fois(c.dependance_seule[x]) for x in SCENARIOS)
            + " |",
            "| Avec les tâches et les données de l'entreprise | "
            + " | ".join(fois(c.apres[x]) for x in SCENARIOS)
            + " |",
            "",
            *(f"- {x}" for x in c.explications),
            "- Les trois lignes partagent prix, dette, durée et croissance : seuls le gain IA et "
            "la dépendance changent.",
            "",
        ]
    else:
        corps += ["## MOIC", "", f"Non calculé. {s.raison_sans_moic}", ""]
    corps += [
        "## Valeur par an, en cinq lignes",
        "",
        "| Ligne | Bas | Central | Haut | État |",
        "|---|---|---|---|---|",
        "| Temps | "
        + " | ".join(k_euros(s.total[x]) for x in SCENARIOS)
        + " | Voies de capture confirmées seulement |",
        "| Autres coûts | — | — | — | Aucun historique d'avoirs ni de pénalités fourni |",
        f"| Trésorerie, une seule fois | — | {k_euros(s.tresorerie_potentielle)} | — | "
        "Hypothèse, hors MOIC |",
        "| Chiffre d'affaires | — | "
        + (
            f"{k_euros(s.marge_par_point_de_transformation)} par point"
            if s.marge_par_point_de_transformation is not None
            else "—"
        )
        + " | — | Marge brute si 1 % de devis en plus est accepté. Non compté |",
        "| Risque de dépendance | — | "
        + (
            f"{s.comparaison.dependance_avant:.0f} → {s.comparaison.dependance_apres:.0f} sur 100"
            if s.comparaison
            else "—"
        )
        + " | — | Effet de la mesure, pas encore des SOPs |",
        "",
        "## SOPs candidates, par valeur",
        "",
        "| Processus | Tâches | Agents | ETP libérés | Valeur centrale | À confirmer |",
        "|---|---|---|---|---|---|",
    ]
    corps += [
        f"| {x.processus} | {' ; '.join(x.taches)} | {_agents(x.agents)} | "
        f"{etp(x.etp_liberes)} | {euros(x, 'central')} | {x.a_confirmer or 'non'} |"
        for x in s.sops
    ]
    par_service: dict[str, list[LigneTache]] = defaultdict(list)
    for t in s.taches:
        if t.mode != "humain" and t.service:
            par_service[t.service].append(t)
    corps += [
        "",
        "## Par service",
        "",
        "| Service | Agents | Tâches | ETP libérés |",
        "|---|---|---|---|",
    ]
    corps += [
        f"| {SERVICES[nom]} | "
        f"{_agents(sorted({t.type_agent for t in groupe if t.type_agent}))} | {len(groupe)} | "
        f"{etp(sum(t.etp_liberes for t in groupe))} |"
        for nom, groupe in sorted(
            par_service.items(), key=lambda x: -sum(t.etp_liberes for t in x[1])
        )
    ]
    corps += [
        "",
        "## Tâches par priorité",
        "",
        "| Tâche | Rôle | Note | Mode | Agent | Voie de capture | Valeur centrale |",
        "|---|---|---|---|---|---|---|",
    ]
    corps += [
        f"| {t.libelle} | {t.role} | {taux(t.note, 0)} | {MODES[t.mode]} | "
        f"{_agents([t.type_agent] if t.type_agent else [])} | "
        f"{VOIES[t.voie]} | {euros(t, 'central')} |"
        for t in s.taches
        if t.mode != "humain"
    ]
    humaines = [t.libelle for t in s.taches if t.mode == "humain"]
    corps += ["", f"Restent entièrement humaines, {len(humaines)} tâches : {' ; '.join(humaines)}."]
    par_role: dict[str, float] = defaultdict(float)
    for t in s.taches:
        if t.confirmee and t.voie in ("depart_non_remplace", "embauche_evitee"):
            par_role[t.role] += t.etp_liberes
    fragiles = [f"{r} ({etp(n)} ETP)" for r, n in par_role.items() if n < seuil_etp]
    corps += [
        "",
        "## À valider",
        "",
        "- La voie de capture de chaque tâche : sans elle, le gain de temps ne vaut rien.",
        "- Les notes, qui découlent des catégories choisies par le modèle.",
    ]
    if fragiles:
        corps.append(
            f"- **Moins d'un poste libéré** : {', '.join(fragiles)}. Un départ non remplacé "
            "n'y est pas crédible tel quel."
        )
    if s.contient_non_valides:
        corps.append("- **Brouillon** : une partie des faits n'a pas été validée.")
    return "\n".join(corps) + "\n"
