"""Règles de la revue humaine, indépendantes de la page web."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast, get_args
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.tables import Contradiction, Observation
from repreneuria.avant_rachat.moats import TypeMoat
from repreneuria.coeur.organisation.depot import Depot, RegleOntologie
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Capacite,
    Compte,
    Fait,
    Indicateur,
    JeuDeDonnees,
    JournalValidation,
    Moat,
    Outil,
    Personne,
    Processus,
    Role,
    Tache,
    TacheOutil,
    Unite,
)
from repreneuria.coeur.organisation.valeurs import VoieCapture
from repreneuria.coeur.organisation.valorisation import donnees_de_valeur
from repreneuria.coeur.valeur.controle import ecarts_de_comptes, ecarts_de_temps
from repreneuria.coeur.valeur.cout import DonneesIncompletes, couts_des_taches
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga.tables import NotationTache, Service, TypeAgent
from repreneuria.design_orga.taches import appliquer

TABLES: Mapping[str, type[Fait]] = {
    t.__tablename__: t
    for t in (
        Role,
        Tache,
        NotationTache,
        Capacite,
        Moat,
        Personne,
        Unite,
        Processus,
        Outil,
        JeuDeDonnees,
        Indicateur,
        Compte,
    )
}
NOMS: Mapping[str, str] = {
    "role": "Rôle", "tache": "Tâche", "notation_tache": "Notation d'une tâche",
    "capacite": "Capacité", "moat": "MOAT", "personne": "Personne", "unite": "Unité",
    "processus": "Processus", "outil": "Outil", "jeu_de_donnees": "Jeu de données",
    "indicateur": "Indicateur", "compte": "Compte",
}  # fmt: skip
# Champs offerts à la correction : (nom, libellé, nature). Une nature qui est une table est un lien.
CHAMPS: Mapping[str, tuple[tuple[str, str, str], ...]] = {
    "role": (
        ("intitule", "Intitulé", "texte"),
        ("effectif", "Effectif", "nombre"),
        ("cout_charge_moyen_an", "Coût chargé moyen par an (€)", "nombre"),
        ("heures_an", "Heures par an", "nombre"),
        ("unite_id", "Unité", "unite"),
        ("superieur_id", "Supérieur", "role"),
        ("mission", "Mission", "texte"),
    ),
    "tache": (
        ("libelle", "Libellé", "texte"),
        ("role_id", "Rôle", "role"),
        ("processus_id", "Processus", "processus"),
        ("compte_id", "Compte", "compte"),
        ("frequence_an", "Fois par an, pour tout le rôle", "nombre"),
        ("duree_min", "Durée d'une fois (minutes)", "nombre"),
    ),
    "notation_tache": (
        ("entrees", "Entrées", "choix:structurees,semi_structurees,non_structurees"),
        ("regles", "Règles", "choix:explicites,implicites,jugement"),
        ("nature", "Nature", "choix:information,relation,physique"),
        ("tolerance_erreur", "Tolérance à l'erreur", "choix:forte,moyenne,nulle"),
        ("donnees_disponibles", "Données disponibles", "choix:oui,partiellement,non"),
        ("type_agent", "Type d'agent", "choix:" + ",".join(get_args(TypeAgent))),
        ("service", "Service", "choix:" + ",".join(get_args(Service))),
        ("voie_capture", "Voie de capture", "choix:" + ",".join(get_args(VoieCapture))),
        ("capture_confirmee", "Je confirme cette voie", "oui_non"),
    ),
    "capacite": (
        ("nom", "Nom", "texte"),
        ("classe", "Classe", "choix:differenciante,necessaire,support"),
        ("moat_id", "MOAT qui la fonde", "moat"),
    ),
    "moat": (
        ("type", "Type", "choix:" + ",".join(get_args(TypeMoat))),
        ("note", "Note, de 0 à 3", "entier"),
        ("justification", "Justification", "texte"),
    ),
    "personne": (
        ("pseudonyme", "Pseudonyme", "texte"),
        ("role_id", "Rôle", "role"),
        ("cout_charge_an", "Coût chargé par an (€)", "nombre"),
        ("heures_an", "Heures par an", "nombre"),
        ("est_personne_cle", "Personne clé", "oui_non"),
    ),
    "unite": (("nom", "Nom", "texte"), ("parent_id", "Rattachée à", "unite")),
    "processus": (
        ("nom", "Nom", "texte"),
        ("code_apqc", "Code APQC", "texte"),
        ("est_ecrit", "Procédure écrite", "oui_non"),
    ),
    "outil": (
        ("nom", "Nom", "texte"),
        ("type", "Type", "texte"),
        ("a_une_api", "Offre une API", "oui_non"),
    ),
    "jeu_de_donnees": (
        ("nom", "Nom", "texte"),
        ("outil_id", "Outil", "outil"),
        ("profondeur_annees", "Profondeur (années)", "nombre"),
        ("structure", "Structure", "texte"),
        ("fraicheur", "Fraîcheur", "texte"),
        ("droits", "Droits", "texte"),
    ),
    "indicateur": (
        ("nom", "Nom", "texte"),
        ("valeur", "Valeur", "nombre"),
        ("unite", "Unité de mesure", "texte"),
        ("periode", "Période", "texte"),
    ),
    "compte": (
        ("numero_pcg", "Numéro", "texte"),
        ("libelle", "Libellé", "texte"),
        ("montant", "Montant (€)", "nombre"),
        ("exercice", "Exercice", "entier"),
    ),
}  # fmt: skip
OBLIGATOIRES = {
    "intitule", "effectif", "libelle", "pseudonyme", "nom", "valeur", "unite", "periode",
    "numero_pcg", "montant", "exercice", "entrees", "regles", "nature", "tolerance_erreur",
    "donnees_disponibles", "voie_capture", "note", "justification",
}  # fmt: skip


def titre(fait: Fait) -> str:
    if isinstance(fait, Moat):
        return f"{fait.type.replace('_', ' ').capitalize()}, noté {fait.note}"
    for champ in ("intitule", "libelle", "nom", "pseudonyme"):
        if valeur := getattr(fait, champ, None):
            numero = f"{fait.numero_pcg} " if isinstance(fait, Compte) else ""
            annee = f" ({fait.exercice})" if isinstance(fait, Compte) else ""
            return f"{numero}{valeur}{annee}"
    return str(fait.id)


@dataclass(frozen=True)
class Element:
    type: str
    fait: Fait
    impact: float  # euros par an que ce fait engage
    unite_id: UUID | None
    nom: str | None = None

    @property
    def titre(self) -> str:
        return self.nom or titre(self.fait)


class Revue:
    def __init__(self, session: Session, depot: Depot) -> None:
        self._session = session
        self.depot = depot

    # --- lecture

    def file(
        self,
        type_fait: str | None = None,
        unite_id: UUID | None = None,
        statut: Literal["propose", "valide", "rejete"] = "propose",
    ) -> list[Element]:
        """Du plus lourd en euros au plus léger ; à poids égal, le plus douteux d'abord."""
        roles = {r.id: r for r in self.depot.lister(Role)}
        cout = {i: r.effectif * (r.cout_charge_moyen_an or 0) for i, r in roles.items()}
        personnes = {p.id: p for p in self.depot.lister(Personne)}
        taches = {t.id: t for t in self.depot.lister(Tache)}
        par_tache: dict[UUID, float] = defaultdict(float)
        for a in self.depot.lister(Affectation, ["propose", "valide"]):
            if a.role_id in roles and a.role_id is not None:
                unitaire = roles[a.role_id].cout_charge_moyen_an or 0
                par_tache[a.tache_id] += a.part_temps * (a.effectif_concerne or 0) * unitaire
            elif a.personne_id in personnes and a.personne_id is not None:
                par_tache[a.tache_id] += a.part_temps * (
                    personnes[a.personne_id].cout_charge_an or 0
                )

        def decrire(nom: str, fait: Fait) -> Element:
            impact, unite, nom_tache = 0.0, None, None
            if isinstance(fait, Role):
                impact, unite = cout[fait.id], fait.unite_id
            elif isinstance(fait, Tache):
                impact = par_tache[fait.id]
                unite = roles[fait.role_id].unite_id if fait.role_id in roles else None
            elif isinstance(fait, NotationTache):
                impact, tache = par_tache[fait.tache_id], taches.get(fait.tache_id)
                nom_tache = tache.libelle if tache else None
                if tache and tache.role_id in roles:
                    unite = roles[tache.role_id].unite_id
            elif isinstance(fait, Personne):
                impact = fait.cout_charge_an or 0
                unite = roles[fait.role_id].unite_id if fait.role_id in roles else None
            elif isinstance(fait, Unite):
                impact = sum(cout[i] for i, r in roles.items() if r.unite_id == fait.id)
                unite = fait.id
            elif isinstance(fait, Compte):
                impact = abs(fait.montant)
            return Element(type=nom, fait=fait, impact=impact, unite_id=unite, nom=nom_tache)

        elements = [
            decrire(nom, fait)
            for nom, table in TABLES.items()
            if type_fait in (None, nom)
            for fait in self.depot.lister(table, [statut])
        ]
        if unite_id is not None:
            elements = [e for e in elements if e.unite_id == unite_id]
        return sorted(elements, key=lambda e: (-e.impact, e.fait.confiance, e.titre))

    def obtenir(self, type_fait: str, identifiant: UUID) -> Fait:
        if type_fait not in TABLES:
            raise LookupError(f"Type de fait inconnu : {type_fait}")
        return self.depot.obtenir(TABLES[type_fait], identifiant)

    def appuis(self, fait: Fait) -> list[Observation]:
        return [o for o in self.depot.lister(Observation) if o.fait_id == fait.id]

    def temps(self, tache: Tache) -> list[Affectation]:
        return [
            a
            for a in self.depot.lister(Affectation, ["propose", "valide"])
            if a.tache_id == tache.id
        ]

    def outils(self, tache: Tache) -> list[TacheOutil]:
        return [
            x
            for x in self.depot.lister(TacheOutil, ["propose", "valide"])
            if x.tache_id == tache.id
        ]

    # --- décisions

    def _lies(self, fait: Fait) -> list[Fait]:
        """Le temps et les outils d'une tâche se lisent sur sa page : ils la suivent."""
        if not isinstance(fait, Tache):
            return []
        lies: list[Fait] = [*self.temps(fait), *self.outils(fait)]
        return [x for x in lies if x.statut == "propose"]

    def valider(self, fait: Fait, auteur: str) -> None:
        for x in (fait, *self._lies(fait)):
            self.depot.valider(x, auteur)
        self._appliquer(fait, auteur)

    def _appliquer(self, fait: Fait, auteur: str) -> None:
        if isinstance(fait, NotationTache):
            appliquer(self.depot, fait, auteur)

    def rejeter(self, fait: Fait, auteur: str) -> None:
        lies: Sequence[Fait] = (
            [*self.temps(fait), *self.outils(fait)] if isinstance(fait, Tache) else []
        )
        for x in (fait, *lies):
            self.depot.rejeter(x, auteur)

    def corriger(self, fait: Fait, auteur: str, champs: Mapping[str, Any]) -> None:
        """Ne journalise que ce qui change. Le fait corrigé est validé."""
        changes = {c: v for c, v in champs.items() if getattr(fait, c) != v}
        if changes:
            self.depot.modifier(fait, auteur, **changes)
        elif fait.statut != "valide":
            self.depot.valider(fait, auteur)
        for x in self._lies(fait):
            self.depot.valider(x, auteur)
        self._appliquer(fait, auteur)

    def corriger_temps(self, tache: Tache, part: float, auteur: str) -> None:
        """Part du temps du rôle, de 0 à 1. Zéro retire la tâche du temps du rôle."""
        if not 0 <= part <= 1:
            raise RegleOntologie("La part du temps va de 0 à 100 %")
        actuelles = self.temps(tache)
        if part == 0:
            for a in actuelles:
                self.depot.rejeter(a, auteur)
            return
        if actuelles:
            premiere, *autres = actuelles
            if abs(premiere.part_temps - part) > 1e-9:
                self.depot.modifier(premiere, auteur, part_temps=part)
            for a in autres:
                self.depot.rejeter(a, auteur)
            return
        if tache.role_id is None:
            raise RegleOntologie("Choisir d'abord le rôle de cette tâche")
        role = self.depot.obtenir(Role, tache.role_id)
        personne = next(
            (
                p
                for p in self.depot.lister(Personne, ["propose", "valide"])
                if p.role_id == role.id and role.effectif <= 1
            ),
            None,
        )
        self.ajouter(
            Affectation(
                tache_id=tache.id,
                part_temps=part,
                role_id=None if personne else role.id,
                effectif_concerne=None if personne else role.effectif,
                personne_id=personne.id if personne else None,
            ),
            auteur,
        )

    def ajouter[T: Fait](self, fait: T, auteur: str) -> T:
        """Saisie humaine : elle naît validée, au nom de son auteur."""
        fait.source, fait.statut = "saisie", "propose"
        self.depot.ajouter(fait)
        self.depot.valider(fait, auteur)
        return fait

    def lot(
        self,
        confiance_minimum: float,
        impact_maximum: float,
        type_fait: str | None = None,
        unite_id: UUID | None = None,
    ) -> list[Element]:
        """Faits sûrs et de faible poids. Un fait contredit n'en fait jamais partie."""
        contredits = {c.fait_id for c in self.contradictions()}
        return [
            e
            for e in self.file(type_fait, unite_id)
            if e.fait.confiance >= confiance_minimum
            and e.impact <= impact_maximum
            and e.fait.id not in contredits
        ]

    def contradictions(self, statut: str = "ouverte") -> list[Contradiction]:
        return [c for c in self.depot.lister(Contradiction) if c.statut == statut]

    def trancher(self, contradiction: Contradiction, decision: str, auteur: str) -> None:
        if not decision.strip() or not auteur.strip():
            raise RegleOntologie("Une décision porte un texte et le nom de son auteur")
        contradiction.statut = "tranchee"
        contradiction.decision, contradiction.auteur = decision.strip(), auteur.strip()
        self._session.add(
            JournalValidation(
                entreprise_id=self.depot.entreprise_id,
                entite="Contradiction",
                fait_id=contradiction.id,
                action="trancher",
                auteur=auteur.strip(),
                detail=decision.strip(),
            )
        )
        self._session.flush()

    # --- contrôle

    def controle(self, inclure_proposes: bool = True) -> list[str]:
        """Écarts du modèle de valeur : temps à 100 % par rôle, coûts égaux aux comptes."""
        donnees = donnees_de_valeur(self.depot, inclure_proposes)
        parametres = parametres_de_depart()
        if not donnees.roles:
            return ["Aucun rôle"]
        try:
            couts = couts_des_taches(donnees)
        except DonneesIncompletes as erreur:
            return [str(erreur)]
        ecarts = ecarts_de_temps(donnees, parametres) + ecarts_de_comptes(
            donnees, couts, parametres
        )
        return [str(e) for e in ecarts]

    def a_completer(self) -> dict[str, list[str]]:
        """Ce qu'aucune source n'a dit, et qu'un humain doit demander."""
        roles = self.depot.lister(Role, ["propose", "valide"])
        taches = self.depot.lister(Tache, ["propose", "valide"])
        personnes = {p.id: p.role_id for p in self.depot.lister(Personne, ["propose", "valide"])}
        decrits = {
            a.role_id or personnes.get(cast(UUID, a.personne_id))
            for a in self.depot.lister(Affectation, ["propose", "valide"])
        }
        minutes_connues = {
            a.tache_id for a in self.depot.lister(Affectation, ["propose", "valide"])
        }
        listes = {
            "Rôles sans répartition du temps : entretien à mener": [
                r.intitule for r in roles if r.id not in decrits
            ],
            "Tâches sans part de temps": [
                t.libelle for t in taches if t.id not in minutes_connues and t.role_id in decrits
            ],
            "Rôles sans unité": [r.intitule for r in roles if r.unite_id is None],
            "Tâches sans processus": [t.libelle for t in taches if t.processus_id is None],
        }
        return {nom: noms for nom, noms in listes.items() if noms}
