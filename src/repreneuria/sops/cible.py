"""E6.3 — SOP cible : la structure vient des modes et des types d'agents, pas d'un modèle.

La consigne d'un agent est celle de la bibliothèque, règles de prudence comprises. Un modèle peut
y ajouter une précision, jamais la remplacer : essayé avec Qwen3-4B, il oubliait ces règles.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from repreneuria.apres_rachat.textes import normaliser, radicaux
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele, ErreurModele
from repreneuria.coeur.valeur.parametres import SCENARIOS, Parametres
from repreneuria.design_orga.parametres import parametres_design
from repreneuria.design_orga.scoring import LigneTache
from repreneuria.design_orga.vue import Vue
from repreneuria.sops.actuel import EtapeActuelle, ProcessusActuel
from repreneuria.sops.bibliotheque import ParametresSop, bibliotheque, fiche
from repreneuria.sops.schema import (
    Assemblage,
    Declencheur,
    Entree,
    Escalade,
    Etape,
    FicheAgent,
    LevierDeValeur,
    MesureSop,
    Sop,
    TypeAgent,
    ValeurPrevue,
    Validation,
    Volumes,
    slug,
)

ETAPE_MODELE = "consigne_sop"
PRECISION_LONGUEUR = (30, 200)
_DEHORS = re.compile(
    r"\b(clients?|fournisseurs? en retard|demandes?|devis|impayes|reclamations?)\b"
)
_TELEPHONE = re.compile(r"\b(appels?|telephone|standard)\b")
_ECRIT = ("redacteur", "coordinateur")
OUTILS_GENERAUX = ("messagerie", "tableur")
# Champs d'une pièce, selon ce que traite le processus
_PIECES: tuple[tuple[str, dict[str, str]], ...] = (
    (
        r"commandes?",
        {"numero": "str", "client": "str", "date_piece": "date", "montant": "float"},
    ),
    (
        r"factures?|fournisseurs|paye?r|encaiss",
        {"numero": "str", "tiers": "str", "date_piece": "date", "montant": "float"},
    ),
    (r"prix|devis", {"numero": "str", "client": "str", "date_piece": "date", "montant": "float"}),
)
_DEMANDE = {"numero": "str", "client": "str", "date_piece": "date", "texte": "str"}
_LEVIERS: Mapping[str, tuple[LevierDeValeur, ...]] = {
    "administration-des-ventes": ("erreurs-et-reprises",),
    "comptabilite-fournisseurs": ("erreurs-et-reprises", "penalites-et-escomptes"),
    "recouvrement": ("encaissement-plus-rapide", "couverture-complete"),
    "devis": ("delai-de-reponse", "couverture-complete"),
    "service-client": ("delai-de-reponse", "couverture-complete"),
    "achats": ("stock-ajuste",),
}
_MESURES: Mapping[str, str] = {
    "temps-de-traitement": "minutes_humaines_par_dossier",
    "erreurs-et-reprises": "part_de_dossiers_repris",
    "penalites-et-escomptes": "penalites_payees_eur",
    "encaissement-plus-rapide": "delai_moyen_reglement_jours",
    "delai-de-reponse": "delai_moyen_reponse_heures",
    "couverture-complete": "part_de_dossiers_suivis",
    "stock-ajuste": "rotation_du_stock",
}


class PrecisionDite(BaseModel):
    model_config = ConfigDict(extra="ignore")

    precision: str = Field(description="une phrase, à la deuxième personne")


INVITE = """Tu précises la consigne d'un agent logiciel dans une procédure d'entreprise.
On te donne la tâche, le type d'agent, ce qu'il reçoit et ce qu'il doit rendre.
Écris une seule phrase simple, à la deuxième personne du singulier, qui dit à quoi faire attention
pour cette tâche. N'écris ni chiffre ni nom de champ. N'invente aucune règle."""


class SopEcrite(Modele):
    sop: Sop
    fiches: tuple[FicheAgent, ...]
    precisions_refusees: int
    alertes: tuple[str, ...]


def champs_de_la_piece(processus: str) -> dict[str, str]:
    propre = normaliser(processus)
    return next((dict(c) for motif, c in _PIECES if re.search(motif, propre)), dict(_DEMANDE))


def _avec_accord(condition: str | None) -> str:
    """L'accord d'une étape ne vaut pas pour l'envoi d'une autre : la condition du texte est
    reprise. Le mini-langage n'a pas de parenthèses, l'accord se répète donc de part et d'autre
    de chaque « ou »."""
    if condition is None:
        return "validation.acceptee"
    return " ou ".join(f"validation.acceptee et {x}" for x in condition.split(" ou "))


def _objet(tache: str) -> str:
    """« Instruire les réclamations » → « reclamations »."""
    mots = [m for m in slug(tache).split("-") if len(m) > 2 or m.isdigit()]
    return "-".join(m for m in mots[1:] if m not in ("les", "des", "aux", "dans", "sur"))[:40]


def _categories(suite: Sequence[EtapeActuelle], agents: Mapping[str, LigneTache]) -> list[str]:
    """Une par tâche qui répond à une demande ; sinon, à traiter ou non."""
    aiguillees = [e for e in suite if agents[e.tache].type_agent in _ECRIT]
    if len(aiguillees) >= 2 and not any(agents[e.tache].type_agent == "extracteur" for e in suite):
        return [*(_objet(e.tache) for e in aiguillees), "incertain"]
    return ["a-traiter", "autre", "incertain"]


def _sortie(
    type_agent: str, piece: Mapping[str, str], categories: Sequence[str], dehors: bool = False
) -> dict[str, str]:
    if type_agent == "classeur":
        return {"categorie": " | ".join(categories), "motif_tri": "str"}
    if type_agent == "extracteur":
        return {**piece, "champs_manquants": "str"}
    if type_agent == "rapprocheur":
        return {"statut": "conforme | ecart", "ecart_montant": "float", "motif_ecart": "str"}
    if type_agent == "analyste":
        return {"constat": "str", "anomalie": "bool"}
    if type_agent == "verificateur":
        return {"conforme": "bool", "motif_refus": "str"}
    if type_agent == "coordinateur" and not dehors:
        return {"prochaine_action": "relancer | attendre | escalader", "message": "str"}
    return {"objet": "str", "message": "str"}


def _assemblage(types: Sequence[str], categories: Sequence[str]) -> Assemblage:
    if "veilleur" in types:
        return "veille-puis-declenchement"
    if "classeur" in types and "a-traiter" not in categories and categories:
        return "tri-puis-orientation"
    if "extracteur" in types or "rapprocheur" in types:
        return "chaine-de-traitement"
    return "suivi-de-dossier" if "coordinateur" in types else "redaction-controlee"


def precision_acceptable(texte: str, tache: str) -> bool:
    propre = " ".join(texte.split())
    bas, haut = PRECISION_LONGUEUR
    return (
        bas <= len(propre) <= haut
        and not re.search(r"\d|\w_\w", propre)  # ni chiffre, ni nom de champ
        and bool(radicaux(propre) & radicaux(tache))
    )


class Redacteur:
    """Consigne de la bibliothèque, plus une précision du modèle si elle est acceptable."""

    def __init__(self, client: ClientModele | None) -> None:
        self._client = client
        self.refusees = 0

    def ecrire(self, tache: str, type_agent: TypeAgent, recoit: str, rend: str) -> str:
        base = f"{tache}. {bibliotheque().types[type_agent].consigne}"
        if self._client is None:
            return base
        contenu = f"Tâche : {tache}\nType d'agent : {type_agent}\nReçoit : {recoit}\nRend : {rend}"
        try:
            dite = self._client.appel_type(PrecisionDite, INVITE, contenu, etape=ETAPE_MODELE)
        except ErreurModele:
            dite = PrecisionDite(precision="")
        texte = " ".join(dite.precision.split())
        if precision_acceptable(texte, tache):
            return f"{base} {texte}"
        self.refusees += 1
        return base


def ecrire_sop(
    actuel: ProcessusActuel,
    lignes: Sequence[LigneTache],
    vue: Vue,
    entreprise: str,
    client: ClientModele | None,
    p: ParametresSop,
    parametres: Parametres,
) -> SopEcrite:
    """`lignes` : les tâches du processus. Rend un brouillon et ses fiches."""
    par_tache = {x.libelle: x for x in lignes}
    suivies = [e for e in actuel.etapes if e.place != "autre_rythme"]
    piece = champs_de_la_piece(actuel.processus)
    triees = [e for e in suivies if par_tache[e.tache].type_agent != "classeur"]
    categories = _categories(triees, par_tache)
    roles = {r.intitule: r for r in vue.roles}
    service = _service(lignes)
    redacteur = Redacteur(client)
    fiches: dict[str, FicheAgent] = {}
    etapes: list[Etape] = []
    sorties: dict[str, str] = {}
    outil_metier = _outil_metier(suivies)
    interface = "api" if vue.outils.get(outil_metier or "") else "fichier"

    def fiche_de(type_agent: TypeAgent, verificateur: str = "aucun") -> FicheAgent:
        nouvelle = fiche(type_agent, service, verificateur)
        # Une même fiche sert plusieurs étapes ; celle qui a un vérificateur l'emporte.
        if nouvelle.agent not in fiches or verificateur != "aucun":
            fiches[nouvelle.agent] = nouvelle
        return fiches[nouvelle.agent]

    def condition_de(e: EtapeActuelle, ligne: LigneTache) -> str | None:
        choix = _objet(e.tache)
        if "categorie" in sorties and choix in categories:
            return f"categorie == '{choix}'"
        if e.place == "exception" and "statut" in sorties:
            return "statut == 'ecart'"
        if "a-traiter" in categories and "categorie" in sorties and "statut" not in sorties:
            return "categorie == 'a-traiter'"
        return None

    def ajouter(etape: Etape) -> None:
        etapes.append(etape)
        sorties.update(etape.sortie)

    def suite_normale() -> str | None:
        """Le dossier continue s'il concorde, ou si un humain a levé l'écart."""
        if "statut" not in sorties:
            return None
        return "statut == 'conforme'" + (
            " ou decision == 'poursuivre'" if "decision" in sorties else ""
        )

    def enregistrer_si_utile() -> None:
        """L'écriture dans l'outil métier attend la fin des contrôles."""
        if (
            outil_metier
            and "champs_manquants" in sorties
            and not any(x.action == "enregistrer" for x in etapes)
        ):
            ajouter(
                Etape(
                    id="enregistrer",
                    type="outil",
                    outil=slug(outil_metier),
                    action="enregistrer",
                    interface=interface,
                    condition=suite_normale(),
                )
            )

    # Un écart se règle avant d'écrire dans l'outil : l'exception suit donc le contrôle.
    compare = any(par_tache[e.tache].type_agent == "rapprocheur" for e in suivies)
    if compare:
        ecrits = [e for e in suivies if par_tache[e.tache].type_agent in _ECRIT]
        suivies = [e for e in suivies if e not in ecrits] + ecrits
    for e in suivies:
        ligne = par_tache[e.tache]
        role = f"role:{slug(e.role)}"
        type_agent = cast(TypeAgent | None, ligne.type_agent)
        if type_agent in _ECRIT:
            enregistrer_si_utile()
        condition = condition_de(e, ligne)
        # Un écart ne se résout jamais sans humain, même si la tâche pourrait être assistée.
        sur_ecart = condition == "statut == 'ecart'"
        au_telephone = bool(_TELEPHONE.search(normaliser(e.tache)))
        if ligne.mode == "humain" or type_agent is None or sur_ecart or au_telephone:
            sortie_humaine: dict[str, str] = {}
            if sur_ecart:
                sortie_humaine = {"decision": "poursuivre | abandonner"}
            elif type_agent == "classeur":
                sortie_humaine = {"categorie": " | ".join(categories)}
            ajouter(
                Etape(
                    id=e.id,
                    type="humain",
                    tache=e.tache,
                    role=role,
                    condition=condition,
                    sortie=sortie_humaine,
                )
            )
            continue
        if condition is None and type_agent in _ECRIT:
            condition = suite_normale()
        dehors = type_agent in _ECRIT and bool(_DEHORS.search(normaliser(e.tache)))
        sortie = _sortie(type_agent, piece, categories, dehors)
        autonomie = 1 if dehors or ligne.mode == "augmente" else 2
        validation = Validation(par=role, delai_max=p.delai_validation)
        controle = f"verificateur-{service}" if dehors else "aucun"
        agent = fiche_de(type_agent, controle)
        ajouter(
            Etape(
                id=e.id,
                type="agent",
                tache=e.tache,
                agent=agent.agent,
                type_agent=type_agent,
                consigne=redacteur.ecrire(
                    e.tache,
                    # Vers l'extérieur, un coordinateur écrit : mêmes règles qu'un rédacteur.
                    "redacteur" if dehors else type_agent,
                    ", ".join(sorties or piece),
                    ", ".join(sortie),
                ),
                entree="reference" if type_agent == "rapprocheur" else "piece",
                sortie=sortie,
                autonomie=autonomie,
                exterieur=dehors,
                validation=validation if autonomie == 1 and not dehors else None,
                condition=condition,
            )
        )
        if dehors:
            verificateur = fiche_de("verificateur")
            ajouter(
                Etape(
                    id=f"controler-{e.id}"[:80].strip("-"),
                    type="agent",
                    agent=verificateur.agent,
                    type_agent="verificateur",
                    consigne=bibliotheque().types["verificateur"].consigne,
                    entree="piece",
                    sortie=_sortie("verificateur", piece, categories),
                    autonomie=1,
                    validation=validation,
                    condition=condition,
                )
            )
            ajouter(
                Etape(
                    id=f"envoyer-{e.id}"[:80].strip("-"),
                    type="outil",
                    outil="messagerie",
                    action="envoyer",
                    interface="api" if vue.outils.get("Messagerie") else "fichier",
                    exterieur=True,
                    condition=_avec_accord(condition),
                )
            )
    enregistrer_si_utile()
    premier = par_tache[suivies[0].tache]
    responsable = _responsable(suivies, par_tache)
    chef = vue.role(roles[responsable].superieur_id)
    vers = f"role:{slug(chef.intitule if chef else responsable)}"
    repond = f"role:{slug(responsable)}"
    leviers: tuple[LevierDeValeur, ...] = ("temps-de-traitement", *_LEVIERS.get(service, ()))
    sop = Sop(
        sop=slug(actuel.processus),
        version=1,
        entreprise=slug(entreprise),
        processus=actuel.processus,
        capacite=slug(_capacite(actuel.processus, vue)),
        differenciante=_est_differenciante(actuel.processus, vue),
        responsable=repond,
        assemblage=_assemblage([e.type_agent or "" for e in etapes], categories),
        leviers=leviers,
        declencheur=Declencheur(
            type="evenement",
            evenement=f"piece-recue-{slug(actuel.processus)}",
        ),
        entrees=(
            Entree(
                nom="piece",
                source=f"outil:{slug(_outil_entree(suivies, premier) or 'messagerie')}",
                champs={"document": "str"} if "champs_manquants" in sorties else piece,
            ),
            *(
                [
                    Entree(
                        nom="reference",
                        source=f"outil:{slug(outil_metier)}",
                        champs={"reference_numero": "str", "reference_montant": "float"},
                    )
                ]
                if compare and outil_metier
                else []
            ),
        ),
        etapes=tuple(etapes),
        escalades=tuple(_escalades(sorties, vers, repond, vue, p)),
        outils_autorises=(),
        donnees_interdites=bibliotheque().interdites,
        mesures=tuple(_mesures(leviers, vue, p)),
        volumes=_volumes(actuel, etapes, lignes, vue, p, parametres),
        valeur_prevue=ValeurPrevue(
            taches=tuple(f"tache:{slug(x.libelle)}" for x in lignes if x.confirmee) or ("aucune",),
            gain_net_an_eur={
                s: round(sum(x.valeur[s] for x in lignes if x.confirmee)) for s in SCENARIOS
            },
            leviers_du_moteur=(f"taches:{actuel.processus}:OPEX:valide",),
        ),
    )
    outils = {e.outil for e in etapes if e.outil}
    outils |= {x.source.partition(":")[2] for x in sop.entrees if x.source.startswith("outil:")}
    sop = sop.model_copy(update={"outils_autorises": tuple(sorted(outils))})
    return SopEcrite(
        sop=sop,
        fiches=tuple(fiches[k] for k in sorted(fiches)),
        precisions_refusees=redacteur.refusees,
        alertes=tuple(_alertes(sop, actuel, lignes)),
    )


def _service(lignes: Sequence[LigneTache]) -> str:
    """Le service qui porte le plus de temps libéré."""
    poids: dict[str, float] = {}
    for x in lignes:
        if x.service:
            poids[x.service] = poids.get(x.service, 0) + x.etp_liberes
    return slug(max(sorted(poids), key=lambda k: poids[k])) if poids else "general"


def _outil_metier(etapes: Sequence[EtapeActuelle]) -> str | None:
    """L'outil dédié le plus cité ; ni la messagerie ni le tableur ne tiennent les dossiers."""
    cites = [o for e in etapes for o in e.outils if normaliser(o) not in OUTILS_GENERAUX]
    return max(sorted(set(cites)), key=cites.count) if cites else None


