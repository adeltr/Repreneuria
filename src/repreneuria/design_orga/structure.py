"""E5.4 — Structure cible : critères, options notées, rôles, décisions, transition.

Les options regroupent les capacités, jamais les cases de l'organigramme. Chaque note vient
d'une mesure comparée entre options.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from math import ceil
from typing import Literal
from uuid import UUID

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.avant_rachat.format import etp, taux
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Decision, DecisionRole
from repreneuria.coeur.organisation.valeurs import LettreRapid
from repreneuria.design_orga.diagnostic import Diagnostic
from repreneuria.design_orga.libelles import AGENTS
from repreneuria.design_orga.parametres import ParametresDesign
from repreneuria.design_orga.scoring import LigneTache
from repreneuria.design_orga.vue import RoleVu, Vue

CleCritere = Literal["transferts", "responsable", "etendue", "taille", "continuite"]
CRITERES: Mapping[CleCritere, str] = {
    "transferts": "Peu de passages de main entre la demande du client et l'encaissement",
    "responsable": "Un seul responsable par capacité différenciante",
    "etendue": "Une charge d'encadrement répartie",
    "taille": "Des unités assez grandes pour absorber une absence",
    "continuite": "Des équipes actuelles qui restent ensemble",
}
# Constat du diagnostic qui appelle le critère
_APPEL: Mapping[CleCritere, str] = {
    "transferts": "saisies plusieurs fois",
    "responsable": "chiffres et ses fournisseurs",
    "etendue": "trop larges",
    "taille": "une seule personne",
    "continuite": "",
}
PARCOURS_CLIENT = (
    "Vendre et fidéliser",
    "Produire ou délivrer le service",
    "Servir le client après la vente",
    "Gérer les finances",
)
UNITE_MINIMALE = 3  # ETP
_VERBES_DECISION = re.compile(
    r"^(valider|arbitrer|choisir|negocier|calculer les prix|debloquer|repartir|traiter les litiges|"
    r"planifier|conduire les recrutements)"
)


class UniteCible(Modele):
    nom: str
    capacites: tuple[str, ...]
    roles: tuple[str, ...]
    effectif: float


class Option(Modele):
    nom: str
    principe: str
    unites: tuple[UniteCible, ...]
    mesures: dict[CleCritere, str]
    notes: dict[CleCritere, int]

    @property
    def total(self) -> int:
        return sum(self.notes.values())


class RoleCible(Modele):
    intitule: str
    effectif: float
    conservees: tuple[str, ...]
    assistees: tuple[str, ...]
    confiees: tuple[str, ...]
    supervision_etp: float
    charge_apres: float  # en ETP
    responsable: str  # humain qui répond des agents de ce rôle
    escalade: str
    a_redefinir: bool


class DecisionCible(Modele):
    libelle: str
    lettres: dict[LettreRapid, str]
    note: str


class Structure(Modele):
    criteres: tuple[CleCritere, ...]
    options: tuple[Option, ...]
    roles: tuple[RoleCible, ...]
    decisions: tuple[DecisionCible, ...]
    relais: tuple[str, ...]
    controles: tuple[str, ...]
    contient_non_valides: bool

    @property
    def retenue(self) -> Option:
        return max(self.options, key=lambda o: o.total)


class DesignInvalide(ValueError):
    """La structure enfreint une règle propre aux agents."""


def choisir_criteres(diagnostic: Diagnostic) -> tuple[CleCritere, ...]:
    """Ceux qu'un constat appelle, dans l'ordre du diagnostic, puis les autres."""
    titres = [c.titre for c in diagnostic.constats]

    def rang(cle: CleCritere) -> int:
        motif = _APPEL[cle]
        return next((i for i, t in enumerate(titres) if motif and motif in t), len(titres))

    return tuple(sorted(CRITERES, key=rang))


def _capacite_dominante(vue: Vue) -> dict[UUID, str]:
    """La capacité à laquelle un rôle consacre le plus de temps."""
    noms = {c.id: c.nom for c in vue.capacites}
    par_processus = {
        p.id: noms[p.capacite_id] for p in vue.processus if p.capacite_id in noms and p.capacite_id
    }
    temps: dict[UUID, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for t in vue.taches:
        if t.role_id and t.processus_id in par_processus and t.processus_id is not None:
            temps[t.role_id][par_processus[t.processus_id]] += t.part
    return {r: max(sorted(x), key=lambda c: x[c]) for r, x in temps.items()}


def _site(role: RoleVu, vue: Vue) -> str | None:
    """Unité dont le nom désigne un lieu ; un chef de lieu suit son équipe."""
    unite = role.unite or ""
    return unite if re.search(r"\b(depot|site|agence|usine|atelier)\b", normaliser(unite)) else None


def construire_options(
    vue: Vue, domaines: Mapping[str, str], differenciantes: Sequence[str], p: ParametresDesign
) -> list[Option]:
    dominante = _capacite_dominante(vue)
    direction = {r.id for r in vue.racines}

    def fonction(role: RoleVu) -> str:
        return domaines.get(dominante.get(role.id, ""), "Piloter et se conformer")

    def parcours(role: RoleVu) -> str:
        domaine = fonction(role)
        if domaine in ("Vendre et fidéliser", "Servir le client après la vente"):
            return "De la demande au client servi"
        if domaine in ("Acheter et approvisionner", "Produire ou délivrer le service"):
            return "De l'achat à la livraison"
        return "Fonctions communes"

    def lieu(role: RoleVu) -> str:
        return _site(role, vue) or fonction(role)

    brutes = []
    for nom, principe, regle in (
        ("Par fonction", "Une unité par domaine de capacités", fonction),
        ("Par parcours client", "Trois unités, chacune responsable d'un flux complet", parcours),
        ("Par site", "Chaque site répond de tout ce qu'il fait ; le reste par domaine", lieu),
    ):
        groupes: dict[str, list[RoleVu]] = defaultdict(list)
        for role in vue.roles:
            if role.id not in direction:
                groupes[regle(role)].append(role)
        brutes.append((nom, principe, groupes, {r.id: g for g, x in groupes.items() for r in x}))

    par_capacite: dict[str, set[UUID]] = defaultdict(set)
    noms = {c.id: c.nom for c in vue.capacites}
    processus = {x.id: noms.get(x.capacite_id) for x in vue.processus if x.capacite_id}
    for t in vue.taches:
        if t.role_id and t.processus_id and (nom_capacite := processus.get(t.processus_id)):
            par_capacite[nom_capacite].add(t.role_id)

    bruts: list[dict[CleCritere, float]] = []
    textes: list[dict[CleCritere, str]] = []
    for _, _, groupes, place in brutes:
        etapes = {
            place[r]
            for c, roles in par_capacite.items()
            if domaines.get(c) in PARCOURS_CLIENT
            for r in roles
            if r in place
        }
        partagees = sum(
            len({place[r] for r in par_capacite.get(c, ()) if r in place}) > 1
            for c in differenciantes
        )
        # Dans une unité, l'équipe se répartit entre les encadrants qui s'y trouvent.
        larges = 0.0
        for roles_du_groupe in groupes.values():
            chefs = [r for r in roles_du_groupe if vue.subordonnes(r)]
            equipe = sum(r.effectif for r in roles_du_groupe) - sum(r.effectif for r in chefs)
            nombre = max(1.0, sum(r.effectif for r in chefs))
            larges = max(larges, equipe / nombre)
        petites = sum(sum(r.effectif for r in g) < UNITE_MINIMALE for g in groupes.values())
        bougent = _deplaces(vue, place)
        bruts.append(
            {
                "transferts": len(etapes),
                "responsable": partagees,
                "etendue": larges,
                "taille": petites,
                "continuite": bougent,
            }
        )
        textes.append(
            {
                "transferts": f"{len(etapes)} unités traversées",
                "responsable": f"{partagees} à cheval sur plusieurs unités",
                "etendue": f"{larges:.0f} personnes par encadrant dans l'unité la plus chargée",
                "taille": f"{petites} sous {UNITE_MINIMALE} personnes",
                "continuite": f"{bougent:.0f} personnes séparées de leur équipe actuelle",
            }
        )
    options = []
    for i, (nom, principe, groupes, _) in enumerate(brutes):
        options.append(
            Option(
                nom=nom,
                principe=principe,
                unites=tuple(
                    UniteCible(
                        nom=g,
                        capacites=tuple(
                            sorted({dominante[r.id] for r in roles if r.id in dominante})
                        ),
                        roles=tuple(r.intitule for r in roles),
                        effectif=sum(r.effectif for r in roles),
                    )
                    for g, roles in sorted(groupes.items())
                ),
                mesures=textes[i],
                notes={c: _noter(bruts[i][c], [b[c] for b in bruts]) for c in CRITERES},
            )
        )
    return options


def _deplaces(vue: Vue, place: Mapping[UUID, str]) -> float:
    """Personnes séparées de la plupart de leurs collègues d'unité actuels."""
    par_unite: dict[str | None, list[RoleVu]] = defaultdict(list)
    for r in vue.roles:
        if r.id in place:
            par_unite[r.unite].append(r)
    total = 0.0
    for roles in par_unite.values():
        poids: dict[str, float] = defaultdict(float)
        for r in roles:
            poids[place[r.id]] += r.effectif
        total += sum(poids.values()) - max(poids.values())
    return total


