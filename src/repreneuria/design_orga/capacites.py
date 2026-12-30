"""E5.2 — Carte des capacités, classement et maturité.

Le modèle rattache chaque processus à une capacité de la liste. La classe vient des MOATs, la
maturité de mesures de l'ontologie : aucune note n'est donnée par le modèle.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from repreneuria.apres_rachat.textes import normaliser, radicaux
from repreneuria.avant_rachat.moats import NOMS as NOMS_MOATS
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Capacite, Moat, Processus
from repreneuria.coeur.organisation.valeurs import ClasseCapacite, Maturite
from repreneuria.coeur.vocabulaire.contrat import CapaciteType
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.design_orga.parametres import ParametresDesign
from repreneuria.design_orga.vue import ProcessusVu, Vue

ETAPE = "capacites"
CONFIANCE_MODELE = 0.50
DOMAINES = (
    "Développer l'offre",
    "Vendre et fidéliser",
    "Acheter et approvisionner",
    "Produire ou délivrer le service",
    "Servir le client après la vente",
    "Gérer les finances",
    "Gérer les personnes",
    "Gérer les systèmes et les données",
    "Piloter et se conformer",
)
# Capacités de soutien, les mêmes dans tous les secteurs
COMMUNES = (
    CapaciteType("Tenir des comptes justes", "Gérer les finances"),
    CapaciteType("Payer et former les salariés", "Gérer les personnes"),
    CapaciteType("Garder les systèmes disponibles", "Gérer les systèmes et les données"),
    CapaciteType("Décider sur des chiffres à jour", "Piloter et se conformer"),
)
OUTILS_GENERAUX = frozenset({"tableur", "messagerie"})
_INTERDITS = frozenset(
    radicaux("service direction département équipe logiciel ERP CRM outil module application")
)


class LibelleInvalide(ValueError):
    """Une capacité se nomme par ce qu'elle produit, pas par un service ni un outil."""


class Rattachement(BaseModel):
    model_config = ConfigDict(extra="ignore")

    raison: str = Field(description="une phrase courte")
    capacite: int = Field(description="numéro pris dans la liste, 0 si aucune ne convient")


class CapaciteEvaluee(Modele):
    nom: str
    domaine: str
    classe: ClasseCapacite
    raison: str  # de la classe
    processus: tuple[str, ...]
    maturite: Maturite
    faits: dict[str, str]  # dimension : ce qui fonde la note
    cible: int
    cout: float

    @property
    def actuelle(self) -> int:
        return int(min(self.maturite.model_dump().values()))

    @property
    def ecart(self) -> int:
        return max(0, self.cible - self.actuelle)


def controler_libelle(nom: str) -> str:
    """« Le service achats » ou « L'ERP » ne sont pas des capacités."""
    mots = normaliser(nom).split()
    verbe = bool(mots) and mots[0].endswith(("er", "ir", "re"))
    if not verbe or radicaux(" ".join(mots[:3])) & _INTERDITS:
        raise LibelleInvalide(f"Nommer la capacité par ce qu'elle produit : « {nom} »")
    return nom


def types_de_capacites(secteur: str) -> tuple[CapaciteType, ...]:
    return (*vocabulaire_actif(secteur).extension.capacites, *COMMUNES)


CONSIGNE = """Tu rattaches un processus d'une entreprise à la capacité qu'il sert le plus.
Une capacité est un résultat que l'entreprise sait produire. Lis le nom du processus et ses
tâches, demande-toi quel résultat manquerait s'il s'arrêtait, puis donne le numéro de la capacité.
Réponds 0 si aucune ne convient."""


def rattacher(client: ClientModele, vue: Vue, types: Sequence[CapaciteType]) -> dict[UUID, str]:
    """Un appel par processus : un petit modèle se trompe quand on les groupe.

    Un numéro hors de la liste laisse le processus à rattacher par un humain.
    """
    liste = "\n".join(f"{i}. {t.nom}" for i, t in enumerate(types, start=1))
    resultat = {}
    for p in vue.processus:
        taches = sorted(t.libelle for t in vue.taches if t.processus_id == p.id)
        contenu = (
            f"Capacités :\n{liste}\n\nProcessus : {p.nom}\n"
            f"Tâches : {' ; '.join(taches) or 'aucune connue'}"
        )
        dit = client.appel_type(Rattachement, CONSIGNE, contenu, etape=ETAPE)
        if 1 <= dit.capacite <= len(types):
            resultat[p.id] = types[dit.capacite - 1].nom
    return resultat


