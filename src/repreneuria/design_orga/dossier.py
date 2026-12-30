"""Enchaîne les cinq sous-étapes et écrit le dossier de design."""

from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.systemes import mesures_de_dependance
from repreneuria.avant_rachat import finance as fin
from repreneuria.avant_rachat.dependance import MesuresDependance
from repreneuria.avant_rachat.format import etp, fois, k_euros, taux
from repreneuria.avant_rachat.parametres import parametres_screening
from repreneuria.avant_rachat.simulation import SimulationImpossible
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Capacite,
    Moat,
    Processus,
    Role,
    Tache,
    Unite,
)
from repreneuria.coeur.organisation.valorisation import donnees_de_valeur
from repreneuria.coeur.valeur.parametres import SCENARIOS, parametres_de_depart
from repreneuria.coeur.valeur.valeur import Valorisation, valoriser
from repreneuria.design_orga import capacites as cap
from repreneuria.design_orga import diagnostic as diag
from repreneuria.design_orga import scoring as sco
from repreneuria.design_orga import structure as struc
from repreneuria.design_orga.libelles import AGENTS
from repreneuria.design_orga.parametres import parametres_design
from repreneuria.design_orga.tables import NotationTache
from repreneuria.design_orga.taches import noter_taches, notes_depuis
from repreneuria.design_orga.vue import Vue, exiger_valides, lire_vue

ORIGINES_OBSERVEES = ("questionnaire", "entretien", "systeme")
ECART_TEMPS = 0.25