def _outil_entree(etapes: Sequence[EtapeActuelle], premier: LigneTache) -> str | None:
    outils = next((e.outils for e in etapes if e.tache == premier.libelle), ())
    courrier = [o for o in outils if normaliser(o) == "messagerie"]
    return next(iter(courrier or outils), None)


def _responsable(etapes: Sequence[EtapeActuelle], lignes: Mapping[str, LigneTache]) -> str:
    """Le rôle qui passe aujourd'hui le plus de temps sur ce flux."""
    poids: dict[str, float] = {}
    for e in etapes:
        poids[e.role] = poids.get(e.role, 0) + lignes[e.tache].cout
    return max(sorted(poids), key=lambda k: poids[k])


def _capacite(processus: str, vue: Vue) -> str:
    fait = next((x for x in vue.processus if x.nom == processus), None)
    return next((c.nom for c in vue.capacites if fait and c.id == fait.capacite_id), "a-rattacher")


def _est_differenciante(processus: str, vue: Vue) -> bool:
    nom = _capacite(processus, vue)
    return any(c.nom == nom and c.classe == "differenciante" for c in vue.capacites)


def _escalades(
    sorties: Mapping[str, Any], chef: str, responsable: str, vue: Vue, p: ParametresSop
) -> list[Escalade]:
    regles = []
    if "categorie" in sorties:
        regles.append(
            Escalade(
                si="categorie == 'incertain'", vers=responsable, motif="Demande à trier à la main"
            )
        )
    if "statut" in sorties and "decision" not in sorties:
        regles.append(
            Escalade(si="statut == 'ecart'", vers=responsable, motif="Écart entre deux sources")
        )
    if "champs_manquants" in sorties:
        regles.append(
            Escalade(si="champs_manquants != ''", vers=responsable, motif="Document incomplet")
        )
    panier = vue.indicateurs.get("Montant moyen d'une commande")
    if "montant" in sorties and panier:
        seuil = round(panier * p.multiple_montant_eleve, -3)
        regles.append(
            Escalade(
                si=f"montant > {seuil:.0f}",
                vers=chef,
                motif="Montant élevé. Seuil de départ, à fixer par le responsable",
            )
        )
    if "conforme" in sorties:
        regles.append(
            Escalade(si="conforme == faux", vers=responsable, motif="Texte refusé au contrôle")
        )
    return regles or [Escalade(si="numero == ''", vers=responsable, motif="Dossier sans référence")]


