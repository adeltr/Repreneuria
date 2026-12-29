"""E5.1 — Diagnostic : des mesures, cinq notes et sept constats au plus.

Tout est calculé. Les notes partent de 5 et perdent un ou deux points par mesure hors repère.
Les phrases des documents illustrent un constat ; elles n'en créent pas à elles seules.
"""

import re
from collections.abc import Sequence
from typing import Literal
from uuid import UUID

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.avant_rachat.format import k_euros, taux
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.design_orga.parametres import ParametresDesign
from repreneuria.design_orga.vue import Phrase, RoleVu, TacheVue, Vue

Dimension = Literal["Stratégie", "Structure", "Processus", "Personnes", "Pilotage"]
DIMENSIONS: tuple[Dimension, ...] = (
    "Stratégie",
    "Structure",
    "Processus",
    "Personnes",
    "Pilotage",
)
CITATIONS_MAXIMUM = 4
_SITE = re.compile(r"\b(depot|site|agence|usine|atelier|magasin)\b")
# Motifs cherchés dans les phrases sans accent des documents et des entretiens
MOTIFS: dict[str, str] = {
    "dependance": r"personne d'autre|seul(?:e)? a savoir|dans la tete|passe par le responsable|"
    r"retraite dans|absent (?:dix|jusqu|un mois|des? )",
    "decision": r"remontent? au directeur|attend\w* (?:l'accord|sa reponse|le directeur)|"
    r"valider? au cas par cas|(?:accord|signature) du directeur",
    "encadrement": r"demande un adjoint|adjoint .*report|encadre seul",
    "ressaisie": r"retap\w+|ressais\w+|double saisie|recopi\w+",
    "encaissement": r"impaye|apres l'echeance|quand on a le temps|relances? .*(?:regle|feeling)",
    "pilotage": r"(?:deux|trois|plusieurs) (?:chiffres|tableaux)|ne disent pas la meme|"
    r"bonne version|chaque service veut ses chiffres",
    "achats": r"negocie separement|meme fournisseur|memes? .* au meme prix|"
    r"seul interlocuteur par fournisseur",
}


class Mesure(Modele):
    dimension: Dimension
    nom: str
    valeur: str
    repere: str
    gravite: int  # 0 dans le repère, 1 à surveiller, 2 à traiter


class Constat(Modele):
    titre: str
    dimension: Dimension
    explication: str
    faits: tuple[str, ...]
    citations: tuple[Phrase, ...] = ()
    enjeu: float  # euros par an, ou trésorerie, que le constat touche
    nature_enjeu: str


class Diagnostic(Modele):
    mesures: tuple[Mesure, ...]
    notes: dict[Dimension, int]
    constats: tuple[Constat, ...]
    taches_des_personnes_cles: tuple[tuple[str, str, float], ...]  # rôle, tâche, part
    contient_non_valides: bool


def niveaux(vue: Vue) -> int:
    """Nombre de niveaux, direction comprise."""

    def profondeur(role: RoleVu, vus: frozenset[UUID]) -> int:
        if role.id in vus:
            return 0
        enfants = [r for r in vue.roles if r.superieur_id == role.id]
        return 1 + max((profondeur(e, vus | {role.id}) for e in enfants), default=0)

    return max((profondeur(r, frozenset()) for r in vue.racines), default=0)


def taches_a_personne_unique(vue: Vue) -> list[TacheVue]:
    return [t for t in vue.taches if (r := vue.role(t.role_id)) and r.effectif <= 1]


def ressaisies(vue: Vue) -> list[TacheVue]:
    """Tâches de saisie qui touchent plusieurs logiciels."""
    verbes = re.compile(r"\b(saisir|ressaisir|mettre a jour|transmettre|reporter|pointer)\b")
    return [t for t in vue.taches if verbes.search(normaliser(t.libelle)) and len(t.outils) >= 2]


def doublons_entre_sites(vue: Vue) -> list[tuple[str, str]]:
    """Rôles de même intitulé, au nom du site près, dans deux unités différentes."""

    def noyau(role: RoleVu) -> str:
        return re.sub(r"\b(nord|sud|est|ouest)\b", "", _SITE.sub("", normaliser(role.intitule)))

    paires = []
    for i, a in enumerate(vue.roles):
        for b in vue.roles[i + 1 :]:
            if a.unite != b.unite and noyau(a).split() == noyau(b).split():
                paires.append((a.intitule, b.intitule))
    return paires