class Atelier:
    """Une entreprise, son dossier de sortie, et le mode brouillon."""

    def __init__(
        self, session: Session, depot: Depot, sortie: Path, brouillon: bool = False
    ) -> None:
        self.session = session
        self.depot = depot
        self._sortie = sortie
        self._brouillon = brouillon
        self._p = parametres_design()
        self._parametres = parametres_de_depart()

    def _ecrire(self, nom: str, texte: str) -> Path:
        self._sortie.mkdir(parents=True, exist_ok=True)
        chemin = self._sortie / nom
        chemin.write_text(texte, "utf-8")
        return chemin

    def _exiger_ontologie(self) -> None:
        tables = (Role, Unite, Processus, Tache, Affectation)
        exiger_valides(self.depot, tables, self._brouillon)

    def _exiger_notations(self) -> None:
        exiger_valides(self.depot, (Capacite, NotationTache), self._brouillon)
        if not self.depot.lister(NotationTache):
            raise ValueError("Aucune tâche classée : lancer d'abord `design taches`")

    def _finance(self) -> fin.AnalyseFinanciere:
        comptes = sco.comptes_annuels(self.depot)
        return fin.analyser(comptes, "balance de l'entreprise", comptes[0].cloture, 999)

    # --- sous-étapes

    def diagnostic(self) -> diag.Diagnostic:
        self._exiger_ontologie()
        ca = self._finance().dernier.chiffre_affaires
        resultat = diag.diagnostiquer(lire_vue(self.depot), self._p, ca)
        self._ecrire("diagnostic.md", diag.rendre(resultat))
        return resultat

    def capacites(self, client: ClientModele) -> list[cap.CapaciteEvaluee]:
        self._exiger_ontologie()
        exiger_valides(self.depot, (Moat,), self._brouillon)
        if not self._brouillon and not self.depot.lister(Moat):
            raise ValueError(
                "Aucun MOAT noté : la classe des capacités en dépend. Les noter dans la revue"
            )
        vue = lire_vue(self.depot)
        types = cap.types_de_capacites(self.depot.entreprise().secteur)
        moats = {k: (m.note, m.justification) for k, m in cap.lire_moats(self.depot).items()}
        nouvelles = not self.depot.lister(Capacite)
        liens = cap.rattacher(client, vue, types) if nouvelles else self._liens_existants(vue)
        # Une carte déjà relue garde ses classes, même si un MOAT change ensuite.
        classes = {} if nouvelles else {c.nom: c.classe for c in vue.capacites if c.classe}
        evaluees = cap.evaluer(vue, types, liens, moats, self._p, classes)
        if nouvelles:
            cap.enregistrer(self.depot, evaluees, types, self._p.moat_minimum)
            self.session.commit()
        else:
            cap.actualiser(self.depot, evaluees)
        orphelins = [x.nom for x in vue.processus if x.id not in liens]
        self._ecrire("capacites.md", cap.rendre(evaluees, orphelins, self._p))
        return evaluees

    @staticmethod
    def _liens_existants(vue: Vue) -> dict[UUID, str]:
        noms = {c.id: c.nom for c in vue.capacites}
        return {x.id: noms[x.capacite_id] for x in vue.processus if x.capacite_id in noms}

    def taches(self, client: ClientModele) -> int:
        self._exiger_ontologie()
        exiger_valides(self.depot, (Capacite,), self._brouillon)
        vue = lire_vue(self.depot)
        nombre = noter_taches(self.session, self.depot, client, {t.id: t.part for t in vue.taches})
        self._ecrire("taches.md", rendre_taches(vue))
        return nombre

    def structure(self, diagnostic: diag.Diagnostic | None = None) -> struc.Structure:
        self._exiger_ontologie()
        self._exiger_notations()
        vue = lire_vue(self.depot)
        _, lignes = self._valoriser(vue)
        types = {t.nom: t.domaine for t in cap.types_de_capacites(self.depot.entreprise().secteur)}
        differenciantes = [c.nom for c in vue.capacites if c.classe == "differenciante"]
        ids = {c.id for c in vue.capacites if c.classe == "differenciante"}
        processus = [x.nom for x in vue.processus if x.capacite_id in ids]
        roles = struc.roles_cibles(vue, lignes, self._p)
        cibles = struc.decisions(vue, lignes, self._p)
        resultat = struc.Structure(
            criteres=struc.choisir_criteres(diagnostic or self.diagnostic()),
            options=tuple(struc.construire_options(vue, types, differenciantes, self._p)),
            roles=tuple(roles),
            decisions=tuple(cibles),
            relais=tuple(struc.relais_a_nommer(vue, self._p)),
            controles=tuple(struc.controler(roles, cibles, lignes, processus, vue, self._p)),
            contient_non_valides=vue.contient_non_valides,
        )
        if not self._brouillon:
            struc.enregistrer_decisions(self.depot, cibles, vue)
        self._ecrire("structure-cible.md", struc.rendre(resultat, self._vagues(lignes, vue)))
        return resultat

    def scoring(self) -> sco.Scoring:
        self._exiger_ontologie()
        self._exiger_notations()
        vue = lire_vue(self.depot)
        valorisation, lignes = self._valoriser(vue)
        finance = self._finance()
        ca = finance.dernier.chiffre_affaires
        comparaison, raison = None, None
        try:
            comparaison = sco.comparer_moic(
                self.depot.entreprise_id,
                self.depot.entreprise().secteur,
                finance,
                valorisation,
                self._dependance(vue),
                self._parametres,
                parametres_screening(),
                "design organisationnel",
            )
        except SimulationImpossible as erreur:
            raison = str(erreur)
        devis = vue.indicateurs.get("Devis par an")
        panier = vue.indicateurs.get("Montant moyen d'une commande")
        resultat = sco.Scoring(
            taches=tuple(lignes),
            sops=tuple(sco.sops_candidates(lignes)),
            total={s: sum(t.valeur[s] for t in lignes) for s in SCENARIOS},
            tresorerie_potentielle=sco.encaissement(vue, ca, lignes, self._p),
            marge_par_point_de_transformation=devis
            * 0.01
            * panier
            * finance.dernier.taux_marge_brute
            if devis and panier
            else None,
            comparaison=comparaison,
            raison_sans_moic=raison,
            contient_non_valides=vue.contient_non_valides,
        )
        self._ecrire("scoring.md", sco.rendre(resultat))
        return resultat

    def moic_realise(self, realise: dict[str, float]) -> sco.ComparaisonMoic:
        """MOIC avec les valeurs mesurées à la place des prévisions, par le même moteur."""
        vue, _ = self.lignes_de_taches()
        return sco.comparer_moic(
            self.depot.entreprise_id,
            self.depot.entreprise().secteur,
            self._finance(),
            self._valoriser(vue)[0],
            self._dependance(vue),
            self._parametres,
            parametres_screening(),
            "mesure des SOPs",
            realise,
        )

    def tout(self, client: ClientModele) -> None:
        diagnostic = self.diagnostic()
        capacites = self.capacites(client)
        self.taches(client)
        structure = self.structure(diagnostic)
        scoring = self.scoring()
        entreprise = self.depot.entreprise().nom
        self._ecrire(
            "synthese.md", rendre_synthese(entreprise, diagnostic, capacites, structure, scoring)
        )

    def lignes_de_taches(self) -> tuple[Vue, list[sco.LigneTache]]:
        """Pour la suite (E6) : l'organisation et ses tâches notées."""
        self._exiger_ontologie()
        self._exiger_notations()
        vue = lire_vue(self.depot)
        return vue, self._valoriser(vue)[1]

    # --- commun

    def _dependance(self, vue: Vue) -> MesuresDependance:
        mesures = mesures_de_dependance(self.session, self.depot)
        ecrits = [x.est_ecrit for x in vue.processus]
        return mesures.model_copy(
            update={"part_processus_ecrits": sum(ecrits) / len(ecrits) if ecrits else None}
        )

    def _valoriser(self, vue: Vue) -> tuple[Valorisation, list[sco.LigneTache]]:
        """Les notations encore proposées servent au brouillon, sans jamais rien compter."""
        notations = {n.tache_id: n for n in self.depot.lister(NotationTache, ["valide", "propose"])}
        donnees = donnees_de_valeur(self.depot, inclure_proposes=self._brouillon)
        taches = []
        for t in donnees.taches:
            n = notations.get(t.id)
            if t.notes is None and n is not None:
                notes = notes_depuis(
                    n.entrees, n.regles, n.nature, n.tolerance_erreur, n.donnees_disponibles
                )
                t = t.model_copy(update={"notes": notes})
            taches.append(t)
        valorisation = valoriser(
            donnees.model_copy(update={"taches": tuple(taches)}), self._parametres
        )
        return valorisation, sco.lignes(valorisation, vue, notations, self._parametres)

    def _vagues(
        self, lignes: list[sco.LigneTache], vue: Vue
    ) -> list[tuple[str, tuple[str, ...], float]]:
        """Trois SOPs pour apprendre, puis cinq, puis le reste."""
        sops = sco.sops_candidates(lignes)
        effectifs = {r.intitule: r.effectif for r in vue.roles}
        vagues = []
        for nom, groupe in (
            ("1, pour apprendre", sops[:3]),
            ("2, si la première est mesurée utile", sops[3:8]),
            ("3", sops[8:]),
        ):
            if groupe:
                noms = {s.processus for s in groupe}
                roles = {t.role for t in lignes if t.processus in noms and t.mode != "humain"}
                vagues.append(
                    (nom, tuple(s.processus for s in groupe), sum(effectifs[r] for r in roles))
                )
        return vagues