def _mesures(leviers: Sequence[str], vue: Vue, p: ParametresSop) -> list[MesureSop]:
    departs = {
        "delai_moyen_reglement_jours": vue.indicateurs.get("Délai moyen de règlement"),
        "rotation_du_stock": vue.indicateurs.get("Rotation du stock"),
    }
    return [
        MesureSop(nom="taux_acceptation_sans_correction", cible=p.taux_acceptation_cible),
        *(
            MesureSop(
                nom=_MESURES[x],
                depart=round(d, 1) if (d := departs.get(_MESURES[x])) is not None else None,
            )
            for x in leviers
            if x in _MESURES
        ),
    ]


def _volumes(
    actuel: ProcessusActuel,
    etapes: Sequence[Etape],
    lignes: Sequence[LigneTache],
    vue: Vue,
    p: ParametresSop,
    parametres: Parametres,
) -> Volumes:
    """Charge de validation au niveau de départ : c'est elle qui décide si la SOP vaut la peine."""
    frequence = {e.id: e.fois_par_an or actuel.executions_an for e in actuel.etapes}
    heures = {r.intitule: r.heures_an for r in vue.roles}
    validations = executions = 0.0
    for e in etapes:
        if e.type != "agent":
            continue
        fois = frequence.get(e.id) or frequence.get(e.id.removeprefix("controler-"), 0)
        executions += fois
        if e.validation:
            validations += fois
        elif e.autonomie == 2:
            validations += fois * p.echantillon_niveau_2
    retenues = {e.tache for e in etapes if e.tache and e.type == "agent"}
    return Volumes(
        executions_an=round(actuel.executions_an),
        origine="Fréquences validées dans l'ontologie, contrôlées par les exports",
        cout_modeles_an_eur=round(executions * parametres.cout_modele_execution["central"]),
        temps_libere_an_h=round(
            sum(x.etp_liberes * heures.get(x.role, 1600) for x in lignes if x.libelle in retenues)
        ),
        validation_an_h=round(validations * p.minutes_par_validation / 60),
    )