def citer(vue: Vue, theme: str) -> tuple[Phrase, ...]:
    motif = re.compile(MOTIFS[theme])
    trouvees: dict[str, Phrase] = {}
    # Les écrits d'abord : ils datent et situent mieux le problème qu'une plainte générale.
    for p in sorted(vue.phrases, key=lambda p: ("entretiens" in p.source, p.source)):
        if motif.search(normaliser(p.texte)):
            trouvees.setdefault(normaliser(p.texte), p)
    return tuple(trouvees.values())[:CITATIONS_MAXIMUM]


def _gravite(valeur: float, limite: float) -> int:
    """Au-delà du repère : à surveiller ; au-delà du double : à traiter."""
    return 0 if valeur <= limite else 1 if valeur <= 2 * limite else 2


def mesurer(vue: Vue, p: ParametresDesign) -> list[Mesure]:
    mesures = []

    def ajouter(dimension: Dimension, nom: str, valeur: str, repere: str, gravite: int) -> None:
        mesures.append(
            Mesure(dimension=dimension, nom=nom, valeur=valeur, repere=repere, gravite=gravite)
        )

    ind = vue.indicateurs
    if (part := ind.get("Part des trois premiers clients")) is not None:
        ajouter(
            "Stratégie",
            "Chiffre d'affaires des trois premiers clients",
            taux(part, 0),
            f"moins de {taux(p.concentration_maximale, 0)}",
            _gravite(part, p.concentration_maximale),
        )
    if (part := ind.get("Part du chiffre d'affaires répétée")) is not None:
        ajouter(
            "Stratégie",
            "Chiffre d'affaires répété",
            taux(part, 0),
            "plus de 70 %",
            0 if part >= 0.7 else 1 if part >= 0.4 else 2,
        )
    etendues = {r.intitule: vue.subordonnes(r) for r in vue.roles if vue.subordonnes(r)}
    if etendues:
        qui = max(etendues, key=lambda k: etendues[k])
        ajouter(
            "Structure",
            "Étendue de contrôle la plus large",
            f"{etendues[qui]:g} personnes ({qui})",
            f"{p.etendue_maximale} au plus",
            _gravite(etendues[qui], p.etendue_maximale),
        )
        petites = [k for k, n in etendues.items() if n <= 2]
        ajouter(
            "Structure",
            "Encadrants d'une ou deux personnes",
            f"{len(petites)}" + (f" ({', '.join(sorted(petites))})" if petites else ""),
            "aucun",
            min(1, len(petites)),
        )
    n = niveaux(vue)
    ajouter(
        "Structure",
        "Niveaux, direction comprise",
        str(n),
        f"{p.niveaux_maximum} au plus",
        0 if n <= p.niveaux_maximum else 1,
    )
    if doubles := doublons_entre_sites(vue):
        ajouter(
            "Structure",
            "Rôles en double entre sites",
            " ; ".join(" et ".join(x) for x in doubles),
            "à justifier",
            0,
        )
    if vue.processus:
        ecrits = sum(x.est_ecrit for x in vue.processus)
        part = ecrits / len(vue.processus)
        manque = 1 - part
        ajouter(
            "Processus",
            "Processus écrits",
            f"{ecrits} sur {len(vue.processus)}",
            f"plus de {taux(p.formalisation_minimale, 0)}",
            0 if part >= p.formalisation_minimale else 2 if manque > 0.65 else 1,
        )
    doubles_saisies = ressaisies(vue)
    ajouter(
        "Processus",
        "Tâches de saisie sur plusieurs logiciels",
        str(len(doubles_saisies)),
        "aucune",
        0 if not doubles_saisies else 1 if len(doubles_saisies) <= 3 else 2,
    )
    if vue.taches:
        part = len(taches_a_personne_unique(vue)) / len(vue.taches)
        ajouter(
            "Personnes",
            "Tâches tenues par une seule personne",
            taux(part, 0),
            f"moins de {taux(p.part_personne_unique_maximale, 0)}",
            _gravite(part, p.part_personne_unique_maximale),
        )
    if vue.roles_disperses:
        ajouter(
            "Personnes",
            "Rôles aux pratiques très différentes",
            ", ".join(vue.roles_disperses),
            "aucun",
            1,
        )
    if (retard := ind.get("Retard moyen de règlement")) is not None:
        ajouter(
            "Pilotage",
            "Retard moyen de règlement des clients",
            f"{retard:.0f} jours",
            f"{p.retard_reglement_maximal_jours:g} jours au plus",
            _gravite(retard, p.retard_reglement_maximal_jours),
        )
    contradictoires = citer(vue, "pilotage")
    ajouter(
        "Pilotage",
        "Passages qui signalent des chiffres divergents",
        str(len(contradictoires)),
        "aucun",
        0 if not contradictoires else 1 if len(contradictoires) == 1 else 2,
    )
    return mesures


