"""Des observations aux faits proposés : fusion des doublons et contradictions côte à côte.

Aucun modèle ici. Une règle de choix entre deux versions n'efface jamais l'autre : elle reste
dans la contradiction, que l'humain tranche.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from math import prod
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.extraction import CONFIANCE
from repreneuria.apres_rachat.ingestion.lecture import ENTRETIENS, QUESTIONNAIRE
from repreneuria.apres_rachat.questionnaire import SEUIL_DISPERSION, ResultatRole, agreger
from repreneuria.apres_rachat.tables import Contradiction, Observation, Passage
from repreneuria.apres_rachat.temps import frequence_annuelle, minutes, part_du_temps
from repreneuria.apres_rachat.textes import normaliser, plus_proche, radicaux, ressemblance
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Compte,
    Outil,
    Personne,
    Processus,
    Role,
    Tache,
    TacheOutil,
    Unite,
)
from repreneuria.donnees.systemes.tables import Document

SEUIL_MEME_TACHE = 0.60
SEUIL_TACHE_SANS_ROLE = 0.80
SEUIL_ROLE = 0.75
CONFIANCE_QUESTIONNAIRE = 0.80
CONFIANCE_MAXIMALE = 0.95  # deux sources d'accord peuvent se tromper ensemble
CONFIANCE_FICHE_SEULE = 0.25  # une fiche de poste que personne ne confirme
ECART_DUREE = 1.5
ECART_VOLUME = 1.20
ECART_PARTS = 2.0
COMPTE_DU_PERSONNEL = "641"
# Ces sources décrivent le travail. Un compte rendu ou un contrat cite des événements : ce qu'on
# y lit appuie une tâche connue, mais n'en crée pas.
SOURCES_DE_TACHES = ("procedures", "fiches_de_poste", "questionnaire", ENTRETIENS)
SOURCES_DE_STRUCTURE = ("organisation", "fiches_de_poste")


@dataclass
class _Tache:
    """Une même tâche, vue par une ou plusieurs sources."""

    libelle: str
    observations: list[Observation] = field(default_factory=list)

    def familles(self) -> set[str]:
        return {str(o.contenu.get("document")) for o in self.observations}


def fusionner_confiances(par_famille: Mapping[str, float]) -> float:
    """Chaque nature de source indépendante réduit le doute ; deux entretiens n'en font qu'une."""
    doute = prod(1 - c for c in par_famille.values())
    return round(min(CONFIANCE_MAXIMALE, 1 - doute), 3)


def _confiance(observations: Iterable[Observation]) -> float:
    par_famille: dict[str, float] = defaultdict(float)
    for o in observations:
        famille = str(o.contenu.get("document"))
        par_famille[famille] = max(par_famille[famille], o.confiance)
    return fusionner_confiances(par_famille)


def _principale(observations: Sequence[Observation]) -> Observation:
    return max(observations, key=lambda o: o.confiance)


def regrouper(observations: Sequence[Observation]) -> list[_Tache]:
    """Une source après l'autre, les plus formelles d'abord.

    Une source qui cite deux tâches les distingue : elles ne rejoignent jamais le même groupe.
    """
    rang = {famille: i for i, famille in enumerate(SOURCES_DE_TACHES)}
    par_source: dict[str, list[Observation]] = defaultdict(list)
    for o in observations:
        par_source[o.source].append(o)

    def ordre(dites: list[Observation]) -> tuple[int, int, list[str]]:
        # Jamais l'identifiant : le résultat ne doit pas changer d'un chargement à l'autre.
        libelles = sorted(str(o.contenu["libelle"]) for o in dites)
        return rang.get(str(dites[0].contenu.get("document")), 9), -len(dites), libelles

    groupes: list[_Tache] = []
    for dites in sorted(par_source.values(), key=ordre):
        dites.sort(key=lambda o: str(o.contenu["libelle"]))
        paires = sorted(
            (
                (-note, i, j)
                for i, o in enumerate(dites)
                for j, g in enumerate(groupes)
                if (note := ressemblance(str(o.contenu["libelle"]), g.libelle)) >= SEUIL_MEME_TACHE
            ),
        )
        places: set[int] = set()
        pris: set[int] = set()
        for _, i, j in paires:
            if i not in places and j not in pris:
                groupes[j].observations.append(dites[i])
                places.add(i)
                pris.add(j)
        groupes += [
            _Tache(libelle=str(o.contenu["libelle"]), observations=[o])
            for i, o in enumerate(dites)
            if i not in places
        ]
    return groupes


class Rapprochement:
    def __init__(self, session: Session, depot: Depot, volumes: Mapping[str, float]) -> None:
        self._session = session
        self._depot = depot
        self._volumes = volumes
        self._observations = depot.lister(Observation)
        self._roles = {r.intitule: r for r in depot.lister(Role)}
        self._unites: dict[str, Unite] = {}
        self._outils = {normaliser(o.nom): o for o in depot.lister(Outil)}
        self._processus: dict[str, Processus] = {}
        self._personnes: dict[UUID, Personne] = {}
        self._par_tache: dict[UUID, _Tache] = {}
        self._parts_entretien: dict[UUID, dict[str, float]] = {}

    def lancer(self) -> None:
        self._questionnaire()
        self._rattachements()
        self._services()
        self._processus_ecrits()
        self._outils_cites()
        self._personnes_cles()
        for role in list(self._roles.values()):
            self._taches_du_role(role)
        self._taches_sans_role()
        self._session.flush()

    # --- outils communs

    def _de_type(self, type_observation: str) -> list[Observation]:
        return [o for o in self._observations if o.type == type_observation]

    def _role(self, nom: object) -> Role | None:
        if not nom:
            return None
        proche = plus_proche(str(nom), list(self._roles), SEUIL_ROLE)
        return self._roles[proche] if proche else None

    def _appuyer(self, observations: Iterable[Observation], entite: str, fait_id: UUID) -> None:
        for o in observations:
            o.entite, o.fait_id = entite, fait_id

    def _contredire(
        self,
        type_contradiction: str,
        objet: str,
        versions: Iterable[tuple[str, str]],
        fait: Role | Tache | None = None,
    ) -> None:
        self._session.add(
            Contradiction(
                entreprise_id=self._depot.entreprise_id,
                type=type_contradiction,
                objet=objet,
                versions=[{"valeur": v, "source": s} for v, s in versions],
                entite=type(fait).__name__ if fait else None,
                fait_id=fait.id if fait else None,
            )
        )

    # --- questionnaire

    def _questionnaire(self) -> None:
        self._resultats: dict[UUID, ResultatRole] = {}
        self._source_questionnaire = ""
        document = next((d for d in self._depot.lister(Document) if d.nom == QUESTIONNAIRE), None)
        if document is None:
            return
        self._source_questionnaire = f"questionnaire:{document.id}"
        for resultat in agreger(document.texte):
            role = self._role(resultat.role)
            if role is None:
                self._contredire(
                    "role_inconnu",
                    f"« {resultat.role} » répond au questionnaire mais n'est pas dans la paie",
                    [(resultat.role, self._source_questionnaire)],
                )
                continue
            self._resultats[role.id] = resultat
            for tache in resultat.taches:
                o = Observation(
                    entreprise_id=self._depot.entreprise_id,
                    type="tache",
                    contenu={
                        "libelle": tache,
                        "role": role.intitule,
                        "outils": [],
                        "document": "questionnaire",
                    },
                    source=self._source_questionnaire,
                    citation=f"{resultat.repondants} réponses pour « {role.intitule} »",
                    confiance=CONFIANCE_QUESTIONNAIRE,
                )
                self._session.add(o)
                self._observations.append(o)

    # --- structure

    def _versions(
        self, champ: str, sources: Sequence[str] | None = None
    ) -> dict[UUID, list[tuple[str, Observation]]]:
        versions: dict[UUID, list[tuple[str, Observation]]] = defaultdict(list)
        for o in self._de_type("rattachement"):
            if sources is not None and o.contenu.get("document") not in sources:
                continue
            role = self._role(o.contenu["role"])
            if role and (valeur := o.contenu.get(champ)):
                versions[role.id].append((str(valeur), o))
        return versions

    @staticmethod
    def _choisir(versions: Sequence[tuple[str, Observation]]) -> tuple[str, list[Observation]]:
        """La version la plus récente, puis la mieux appuyée."""

        def merite(valeur: str) -> tuple[float, float]:
            appuis = [o for v, o in versions if v == valeur]
            return max(o.contenu.get("annee") or 0 for o in appuis), _confiance(appuis)

        valeur = max(dict.fromkeys(v for v, _ in versions), key=merite)
        return valeur, [o for v, o in versions if v == valeur]

    @staticmethod
    def _dire(valeur: str, observation: Observation) -> tuple[str, str]:
        annee = observation.contenu.get("annee")
        return f"{valeur} ({annee})" if annee else valeur, observation.source

    def _rattachements(self) -> None:
        for o in self._de_type("rattachement"):
            structure = o.contenu.get("document") in SOURCES_DE_STRUCTURE
            if structure and self._role(o.contenu["role"]) is None:
                self._contredire(
                    "role_inconnu",
                    f"« {o.contenu['role']} » est dans un document mais pas dans la paie",
                    [(o.citation, o.source)],
                )
        for role_id, versions in self._versions("superieur").items():
            role = next(r for r in self._roles.values() if r.id == role_id)
            connues = [
                (chef.intitule, o)
                for valeur, o in versions
                if (chef := self._role(valeur)) and chef.id != role_id
            ]
            if not connues:
                continue
            valeur, appuis = self._choisir(connues)
            role.superieur_id = self._roles[valeur].id
            self._appuyer(appuis, "Role", role.id)
            if len({v for v, _ in connues}) > 1:
                self._contredire(
                    "rattachement",
                    f"Supérieur de « {role.intitule} »",
                    [self._dire(v, o) for v, o in connues],
                    role,
                )
        self._rompre_les_boucles()
        for o in self._de_type("rattachement"):
            effectif = o.contenu.get("effectif")
            connu = self._role(o.contenu["role"])
            if connu and effectif and abs(float(effectif) - connu.effectif) >= 1:
                self._contredire(
                    "effectif",
                    f"Effectif de « {connu.intitule} »",
                    [(f"{connu.effectif:g}", connu.source), self._dire(f"{effectif:g}", o)],
                    connu,
                )

    def _rompre_les_boucles(self) -> None:
        par_id = {r.id: r for r in self._roles.values()}
        for role in par_id.values():
            vus, courant = {role.id}, role
            while courant.superieur_id:
                if courant.superieur_id in vus:
                    courant.superieur_id = None
                    break
                vus.add(courant.superieur_id)
                courant = par_id[courant.superieur_id]

    def _unite(self, nom: str, observations: Sequence[Observation]) -> Unite:
        cle = normaliser(nom)
        if cle not in self._unites:
            self._unites[cle] = self._depot.ajouter(
                Unite(
                    nom=nom,
                    source=_principale(observations).source,
                    confiance=_confiance(observations),
                )
            )
        return self._unites[cle]

    def _services(self) -> None:
        versions = self._versions("service", SOURCES_DE_STRUCTURE)
        services = {normaliser(v): v for vs in versions.values() for v, _ in vs}
        self._services_en_entretien(versions, services)
        for role in self._roles.values():
            if not (dites := versions.get(role.id)):
                continue
            valeur, appuis = self._choisir(dites)
            role.unite_id = self._unite(valeur, appuis).id
            self._appuyer([o for o in appuis if o.fait_id is None], "Role", role.id)
            if len({normaliser(v) for v, _ in dites}) > 1:
                self._contredire(
                    "rattachement",
                    f"Service de « {role.intitule} »",
                    [self._dire(v, o) for v, o in dites],
                    role,
                )
        self._hierarchie_des_unites()

    def _services_en_entretien(
        self,
        versions: dict[UUID, list[tuple[str, Observation]]],
        services: Mapping[str, str],
    ) -> None:
        """La personne se présente : son service y figure, s'il est connu par ailleurs."""
        documents = {d.id: d for d in self._depot.lister(Document)}
        qui = {
            str(o.contenu.get("entretien")): o
            for o in self._de_type("personne")
            if o.contenu.get("entretien")
        }
        for passage in self._depot.lister(Passage):
            presentation = qui.get(str(passage.document_id))
            if passage.rang != 1 or presentation is None or passage.document_id not in documents:
                continue
            role = self._role(presentation.contenu["role"])
            reponse = re.search(r"\*\*R :\*\*(.+)", passage.texte)
            if role is None or reponse is None:
                continue
            # Sans l'intitulé du rôle, qui contient souvent le nom d'un autre service
            dit = normaliser(reponse[1]).replace(normaliser(role.intitule), "", 1)
            dits = [s for s in services if re.search(rf"\b{re.escape(s)}\b", dit)]
            if dits:
                versions[role.id].append((services[max(dits, key=len)], presentation))

    def _hierarchie_des_unites(self) -> None:
        par_id = {r.id: r for r in self._roles.values()}
        votes: dict[UUID, Counter[UUID]] = defaultdict(Counter)
        for role in par_id.values():
            chef = par_id.get(role.superieur_id) if role.superieur_id else None
            if role.unite_id and chef and chef.unite_id and chef.unite_id != role.unite_id:
                votes[role.unite_id][chef.unite_id] += 1
        for unite in self._unites.values():
            if votes[unite.id]:
                parent = votes[unite.id].most_common(1)[0][0]
                # Deux unités ne se commandent pas l'une l'autre.
                if next(u for u in self._unites.values() if u.id == parent).parent_id != unite.id:
                    unite.parent_id = parent

    def _processus_ecrits(self) -> None:
        for o in self._de_type("processus"):
            nom = str(o.contenu["nom"])
            if normaliser(nom) not in self._processus:
                fait = self._depot.ajouter(
                    Processus(nom=nom, est_ecrit=True, source=o.source, confiance=o.confiance)
                )
                self._processus[normaliser(nom)] = fait
            self._appuyer([o], "Processus", self._processus[normaliser(nom)].id)

    def _outils_cites(self) -> None:
        par_nom: dict[str, list[Observation]] = defaultdict(list)
        for o in self._de_type("outil"):
            par_nom[normaliser(str(o.contenu["nom"]))].append(o)
        for cle, observations in par_nom.items():
            if cle not in self._outils:
                self._outils[cle] = self._depot.ajouter(
                    Outil(
                        nom=str(observations[0].contenu["nom"]),
                        source=_principale(observations).source,
                        confiance=_confiance(observations),
                    )
                )
            self._appuyer(observations, "Outil", self._outils[cle].id)

    def _personnes_cles(self) -> None:
        """La direction, et ceux qui disent être seuls à savoir. Le reste demeure un rôle."""
        seuls = {
            str(o.contenu.get("role"))
            for o in self._de_type("constat")
            if o.contenu.get("sujet") == "dependance_personne" and o.contenu.get("role")
        }
        racines = {r.id for r in self._roles.values() if r.superieur_id is None}
        for o in self._de_type("personne"):
            role = self._role(o.contenu["role"])
            if role is None or role.effectif > 1 or role.id in self._personnes:
                continue
            seul = role.intitule in seuls or str(o.contenu["role"]) in seuls
            if not (seul or role.id in racines or role.superieur_id in racines):
                continue
            fait = self._depot.ajouter(
                Personne(
                    pseudonyme=str(o.contenu["pseudonyme"]),
                    role_id=role.id,
                    cout_charge_an=role.cout_charge_moyen_an,
                    heures_an=role.heures_an,
                    est_personne_cle=seul,
                    source=o.source,
                    confiance=o.confiance,
                )
            )
            self._personnes[role.id] = fait
            self._appuyer([o], "Personne", fait.id)

    # --- tâches

    def _taches_du_role(self, role: Role) -> None:
        observations = [
            o
            for o in self._de_type("tache")
            if o.contenu.get("document") in SOURCES_DE_TACHES
            and (r := self._role(o.contenu.get("role")))
            and r.id == role.id
        ]
        groupes = regrouper(observations)
        familles = {f for g in groupes for f in g.familles()}
        temoins = familles & {ENTRETIENS, "questionnaire"}
        taches = {g.libelle: self._ajouter_tache(role, g, bool(temoins)) for g in groupes}
        self._comparer_la_fiche(role, groupes, temoins)
        self._temps_du_role(role, groupes, taches)
        for g in groupes:
            self._frequence_et_duree(role, g, taches[g.libelle])

    def _ajouter_tache(self, role: Role | None, groupe: _Tache, temoins: bool) -> Tache:
        appui = _principale(groupe.observations)
        confiance = _confiance(groupe.observations)
        if temoins and groupe.familles() == {"fiches_de_poste"}:
            confiance = CONFIANCE_FICHE_SEULE
        processus = next(
            (
                self._processus.get(normaliser(str(o.contenu["processus"])))
                for o in groupe.observations
                if o.contenu.get("processus")
            ),
            None,
        )
        tache = self._depot.ajouter(
            Tache(
                libelle=groupe.libelle,
                role_id=role.id if role else None,
                processus_id=processus.id if processus else None,
                compte_id=self._compte_du_personnel(),
                source=appui.source,
                confiance=confiance,
            )
        )
        self._par_tache[tache.id] = groupe
        self._appuyer(groupe.observations, "Tache", tache.id)
        outils: dict[str, list[Observation]] = defaultdict(list)
        for o in groupe.observations:
            for nom in o.contenu.get("outils") or []:
                outils[normaliser(nom)].append(o)
        for cle, appuis in outils.items():
            if outil := self._outils.get(cle):
                self._depot.ajouter(
                    TacheOutil(
                        tache_id=tache.id,
                        outil_id=outil.id,
                        source=_principale(appuis).source,
                        confiance=_confiance(appuis),
                    )
                )
        return tache

    def _compte_du_personnel(self) -> UUID | None:
        if not hasattr(self, "_compte"):
            comptes = [
                c
                for c in self._depot.lister(Compte, ["propose", "valide"])
                if c.numero_pcg == COMPTE_DU_PERSONNEL
            ]
            recent = max(comptes, key=lambda c: c.exercice, default=None)
            self._compte = recent.id if recent else None
        return self._compte

    def _comparer_la_fiche(self, role: Role, groupes: Sequence[_Tache], temoins: set[str]) -> None:
        """Une fiche de poste périmée garde d'anciennes tâches et en oublie de nouvelles."""
        fiche = [g for g in groupes if "fiches_de_poste" in g.familles()]
        if not fiche or not temoins:
            return
        anciennes = [g for g in fiche if g.familles() == {"fiches_de_poste"}]
        absentes = [g for g in groupes if g not in fiche]
        if not anciennes and not absentes:
            return
        source_fiche = next(
            o.source
            for g in fiche
            for o in g.observations
            if o.contenu.get("document") == "fiches_de_poste"
        )
        versions = [(f"Seulement dans la fiche : {g.libelle}", source_fiche) for g in anciennes]
        versions += [
            (f"Absente de la fiche : {g.libelle}", _principale(g.observations).source)
            for g in absentes
        ]
        self._contredire("fiche_de_poste", f"Fiche de poste « {role.intitule} »", versions, role)

    def _parts_dites(self, groupes: Sequence[_Tache]) -> dict[str, dict[str, float]]:
        """{entretien: {libellé: part}}, ramené à 100 % par personne."""
        dites: dict[str, dict[str, float]] = defaultdict(dict)
        for g in groupes:
            for o in g.observations:
                if o.contenu.get("document") != ENTRETIENS or not o.contenu.get("part_du_temps"):
                    continue
                if (part := part_du_temps(str(o.contenu["part_du_temps"]))) is not None:
                    dites[o.source.split("#")[0]][g.libelle] = part
        return {
            source: {t: p / sum(parts.values()) for t, p in parts.items()}
            for source, parts in dites.items()
        }

    def _temps_du_role(
        self, role: Role, groupes: Sequence[_Tache], taches: Mapping[str, Tache]
    ) -> None:
        resultat = self._resultats.get(role.id)
        dites = self._parts_dites(groupes)
        parts: dict[str, float] = {}
        if resultat and resultat.parts:
            source, confiance = self._source_questionnaire, CONFIANCE_QUESTIONNAIRE
            for p in resultat.parts:
                groupe = next(
                    (
                        g
                        for g in groupes
                        if any(o.contenu["libelle"] == p.tache for o in g.observations)
                    ),
                    None,
                )
                if groupe:
                    parts[groupe.libelle] = parts.get(groupe.libelle, 0) + p.moyenne
            if (d := resultat.dispersion) is not None and d > SEUIL_DISPERSION:
                self._contredire(
                    "dispersion",
                    f"Le rôle « {role.intitule} » recouvre des réalités différentes",
                    [
                        (
                            f"{p.tache} : {p.moyenne:.0%}, écart-type {p.ecart_type:.0%}",
                            source,
                        )
                        for p in resultat.parts
                    ],
                    role,
                )
        elif dites:
            source = max(dites, key=lambda s: len(dites[s])) + "#1"
            confiance = CONFIANCE[ENTRETIENS]
            for libelle in dict.fromkeys(t for d in dites.values() for t in d):
                valeurs = [d.get(libelle, 0.0) for d in dites.values()]
                parts[libelle] = sum(valeurs) / len(valeurs)
        total = sum(parts.values())
        if total <= 0:
            return
        personne = self._personnes.get(role.id)
        for libelle, part in parts.items():
            self._depot.ajouter(
                Affectation(
                    tache_id=taches[libelle].id,
                    part_temps=part / total,
                    role_id=None if personne else role.id,
                    effectif_concerne=None if personne else role.effectif,
                    personne_id=personne.id if personne else None,
                    source=source,
                    confiance=confiance,
                )
            )
            self._parts_entretien.setdefault(role.id, {})[libelle] = part / total

    def _frequence_et_duree(self, role: Role, groupe: _Tache, tache: Tache) -> None:
        frequences: list[tuple[float, Observation]] = []
        prevues: list[tuple[float, Observation]] = []
        for o in groupe.observations:
            if (dit := o.contenu.get("frequence")) and (f := frequence_annuelle(str(dit))):
                nombre = f.par_an * (role.effectif if f.portee == "personne" else 1)
                frequences.append((nombre, o))
            if (dit := o.contenu.get("duree")) and (duree := minutes(str(dit))):
                prevues.append((duree, o))
        if not frequences:
            return
        tache.frequence_an = sum(f for f, _ in frequences) / len(frequences)
        self._comparer_au_volume(tache, frequences)
        part = self._parts_entretien.get(role.id, {}).get(groupe.libelle)
        if not part or not role.heures_an:
            return
        tache.duree_min = part * role.effectif * role.heures_an * 60 / tache.frequence_an
        for prevue, o in prevues:
            if max(prevue, tache.duree_min) > ECART_DUREE * min(prevue, tache.duree_min):
                self._contredire(
                    "duree",
                    f"Durée de « {tache.libelle} »",
                    [
                        (f"{prevue:g} minutes, d'après le document", o.source),
                        (
                            f"{tache.duree_min:.0f} minutes, d'après le temps et le nombre "
                            "de fois déclarés",
                            frequences[0][1].source,
                        ),
                    ],
                    tache,
                )

    def _comparer_au_volume(
        self, tache: Tache, frequences: Sequence[tuple[float, Observation]]
    ) -> None:
        """On ne traite pas plus de devis par an que le système n'en contient."""
        mots = radicaux(tache.libelle)
        if radicaux("fournisseurs") & mots:
            return  # les volumes lus sont ceux des clients
        for export, volume in self._volumes.items():
            if not radicaux(export) & mots:
                continue
            for frequence, o in frequences:
                if frequence > ECART_VOLUME * volume:
                    self._contredire(
                        "volume",
                        f"Nombre de fois par an : « {tache.libelle} »",
                        [
                            (f"{frequence:.0f}, soit « {o.contenu['frequence']} »", o.source),
                            (f"{volume:.0f} {export} dans le système", f"systeme:{export}"),
                        ],
                        tache,
                    )

    def _taches_sans_role(self) -> None:
        """Appuient une tâche connue si le libellé est le même ; sinon, restent de côté."""
        for o in self._de_type("tache"):
            if o.fait_id is not None:
                continue
            notes = sorted(
                (
                    (ressemblance(str(o.contenu["libelle"]), g.libelle), str(i), i)
                    for i, g in self._par_tache.items()
                ),
                reverse=True,
            )
            if notes and notes[0][0] >= SEUIL_TACHE_SANS_ROLE:
                self._appuyer([o], "Tache", notes[0][2])