def classer(
    type_capacite: CapaciteType, moats: Mapping[str, tuple[int, str]], minimum: int
) -> tuple[ClasseCapacite, str, str | None]:
    """Classe, raison, et type du MOAT qui la fonde."""
    if type_capacite in COMMUNES:
        return "support", "Fait tourner l'entreprise, invisible du client", None
    forts = [m for m in type_capacite.moats if moats.get(m, (0, ""))[0] >= minimum]
    if forts:
        meilleur = max(forts, key=lambda m: moats[m][0])
        note, preuve = moats[meilleur]
        nom = NOMS_MOATS[meilleur]  # type: ignore[index]
        return "differenciante", f"MOAT « {nom} » noté {note} sur 3 : {preuve}", meilleur
    return "necessaire", "Aucun MOAT noté au moins 2 ne la fonde", None


def mesurer_maturite(vue: Vue, processus: Sequence[ProcessusVu]) -> tuple[Maturite, dict[str, str]]:
    ids = {p.id for p in processus}
    taches = [t for t in vue.taches if t.processus_id in ids]
    faits: dict[str, str] = {}
    uniques = [t for t in taches if (r := vue.role(t.role_id)) and r.effectif <= 1]
    part = len(uniques) / len(taches) if taches else 1.0
    personnes = 1 if part >= 1 else 2 if part > 0.5 else 3
    faits["personnes"] = f"{len(uniques)} tâches sur {len(taches)} à un seul titulaire"

    ecrits = sum(p.est_ecrit for p in processus)
    note_processus = 3 if processus and ecrits == len(processus) else 2 if ecrits else 1
    faits["processus"] = f"{ecrits} processus écrits sur {len(processus)}"

    outils = {o for t in taches for o in t.outils}
    dedies = {o for o in outils if normaliser(o) not in OUTILS_GENERAUX}
    if not dedies:
        technologie = 1
    elif len(dedies) < len(outils):
        technologie = 2
    else:
        technologie = 4 if all(vue.outils.get(o) for o in dedies) else 3
    faits["technologie"] = f"Outils : {', '.join(sorted(outils)) or 'aucun connu'}"

    avec = outils & set(vue.outils_avec_donnees)
    donnees = 3 if avec else 2 if dedies else 1
    faits["donnees"] = (
        f"Données exploitables dans {', '.join(sorted(avec))}"
        if avec
        else "Aucun jeu de données relevé dans ces outils"
    )

    unites = {r.unite for t in taches if (r := vue.role(t.role_id)) and r.unite}
    gouvernance = 3 if len(unites) == 1 else 2 if unites else 1
    faits["gouvernance"] = (
        f"Une seule unité en répond : {next(iter(unites))}"
        if len(unites) == 1
        else f"Partagée entre {len(unites)} unités"
    )
    return (
        Maturite(
            personnes=personnes,
            processus=note_processus,
            technologie=technologie,
            donnees=donnees,
            gouvernance=gouvernance,
        ),
        faits,
    )


def evaluer(
    vue: Vue,
    types: Sequence[CapaciteType],
    rattachements: Mapping[UUID, str],
    moats: Mapping[str, tuple[int, str]],
    p: ParametresDesign,
    classes_validees: Mapping[str, ClasseCapacite] | None = None,
) -> list[CapaciteEvaluee]:
    """Les écarts les plus grands d'abord, capacités différenciantes en tête."""
    par_nom: dict[str, list[ProcessusVu]] = defaultdict(list)
    for x in vue.processus:
        if nom := rattachements.get(x.id):
            par_nom[nom].append(x)
    resultat = []
    for t in types:
        controler_libelle(t.nom)
        if not (processus := par_nom.get(t.nom)):
            continue
        classe, raison, _ = classer(t, moats, p.moat_minimum)
        if (validee := (classes_validees or {}).get(t.nom)) and validee != classe:
            classe, raison = validee, "Classe fixée par un humain"
        maturite, faits = mesurer_maturite(vue, processus)
        ids = {x.id for x in processus}
        resultat.append(
            CapaciteEvaluee(
                nom=t.nom,
                domaine=t.domaine,
                classe=classe,
                raison=raison,
                processus=tuple(x.nom for x in processus),
                maturite=maturite,
                faits=faits,
                cible=p.maturite_cible[classe],
                cout=sum(vue.cout_tache(x) for x in vue.taches if x.processus_id in ids),
            )
        )
    rang = {"differenciante": 0, "necessaire": 1, "support": 2}
    return sorted(resultat, key=lambda c: (rang[c.classe], -c.ecart, -c.cout))