def _cout(vue: Vue, taches: Sequence[TacheVue]) -> float:
    return sum(vue.cout_tache(t) for t in taches)


def constater(vue: Vue, p: ParametresDesign, chiffre_affaires: float) -> list[Constat]:
    constats: list[Constat] = []
    salaires = "masse salariale concernée par an"
    uniques = taches_a_personne_unique(vue)
    racines = {r.id for r in vue.racines}
    if vue.taches and len(uniques) / len(vue.taches) > p.part_personne_unique_maximale:
        clients = [t for t in uniques if t.role_id in racines and "client" in normaliser(t.libelle)]
        faits = [f"{len(uniques)} tâches sur {len(vue.taches)} n'ont qu'un titulaire"]
        part = vue.indicateurs.get("Part des trois premiers clients")
        faits += [
            f"Le dirigeant fait lui-même : {t.libelle.lower()} ({taux(t.part, 0)} de son temps)"
            + (f", soit {taux(part, 0)} du chiffre d'affaires" if part else "")
            for t in clients
        ]
        constats.append(
            Constat(
                titre="Des savoirs et des clients tenus par une seule personne",
                dimension="Personnes",
                explication="Une absence ou un départ arrête une partie de l'activité.",
                faits=tuple(faits),
                citations=citer(vue, "dependance"),
                enjeu=_cout(vue, uniques),
                nature_enjeu=salaires,
            )
        )
    frequentes = [
        t
        for t in vue.taches
        if t.role_id in racines
        and (t.frequence_an or 0) > p.frequence_a_deleguer_an
        and re.search(r"\b(valider|arbitrer|accorder|decider|autoriser)\b", normaliser(t.libelle))
    ]
    if frequentes or citer(vue, "decision"):
        constats.append(
            Constat(
                titre="Des décisions courantes remontent au dirigeant",
                dimension="Pilotage",
                explication="Le reste de l'entreprise attend une réponse qui pourrait se déléguer.",
                faits=tuple(f"{t.libelle} : {t.frequence_an:.0f} fois par an" for t in frequentes)
                or ("Aucune fréquence connue",),
                citations=citer(vue, "decision"),
                enjeu=_cout(vue, frequentes),
                nature_enjeu=salaires,
            )
        )
    larges = [r for r in vue.roles if vue.subordonnes(r) > p.etendue_maximale]
    if larges:
        ids = {r.id for r in larges}
        constats.append(
            Constat(
                titre="Des équipes trop larges pour un seul encadrant",
                dimension="Structure",
                explication=f"Le repère usuel est de {p.etendue_maximale} personnes au plus.",
                faits=tuple(
                    f"{r.intitule} : {vue.subordonnes(r):g} subordonnés directs" for r in larges
                ),
                citations=citer(vue, "encadrement"),
                enjeu=sum(r.cout for r in vue.roles if r.superieur_id in ids),
                nature_enjeu=salaires,
            )
        )
    ecrits = {x.id for x in vue.processus if x.est_ecrit}
    if vue.processus and len(ecrits) / len(vue.processus) < p.formalisation_minimale:
        hors = [t for t in vue.taches if t.processus_id and t.processus_id not in ecrits]
        constats.append(
            Constat(
                titre="La plupart des processus ne sont pas écrits",
                dimension="Processus",
                explication="Un agent ne peut pas suivre une règle que personne n'a écrite.",
                faits=(f"{len(ecrits)} processus écrits sur {len(vue.processus)}",),
                citations=(),
                enjeu=_cout(vue, hors),
                nature_enjeu=salaires,
            )
        )
    doubles = ressaisies(vue)
    if doubles or citer(vue, "ressaisie"):
        constats.append(
            Constat(
                titre="Les mêmes données sont saisies plusieurs fois",
                dimension="Processus",
                explication="Chaque recopie prend du temps et crée des erreurs.",
                faits=tuple(f"{t.libelle} : {', '.join(t.outils)}" for t in doubles[:4])
                or ("Relevé dans les documents seulement",),
                citations=citer(vue, "ressaisie"),
                enjeu=_cout(vue, doubles),
                nature_enjeu=salaires,
            )
        )
    retard = vue.indicateurs.get("Retard moyen de règlement", 0)
    if retard > p.retard_reglement_maximal_jours:
        constats.append(
            Constat(
                titre="Les clients paient en retard et les relances n'ont pas de règle",
                dimension="Pilotage",
                explication="L'entreprise finance ses clients.",
                faits=(f"{retard:.0f} jours de retard en moyenne après l'échéance",),
                citations=citer(vue, "encaissement"),
                enjeu=chiffre_affaires / 365 * retard,
                nature_enjeu="trésorerie immobilisée",
            )
        )
    citations = (*citer(vue, "pilotage")[:2], *citer(vue, "achats")[:2])
    if citations:
        motif = re.compile(r"tableau de bord|reporting|extraire|consolider|fournisseurs|achats?\b")
        touchees = [t for t in vue.taches if motif.search(normaliser(t.libelle))]
        constats.append(
            Constat(
                titre="Chaque service a ses chiffres et ses fournisseurs",
                dimension="Pilotage",
                explication="Faute de référence commune, on refait et on négocie deux fois.",
                faits=(f"{len(touchees)} tâches de suivi ou d'achat, réparties entre services",),
                citations=citations,
                enjeu=_cout(vue, touchees),
                nature_enjeu=salaires,
            )
        )
    return sorted(constats, key=lambda c: -c.enjeu)[: p.constats_maximum]


