"""Photo de l'organisation, en objets simples : les calculs du design n'ont pas de base."""

from collections import defaultdict
from collections.abc import Collection
from uuid import UUID

from pydantic import Field

from repreneuria.apres_rachat.ingestion.lecture import ENTRETIENS
from repreneuria.apres_rachat.tables import Contradiction, Observation, Passage
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Capacite,
    Fait,
    Indicateur,
    JeuDeDonnees,
    Outil,
    Personne,
    Processus,
    Role,
    Tache,
    TacheOutil,
    Unite,
)
from repreneuria.coeur.organisation.valeurs import ClasseCapacite, Statut
from repreneuria.design_orga.tables import NotationTache
from repreneuria.donnees.systemes.tables import Document


class FaitsNonValides(ValueError):
    """Une sous-étape s'appuie sur des faits que personne n'a validés."""


class RoleVu(Modele):
    id: UUID
    intitule: str
    effectif: float
    cout_unitaire: float = 0
    heures_an: float = 1600
    unite: str | None = None
    superieur_id: UUID | None = None

    @property
    def cout(self) -> float:
        return self.effectif * self.cout_unitaire


class TacheVue(Modele):
    id: UUID
    libelle: str
    role_id: UUID | None = None
    processus_id: UUID | None = None
    part: float = 0  # du temps du rôle
    frequence_an: float | None = None
    duree_min: float | None = None
    outils: tuple[str, ...] = ()
    origine: str = "saisie"
    confiance: float = 1
    racontee: bool = False  # quelqu'un en a parlé en entretien


class ProcessusVu(Modele):
    id: UUID
    nom: str
    est_ecrit: bool = False
    code_apqc: str | None = None
    capacite_id: UUID | None = None


class CapaciteVue(Modele):
    id: UUID
    nom: str
    classe: ClasseCapacite | None = None


class Phrase(Modele):
    """Une phrase d'un document ou d'un entretien, avec l'endroit où la lire."""

    texte: str
    source: str


class Vue(Modele):
    roles: tuple[RoleVu, ...] = ()
    taches: tuple[TacheVue, ...] = ()
    processus: tuple[ProcessusVu, ...] = ()
    capacites: tuple[CapaciteVue, ...] = ()
    outils: dict[str, bool | None] = Field(default_factory=dict)  # nom : offre une API
    outils_avec_donnees: tuple[str, ...] = ()
    indicateurs: dict[str, float] = Field(default_factory=dict)
    phrases: tuple[Phrase, ...] = ()
    roles_disperses: tuple[str, ...] = ()
    contient_non_valides: bool = False

    def role(self, identifiant: UUID | None) -> RoleVu | None:
        return next((r for r in self.roles if r.id == identifiant), None)

    def cout_tache(self, tache: TacheVue) -> float:
        role = self.role(tache.role_id)
        return role.cout * tache.part if role else 0.0

    def subordonnes(self, role: RoleVu) -> float:
        """Par encadrant : deux chefs des ventes se partagent seize commerciaux."""
        total = sum(r.effectif for r in self.roles if r.superieur_id == role.id)
        return total / max(role.effectif, 1)

    @property
    def racines(self) -> tuple[RoleVu, ...]:
        return tuple(r for r in self.roles if r.superieur_id is None)

    @property
    def masse_salariale(self) -> float:
        return sum(r.cout for r in self.roles)


def exiger_valides(depot: Depot, tables: Collection[type[Fait]], brouillon: bool) -> None:
    """Refuse de démarrer sur des faits seulement proposés, sauf brouillon."""
    if brouillon:
        return
    restants = {t.__tablename__: len(depot.lister(t, ["propose"])) for t in tables}
    if any(restants.values()):
        detail = ", ".join(f"{n} {nom.replace('_', ' ')}" for nom, n in restants.items() if n)
        raise FaitsNonValides(f"À valider d'abord : {detail} (ou ajouter --brouillon)")