def _alertes(sop: Sop, actuel: ProcessusActuel, lignes: Sequence[LigneTache]) -> list[str]:
    alertes = [x.evolution for x in lignes if x.evolution]
    v = sop.volumes
    prevue = parametres_design().part_supervision * (v.temps_libere_an_h if v else 0)
    if v and v.validation_an_h > prevue:
        alertes.append(
            f"Au départ, valider prend {v.validation_an_h} heures par an, contre {prevue:.0f} "
            f"supposées dans la valeur prévue et {v.temps_libere_an_h} libérées. La valeur "
            "prévue ne sera atteinte qu'en montant en autonomie"
        )
    autres = [e.tache for e in actuel.etapes if e.place == "autre_rythme"]
    if autres:
        alertes.append(f"Hors de cette SOP, car à un autre rythme : {' ; '.join(autres)}")
    parlees = [e.tache for e in sop.etapes if e.tache and _TELEPHONE.search(normaliser(e.tache))]
    if parlees:
        alertes.append(
            f"Reste humain, car la voix n'est pas prise en charge : {' ; '.join(parlees)}"
        )
    fichiers = sorted({e.outil or "" for e in sop.etapes if e.interface == "fichier"})
    if fichiers:
        alertes.append(f"Sans API connue, échange par fichier : {', '.join(fichiers)}")
    return alertes