def diagnostiquer(vue: Vue, p: ParametresDesign, chiffre_affaires: float) -> Diagnostic:
    mesures = mesurer(vue, p)
    notes = {d: max(1, 5 - sum(m.gravite for m in mesures if m.dimension == d)) for d in DIMENSIONS}
    cles = [
        (r.intitule, t.libelle, t.part)
        for t in taches_a_personne_unique(vue)
        if (r := vue.role(t.role_id))
    ]
    return Diagnostic(
        mesures=tuple(mesures),
        notes=notes,
        constats=tuple(constater(vue, p, chiffre_affaires)),
        taches_des_personnes_cles=tuple(sorted(cles, key=lambda x: (x[0], -x[2]))),
        contient_non_valides=vue.contient_non_valides,
    )


def rendre(d: Diagnostic) -> str:
    corps = ["# Diagnostic", ""]
    corps += ["## Constats, du plus lourd au plus léger", ""]
    for i, c in enumerate(d.constats, start=1):
        corps += [f"### {i}. {c.titre}", "", c.explication, ""]
        corps += [f"- {f}" for f in c.faits]
        corps += [f"- « {x.texte.strip(' .')} » ({x.source})" for x in c.citations]
        corps += [f"- Enjeu : {k_euros(c.enjeu)}, {c.nature_enjeu}", ""]
    corps += ["## Notes par dimension", "", "| Dimension | Note sur 5 |", "|---|---|"]
    corps += [f"| {k} | {n} |" for k, n in d.notes.items()]
    corps += [
        "",
        "Chaque dimension part de 5 et perd un point par mesure à surveiller, deux par mesure à "
        "traiter.",
        "",
        "## Mesures",
        "",
        "| Dimension | Mesure | Valeur | Repère | État |",
        "|---|---|---|---|---|",
    ]
    etats = ("dans le repère", "à surveiller", "à traiter")
    corps += [
        f"| {m.dimension} | {m.nom} | {m.valeur} | {m.repere} | {etats[m.gravite]} |"
        for m in d.mesures
    ]
    corps += [
        "",
        "## Tâches à un seul titulaire",
        "",
        "| Rôle | Tâches, avec leur part du temps |",
        "|---|---|",
    ]
    par_role: dict[str, list[str]] = {}
    for role, tache, part in d.taches_des_personnes_cles:
        par_role.setdefault(role, []).append(f"{tache} ({taux(part, 0)})")
    corps += [f"| {role} | {' ; '.join(taches)} |" for role, taches in par_role.items()]
    corps += [
        "",
        "## À valider",
        "",
        "- Les constats et leur ordre.",
        "- Les repères, à ajuster au métier : un dépôt supporte une étendue de contrôle plus large "
        "qu'un bureau.",
    ]
    if d.contient_non_valides:
        corps.append("- **Brouillon** : une partie des faits n'a pas été validée.")
    return "\n".join(corps) + "\n"