def _noter(valeur: float, toutes: Sequence[float]) -> int:
    """5 pour la meilleure option, 1 pour la moins bonne, à proportion entre les deux."""
    bas, haut = min(toutes), max(toutes)
    return 3 if bas == haut else round(5 - 4 * (valeur - bas) / (haut - bas))


def roles_cibles(vue: Vue, taches: Sequence[LigneTache], p: ParametresDesign) -> list[RoleCible]:
    par_role: dict[str, list[LigneTache]] = defaultdict(list)
    for t in taches:
        par_role[t.role].append(t)
    resultat = []
    for role in vue.roles:
        siennes = par_role.get(role.intitule, [])
        libere = sum(t.etp_liberes for t in siennes)
        supervision = libere * p.part_supervision
        chef = vue.role(role.superieur_id)
        resultat.append(
            RoleCible(
                intitule=role.intitule,
                effectif=role.effectif,
                conservees=tuple(t.libelle for t in siennes if t.mode == "humain"),
                assistees=tuple(t.libelle for t in siennes if t.mode == "augmente"),
                confiees=tuple(t.libelle for t in siennes if t.mode == "automatise"),
                supervision_etp=supervision,
                charge_apres=role.effectif - libere + supervision,
                responsable=role.intitule,
                escalade=chef.intitule if chef else role.intitule,
                a_redefinir=(libere - supervision) / role.effectif > p.baisse_de_charge_signalee,
            )
        )
    return sorted(resultat, key=lambda r: r.charge_apres / r.effectif)