def rendre_taches(vue: Vue) -> str:
    """Tableau par coût décroissant, avec l'origine de chaque estimation."""
    triees = sorted(vue.taches, key=lambda t: (-vue.cout_tache(t), t.libelle))
    masse = vue.masse_salariale
    observee = sum(vue.cout_tache(t) for t in triees if t.origine in ORIGINES_OBSERVEES)
    processus = {p.id: p.nom for p in vue.processus}
    corps = [
        "# Tâches",
        "",
        f"{len(triees)} tâches, pour {k_euros(sum(map(vue.cout_tache, triees)))} de masse "
        f"salariale sur {k_euros(masse)}.",
        "",
        f"{taux(observee / masse if masse else 0, 0)} de la masse salariale repose sur un "
        "questionnaire, un entretien ou un système. Le reste vient d'une saisie humaine.",
        "",
        "| Tâche | Rôle | Processus | Part du temps | Coût par an | Fois par an | Origine | "
        "Confiance |",
        "|---|---|---|---|---|---|---|---|",
    ]
    ecarts = []
    for t in triees:
        role = vue.role(t.role_id)
        frequence = f"{t.frequence_an:,.0f}".replace(",", "\u202f") if t.frequence_an else "—"
        corps.append(
            f"| {t.libelle} | {role.intitule if role else '—'} | "
            f"{processus.get(t.processus_id, '—') if t.processus_id else '—'} | "
            f"{taux(t.part, 0)} | {k_euros(vue.cout_tache(t))} | {frequence} | {t.origine} | "
            f"{taux(t.confiance, 0)} |"
        )
        if role and t.part and t.frequence_an and t.duree_min:
            declare = t.part * role.effectif * role.heures_an * 60
            if abs(t.frequence_an * t.duree_min - declare) > ECART_TEMPS * declare:
                ecarts.append(t.libelle)
    par_role = {r.intitule: sum(t.part for t in triees if t.role_id == r.id) for r in vue.roles}
    incomplets = [f"{r} ({taux(p, 0)})" for r, p in par_role.items() if abs(p - 1) > 0.001]
    corps += ["", "## À valider", ""]
    corps.append(
        f"- Rôles dont le temps ne fait pas 100 % : {', '.join(incomplets)}."
        if incomplets
        else "- Le temps de chaque rôle fait 100 %."
    )
    if ecarts:
        corps.append(
            f"- Fréquence et durée s'écartent de plus de 25 % du temps déclaré : "
            f"{' ; '.join(ecarts)}."
        )
    return "\n".join(corps) + "\n"