def lire_moats(depot: Depot) -> dict[str, Moat]:
    """La meilleure note par type."""
    par_type: dict[str, Moat] = {}
    for m in depot.lister(Moat, ["valide", "propose"]):
        if m.type not in par_type or m.note > par_type[m.type].note:
            par_type[m.type] = m
    return par_type


def enregistrer(
    depot: Depot, capacites: Sequence[CapaciteEvaluee], types: Sequence[CapaciteType], minimum: int
) -> None:
    """Capacités au statut `propose`, avec le lien des processus. Refuse de doubler la carte."""
    if depot.lister(Capacite):
        raise ValueError("La carte des capacités existe déjà : la suite se fait dans la revue")
    moats = lire_moats(depot)
    notes = {k: (m.note, m.justification) for k, m in moats.items()}
    par_nom = {t.nom: t for t in types}
    processus = {p.nom: p for p in depot.lister(Processus, ["valide", "propose"])}
    for c in capacites:
        fondement = classer(par_nom[c.nom], notes, minimum)[2]
        fait = depot.ajouter(
            Capacite(
                nom=c.nom,
                niveau=2,
                classe=c.classe,
                maturite_actuelle=c.maturite.model_dump(),
                maturite_cible=dict.fromkeys(c.maturite.model_dump(), c.cible),
                moat_id=moats[fondement].id if fondement else None,
                source=f"modele:{ETAPE}",
                confiance=CONFIANCE_MODELE,
            )
        )
        for nom in c.processus:
            processus[nom].capacite_id = fait.id


def actualiser(depot: Depot, capacites: Sequence[CapaciteEvaluee]) -> None:
    """Après la revue : la maturité suit les processus rattachés ; la classe validée reste."""
    par_nom = {c.nom: c for c in capacites}
    for fait in depot.lister(Capacite, ["valide", "propose"]):
        if evaluee := par_nom.get(fait.nom):
            fait.maturite_actuelle = evaluee.maturite.model_dump()


def alertes(capacites: Sequence[CapaciteEvaluee], p: ParametresDesign) -> list[str]:
    nombre = sum(c.classe == "differenciante" for c in capacites)
    bornes = p.differenciantes
    if nombre < bornes.minimum:
        return [
            f"{nombre} capacité(s) différenciante(s), il en faut {bornes.minimum} au moins : "
            "noter les MOATs avec les données de l'entreprise, ou revoir la thèse"
        ]
    if nombre > bornes.maximum:
        return [f"{nombre} capacités différenciantes : le classement est trop généreux"]
    return []


def rendre(
    capacites: Sequence[CapaciteEvaluee], orphelins: Sequence[str], p: ParametresDesign
) -> str:
    noms = {"differenciante": "Différenciante", "necessaire": "Nécessaire", "support": "Support"}
    corps = ["# Capacités", "", "## Carte", "", "| Domaine | Capacité | Classe |", "|---|---|---|"]
    for domaine in DOMAINES:
        corps += [
            f"| {domaine} | {c.nom} | {noms[c.classe]} |" for c in capacites if c.domaine == domaine
        ]
    corps += [
        "",
        "## Maturité et écarts",
        "",
        "La maturité d'une capacité est la plus basse de ses cinq notes.",
        "",
        "| Capacité | Personnes | Processus | Technologie | Données | Gouvernance | Maturité | "
        "Cible | Écart |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for c in capacites:
        m = c.maturite
        corps.append(
            f"| {c.nom} | {m.personnes} | {m.processus} | {m.technologie} | {m.donnees} | "
            f"{m.gouvernance} | **{c.actuelle}** | {c.cible} | {c.ecart} |"
        )
    corps += ["", "## Ce qui fonde chaque ligne", ""]
    for c in capacites:
        corps += [
            f"**{c.nom}** ({noms[c.classe].lower()}). {c.raison}.",
            "",
            f"- Processus : {' ; '.join(c.processus)}",
            f"- {' ; '.join(c.faits.values())}",
            "",
        ]
    corps += ["## À valider", "", "- La classe de chaque capacité et le MOAT qui la fonde."]
    corps += [f"- **{a}**." for a in alertes(capacites, p)]
    if orphelins:
        corps.append(f"- Processus sans capacité : {' ; '.join(orphelins)}.")
    return "\n".join(corps) + "\n"