def relais_a_nommer(vue: Vue, p: ParametresDesign) -> list[str]:
    """Aucune option ne réduit une équipe trop large : il y faut des relais."""
    resultat = []
    for r in vue.roles:
        equipe = vue.subordonnes(r)
        if equipe > p.etendue_maximale:
            nombre = ceil(equipe / p.etendue_maximale)
            resultat.append(
                f"{r.intitule} : {equipe:g} personnes. Nommer {nombre} chefs d'équipe, soit "
                f"{ceil(equipe / nombre)} personnes chacun au plus. Le coût n'est pas compté ici"
            )
    return resultat


def decisions(vue: Vue, taches: Sequence[LigneTache], p: ParametresDesign) -> list[DecisionCible]:
    """Un agent recommande ou exécute ; la lettre D est toujours celle d'un humain."""
    vues = {t.id: t for t in vue.taches}
    racines = {r.id for r in vue.racines}
    candidates = [t for t in taches if _VERBES_DECISION.match(normaliser(t.libelle))]

    def a_deleguer(t: LigneTache) -> bool:
        x = vues[t.id]
        return x.role_id in racines and (x.frequence_an or 0) > p.frequence_a_deleguer_an

    candidates.sort(key=lambda t: (not a_deleguer(t), -t.cout))
    resultat = []
    for t in candidates[: p.decisions_maximum]:
        tache = vues[t.id]
        role = vue.role(tache.role_id)
        if role is None:
            continue
        chef = vue.role(role.superieur_id)
        voisins = sorted(
            {
                r.intitule
                for x in vue.taches
                if x.processus_id == tache.processus_id
                and x.role_id != role.id
                and (r := vue.role(x.role_id))
            }
        )
        lettres: dict[LettreRapid, str] = {"D": role.intitule}
        note = "Inchangée"
        if a_deleguer(t):
            # Le dirigeant ne garde que les cas hors règle.
            delegue = next(
                (
                    r.intitule
                    for r in vue.roles
                    if r.superieur_id == role.id and r.intitule in voisins
                ),
                None,
            )
            if delegue:
                lettres = {"D": delegue, "A": role.intitule}
                note = f"À déléguer sous un plafond ({tache.frequence_an:.0f} fois par an)"
                voisins = [v for v in voisins if v != delegue]
        elif chef:
            lettres["A"] = chef.intitule
        voisins = [v for v in voisins if v not in lettres.values()]
        lettres["R"] = f"Agent {AGENTS[t.type_agent]}" if t.type_agent else lettres["D"]
        if voisins:
            lettres["P"] = voisins[0]
            if len(voisins) > 1:
                lettres["I"] = voisins[1]
        resultat.append(DecisionCible(libelle=t.libelle, lettres=lettres, note=note))
    return resultat