def rendre_synthese(
    nom: str,
    d: diag.Diagnostic,
    capacites: list[cap.CapaciteEvaluee],
    s: struc.Structure,
    v: sco.Scoring,
) -> str:
    distinctives = [c for c in capacites if c.classe == "differenciante"]
    corps = [f"# {nom} — synthèse du design organisationnel", "", "## Ce qui freine", ""]
    corps += [f"{i}. {c.titre}." for i, c in enumerate(d.constats, start=1)]
    corps += ["", "## Ce qui distingue l'entreprise", ""]
    corps += [
        f"- **{c.nom}** : maturité {c.actuelle} sur 5, {c.cible} visés." for c in distinctives
    ] or ["- Rien n'est établi : noter les MOATs avec les données de l'entreprise."]
    corps += ["", "## Ce qui est proposé", ""]
    corps.append(f"- Une organisation {s.retenue.nom.lower()}. {s.retenue.principe}.")
    liberes = sum(x.etp_liberes for x in v.taches)
    aides = sum(x.mode != "humain" for x in v.taches)
    corps.append(
        f"- Des agents sur {aides} tâches des {len(v.taches)}, pour {etp(liberes)} ETP de temps "
        "libéré en scénario central, avant supervision."
    )
    corps += [f"- {x}." for x in s.relais]
    corps += [
        f"- {x.libelle} : {x.note[0].lower()}{x.note[1:]}."
        for x in s.decisions
        if x.note != "Inchangée"
    ]
    corps += ["", "## Ce que cela vaut", ""]
    confirmees = sum(t.confirmee for t in v.taches)
    corps.append(
        f"- **{k_euros(v.total['central'])} par an** en scénario central, de "
        f"{k_euros(v.total['bas'])} à {k_euros(v.total['haut'])}, sur les {confirmees} tâches dont "
        "la voie de capture est confirmée."
    )
    if c := v.comparaison:
        corps.append(
            f"- MOIC central : {fois(c.avant['central'])} avant rachat, "
            f"{fois(c.dependance_seule['central'])} avec la dépendance mesurée, "
            f"{fois(c.apres['central'])} si les gains par tâche se confirment. Aucun cas réel ne "
            "les a encore mesurés."
        )
    corps += ["", "## Par où commencer", ""]
    corps += [
        f"{i}. {x.processus} : {', '.join(AGENTS[a] for a in x.agents)}."
        for i, x in enumerate(v.sops[:3], start=1)
    ]
    corps += [
        "",
        "Détail : `diagnostic.md`, `capacites.md`, `taches.md`, `structure-cible.md`, "
        "`scoring.md`.",
    ]
    if d.contient_non_valides or v.contient_non_valides:
        corps += ["", "**Brouillon** : une partie des faits n'a pas été validée."]
    return "\n".join(corps) + "\n"