def lire_vue(depot: Depot) -> Vue:
    """Faits validés et proposés ; les rejetés sont écartés."""
    statuts: tuple[Statut, ...] = ("valide", "propose")
    lus: list[Fait] = []

    def lire[T: Fait](table: type[T]) -> list[T]:
        faits = depot.lister(table, statuts)
        lus.extend(faits)
        return faits

    unites = {u.id: u.nom for u in lire(Unite)}
    outils = {o.id: o for o in lire(Outil)}
    liens: dict[UUID, list[str]] = defaultdict(list)
    for lien in lire(TacheOutil):
        if lien.outil_id in outils:
            liens[lien.tache_id].append(outils[lien.outil_id].nom)
    personnes = {p.id for p in lire(Personne)}
    parts: dict[UUID, float] = defaultdict(float)
    origines: dict[UUID, tuple[str, float]] = {}
    for a in lire(Affectation):
        if a.role_id or a.personne_id in personnes:
            parts[a.tache_id] += a.part_temps
            origines[a.tache_id] = (a.source.split(":")[0], a.confiance)
    lire(NotationTache)  # une notation non relue fait aussi du dossier un brouillon
    racontees = {
        o.fait_id for o in depot.lister(Observation) if o.contenu.get("document") == ENTRETIENS
    }
    documents = {d.id: d for d in depot.lister(Document)}
    phrases = [
        Phrase(texte=morceau.strip(), source=documents[p.document_id].nom)
        for p in depot.lister(Passage)
        if p.document_id in documents
        # Une fiche ou une procédure dit ce qui devrait se faire, pas ce qui coince.
        and documents[p.document_id].type not in ("fiches_de_poste", "procedures", "organisation")
        for morceau in _phrases(p.texte)
    ]
    return Vue(
        roles=tuple(
            RoleVu(
                id=r.id,
                intitule=r.intitule,
                effectif=r.effectif,
                cout_unitaire=r.cout_charge_moyen_an or 0,
                heures_an=r.heures_an or 1600,
                unite=unites.get(r.unite_id) if r.unite_id else None,
                superieur_id=r.superieur_id,
            )
            for r in lire(Role)
        ),
        taches=tuple(
            TacheVue(
                id=t.id,
                libelle=t.libelle,
                role_id=t.role_id,
                processus_id=t.processus_id,
                part=parts[t.id],
                frequence_an=t.frequence_an,
                duree_min=t.duree_min,
                outils=tuple(sorted(set(liens[t.id]))),
                origine=origines.get(t.id, ("aucune", 0))[0],
                confiance=origines.get(t.id, ("aucune", 0))[1],
                racontee=t.id in racontees,
            )
            for t in lire(Tache)
        ),
        processus=tuple(
            ProcessusVu(
                id=p.id,
                nom=p.nom,
                est_ecrit=bool(p.est_ecrit),
                code_apqc=p.code_apqc,
                capacite_id=p.capacite_id,
            )
            for p in lire(Processus)
        ),
        capacites=tuple(CapaciteVue(id=c.id, nom=c.nom, classe=c.classe) for c in lire(Capacite)),
        outils={o.nom: o.a_une_api for o in outils.values()},
        outils_avec_donnees=tuple(
            sorted({outils[j.outil_id].nom for j in lire(JeuDeDonnees) if j.outil_id in outils})
        ),
        indicateurs={i.nom: i.valeur for i in lire(Indicateur)},
        phrases=tuple(phrases),
        roles_disperses=tuple(
            c.objet.split("«")[-1].split("»")[0].strip()
            for c in depot.lister(Contradiction)
            if c.type == "dispersion"
        ),
        contient_non_valides=any(f.statut != "valide" for f in lus),
    )


def _phrases(texte: str) -> list[str]:
    """Lignes, puis phrases ; sans les titres ni les questions d'entretien."""
    morceaux = []
    for ligne in texte.splitlines():
        ligne = ligne.replace("**", "").strip()
        if len(ligne) < 20 or ligne.startswith(("#", "Q :", "Présents", "De :", "À :", "Objet")):
            continue
        ligne = ligne.removeprefix("R :").strip()
        morceaux += [m for m in ligne.replace(" ; ", ". ").split(". ") if len(m) >= 20]
    return morceaux