def controler(
    roles: Sequence[RoleCible],
    decisions_cibles: Sequence[DecisionCible],
    taches: Sequence[LigneTache],
    differenciants: Sequence[str],
    vue: Vue,
    p: ParametresDesign,
) -> list[str]:
    """Lève une erreur sur une règle absolue ; rend les signalements."""
    connus = {r.intitule for r in vue.roles}
    for r in roles:
        if (r.assistees or r.confiees) and (
            r.responsable not in connus or r.escalade not in connus
        ):
            raise DesignInvalide(f"Agent sans responsable ou sans escalade : {r.intitule}")
    for d in decisions_cibles:
        if d.lettres.get("D") not in connus:
            raise DesignInvalide(f"La décision « {d.libelle} » n'a pas de décideur humain")
    for t in taches:
        if t.processus in differenciants and t.mode == "automatise":
            raise DesignInvalide(f"Capacité différenciante confiée à un agent seul : {t.libelle}")
    signalements = [
        f"{r.intitule} : la charge baisse de {taux(1 - r.charge_apres / r.effectif, 0)}, rôle à "
        "redéfinir"
        for r in roles
        if r.a_redefinir
    ]
    sops: dict[str, set[str]] = defaultdict(set)
    for t in taches:
        if t.mode != "humain":
            sops[t.role].add(t.processus)
    effectifs = {r.intitule: r.effectif for r in vue.roles}
    signalements += [
        f"{role} : {len(x)} SOPs à valider pour {effectifs[role]:g} personne(s), le seuil est de "
        f"{p.validations_par_personne} par personne"
        for role, x in sops.items()
        if len(x) > p.validations_par_personne * effectifs[role]
    ]
    return signalements


def enregistrer_decisions(depot: Depot, cibles: Sequence[DecisionCible], vue: Vue) -> None:
    if depot.lister(Decision):
        return
    par_nom = {r.intitule: r.id for r in vue.roles}
    for d in cibles:
        fait = depot.ajouter(Decision(libelle=d.libelle, source="modele:design", confiance=0.5))
        for lettre, qui in d.lettres.items():
            if qui in par_nom:
                depot.ajouter(
                    DecisionRole(
                        decision_id=fait.id,
                        role_id=par_nom[qui],
                        lettre=lettre,
                        source="modele:design",
                        confiance=0.5,
                    )
                )


POINTS_SOCIAUX = (
    "Introduction de nouvelles technologies : quels agents, pour quelles tâches, dans quel ordre",
    "Changement d'unité ou de responsable pour les personnes concernées",
    "Rôles redéfinis : contenu du poste, classification, conditions de travail",
    "Postes que l'on prévoit de ne pas remplacer après un départ",
    "Mesure du temps et traces des agents : ce qui touche au suivi de l'activité des salariés",
    "Données personnelles lues par les agents",
    "Plan de formation à la supervision des agents",
)


def rendre(s: Structure, vagues: Sequence[tuple[str, tuple[str, ...], float]]) -> str:
    r = s.retenue
    corps = [
        "# Structure cible",
        "",
        "## Critères",
        "",
        *(f"{i}. {CRITERES[c]}." for i, c in enumerate(s.criteres, start=1)),
        "",
        "## Options",
        "",
        "| Critère | " + " | ".join(o.nom for o in s.options) + " |",
        "|---|" + "---|" * len(s.options),
    ]
    corps += [
        f"| {CRITERES[c]} | "
        + " | ".join(f"{o.notes[c]} ({o.mesures[c]})" for o in s.options)
        + " |"
        for c in s.criteres
    ]
    corps += [
        "| **Total** | " + " | ".join(f"**{o.total}**" for o in s.options) + " |",
        "",
        "Chaque note compare les options entre elles : 5 pour la meilleure, 1 pour la moins bonne. "
        "Les critères pèsent autant l'un que l'autre.",
        "",
        f"## Option recommandée : {r.nom.lower()}",
        "",
        f"{r.principe}.",
        "",
        "| Unité | Effectif | Capacités | Rôles |",
        "|---|---|---|---|",
    ]
    corps += [
        f"| {u.nom} | {u.effectif:g} | {' ; '.join(u.capacites)} | {', '.join(u.roles)} |"
        for u in r.unites
    ]
    corps += [
        "",
        "Encadrement, quelle que soit l'option :",
        "",
        *(f"- {x}." for x in s.relais or ("Aucune équipe au-delà du repère",)),
        "",
        "## Rôles cibles",
        "",
        "Chaque agent est rattaché au rôle qui fait la tâche aujourd'hui. Il passe la main au "
        "supérieur en cas de doute.",
        "",
        "| Rôle | Charge avant → après (ETP) | Confié à un agent | Assisté | Escalade |",
        "|---|---|---|---|---|",
    ]
    corps += [
        f"| {x.intitule} | {etp(x.effectif)} → {etp(x.charge_apres)} | "
        f"{' ; '.join(x.confiees) or '—'} | {' ; '.join(x.assistees) or '—'} | {x.escalade} |"
        for x in s.roles
        if x.confiees or x.assistees
    ]
    sans = [x.intitule for x in s.roles if not (x.confiees or x.assistees)]
    corps += [
        "",
        f"Sans changement : {', '.join(sans) or 'aucun'}.",
        "",
        "Tâche nouvelle de ces rôles : superviser les agents, soit "
        f"{etp(sum(x.supervision_etp for x in s.roles))} ETP au total.",
        "",
        "## Droits de décision",
        "",
        "R recommande, A donne son accord, P exécute, I est consulté, D décide.",
        "",
        "| Décision | R | A | P | I | D | Changement |",
        "|---|---|---|---|---|---|---|",
    ]
    corps += [
        f"| {d.libelle} | "
        + " | ".join(d.lettres.get(x, "—") for x in ("R", "A", "P", "I", "D"))
        + f" | {d.note} |"
        for d in s.decisions
    ]
    corps += [
        "",
        "## Transition",
        "",
        "| Vague | SOPs | Personnes concernées | Formation |",
        "|---|---|---|---|",
    ]
    corps += [
        f"| {nom} | {' ; '.join(sops)} | {nombre:g} | Superviser et corriger un agent |"
        for nom, sops, nombre in vagues
    ]
    corps += [
        "",
        "## Points à soumettre au conseil de l'entreprise, pour le comité social et économique",
        "",
        *(f"- {x}" for x in POINTS_SOCIAUX),
        "",
        "Cette liste ne tranche rien : un conseil en droit social dit ce qui relève de "
        "l'information ou de la consultation, et quand.",
        "",
        "## À valider",
        "",
        "- Les critères, avant l'option.",
        "- L'option retenue et les droits de décision.",
        *(f"- {x}." for x in s.controles),
    ]
    if s.contient_non_valides:
        corps.append("- **Brouillon** : une partie des faits n'a pas été validée.")
    return "\n".join(corps) + "\n"
