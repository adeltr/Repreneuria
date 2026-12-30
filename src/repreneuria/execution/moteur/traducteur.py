"""D'une SOP à un graphe LangGraph : un nœud par étape, un nœud par contrôle humain.

Le traducteur lit la SOP, il ne la modifie jamais. L'ordre des étapes est fixé ; un agent ne
choisit ni la suivante, ni l'outil.
"""

import hashlib
import time
from collections.abc import Callable, Mapping
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select

from repreneuria.coeur.modeles.client import ErreurModele
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.execution.agents.base import Agent, Resultat, Travail, filtrer
from repreneuria.execution.agents.bibliotheque import CLASSES, Veilleur
from repreneuria.execution.moteur.connecteurs import OutilInterdit
from repreneuria.execution.moteur.contexte import COURANT, Contexte
from repreneuria.execution.moteur.reprise import PointsDeReprise
from repreneuria.execution.tables import ActionFaite, ExecutionEtape, Memoire
from repreneuria.sops.conditions import ConditionInvalide, evaluer, lire
from repreneuria.sops.schema import AUTONOMIE_MAXIMALE, Etape, FicheAgent, Sop

ECHANTILLON = 0.20
CORRECTIONS_LUES = 5
Fabrique = Callable[[str, Contexte], Agent]


def _fusionner(avant: dict[str, Any], apres: dict[str, Any]) -> dict[str, Any]:
    return {**avant, **apres}


class Etat(TypedDict, total=False):
    donnees: Annotated[dict[str, Any], _fusionner]
    controle: dict[str, Any] | None
    arret: str


def fabrique_par_defaut(type_agent: str, contexte: Contexte) -> Agent:
    if type_agent == "veilleur":
        raise RuntimeError("Un veilleur demande un accès aux sources : `fabrique_avec_sources`")
    return CLASSES[type_agent](contexte.client)


def fabrique_avec_sources(externe: ClientExterne) -> Fabrique:
    """Même bibliothèque, avec l'accès aux sources admises du registre."""

    def fabriquer(type_agent: str, contexte: Contexte) -> Agent:
        if type_agent == "veilleur":
            return Veilleur(contexte.client, externe)
        return fabrique_par_defaut(type_agent, contexte)

    return fabriquer


def niveau_en_vigueur(etape: Etape, niveaux: Mapping[str, int]) -> int:
    """Jamais au-dessus du type d'agent, ni de 1 vers l'extérieur."""
    voulu = niveaux.get(etape.id, etape.autonomie or 0)
    plafond = AUTONOMIE_MAXIMALE[etape.type_agent or "redacteur"]
    return min(voulu, plafond, 1 if etape.exterieur else 3)


def condition_vraie(texte: str | None, donnees: Mapping[str, Any]) -> bool:
    """Sans condition : vraie. Un champ jamais produit vient d'une étape sautée : fausse."""
    if texte is None:
        return True
    try:
        return evaluer(lire(texte), donnees)
    except ConditionInvalide:
        return False


def dans_l_echantillon(execution: object, etape: str, part: float = ECHANTILLON) -> bool:
    """Tirage stable : rejouer l'étape donne la même réponse."""
    empreinte = hashlib.sha256(f"{execution}:{etape}".encode()).digest()
    return int.from_bytes(empreinte[:4]) / 2**32 < part


class Traducteur:
    def __init__(
        self,
        sop: Sop,
        fiches: Mapping[str, FicheAgent],
        fabrique: Fabrique = fabrique_par_defaut,
    ) -> None:
        self.sop = sop
        self._fiches = fiches
        self._fabrique = fabrique

    def compiler(self) -> Any:
        graphe: Any = StateGraph(Etat)
        fins = []
        for i, etape in enumerate(self.sop.etapes):
            graphe.add_node(etape.id, self._noeud(etape))
            sortie = etape.id
            if etape.type in ("agent", "humain"):
                sortie = f"controle--{etape.id}"
                graphe.add_node(sortie, self._controle(etape))
                graphe.add_edge(etape.id, sortie)
            fins.append((i, sortie))
        destinations = [e.id for e in self.sop.etapes] + [END]
        graphe.add_conditional_edges(START, self._suivante(-1), destinations)
        for i, sortie in fins:
            suite = [e.id for e in self.sop.etapes[i + 1 :]] + [END]
            graphe.add_conditional_edges(sortie, self._suivante(i), suite)
        return graphe.compile(checkpointer=PointsDeReprise())

    def _suivante(self, rang: int) -> Callable[[Etat], str]:
        def choisir(etat: Etat) -> str:
            if etat.get("arret"):
                return END
            for e in self.sop.etapes[rang + 1 :]:
                if condition_vraie(e.condition, etat["donnees"]):
                    return e.id
                if e.type == "regle":
                    return END
            return END

        return choisir

    # --- nœuds

    def _noeud(self, etape: Etape) -> Callable[[Etat], dict[str, Any]]:
        if etape.type == "agent":
            return lambda etat: self._agent(etape, etat)
        if etape.type == "outil":
            return lambda etat: self._outil(etape, etat)
        if etape.type == "humain":
            return lambda etat: {
                "controle": self._demande(
                    etape, "humain", etape.role or "", [etape.tache or etape.id], {}, etat
                )
            }
        return lambda etat: {"controle": None}

    def _agent(self, etape: Etape, etat: Etat) -> dict[str, Any]:
        c = COURANT.get()
        assert etape.type_agent is not None and etape.agent is not None
        donnees = filtrer(etat["donnees"], self.sop.donnees_interdites)
        niveau = niveau_en_vigueur(etape, c.niveaux)
        debut, cout_avant, jetons_avant = time.monotonic(), c.cout_eur, c.jetons
        depasse = c.cout_eur > c.plafonds.cout_eur or c.duree_s > c.plafonds.duree_s
        try:
            if depasse:
                raise ErreurModele("Plafond de coût ou de durée atteint")
            resultat = self._fabrique(etape.type_agent, c).executer(
                Travail(
                    etape=etape,
                    fiche=self._fiches[etape.agent],
                    donnees=donnees,
                    reference=self._reference(etape, donnees, c),
                    corrections=self._corrections(etape.agent, c),
                    entreprise=self.sop.entreprise,
                    aujourd_hui=c.maintenant().date(),
                )
            )
        except ErreurModele as erreur:
            # L'agent n'a rien rendu : un humain fait l'étape.
            resultat = Resultat({}, [f"L'agent n'a pas pu répondre : {erreur}"])
        duree = time.monotonic() - debut
        c.duree_s += duree
        c.session.add(
            ExecutionEtape(
                entreprise_id=c.entreprise_id,
                execution_id=c.execution_id,
                etape=etape.id,
                type_agent=etape.type_agent,
                niveau=niveau,
                entree=_en_json({k: v for k, v in donnees.items() if k != "document"}),
                sortie=_en_json(resultat.sortie),
                signalements=resultat.signalements,
                duree_s=duree,
                jetons=c.jetons - jetons_avant,
                cout_eur=c.cout_eur - cout_avant,
            )
        )
        c.session.flush()
        apres = {**etat["donnees"], **resultat.sortie}
        return {
            "donnees": _en_json(resultat.sortie),
            "controle": self._controle_requis(etape, niveau, resultat, apres, etat, c),
        }

    def _controle_requis(
        self,
        etape: Etape,
        niveau: int,
        resultat: Resultat,
        apres: Mapping[str, Any],
        etat: Etat,
        c: Contexte,
    ) -> dict[str, Any] | None:
        propres = set(etape.sortie)
        if etape is next(e for e in self.sop.etapes if e.type == "agent"):
            # Une règle sur une donnée d'entrée ne dépend d'aucune étape : contrôlée d'emblée.
            produits = {c for e in self.sop.etapes for c in e.sortie}
            propres |= set(apres) - produits
        declenchees = [
            x
            for x in self.sop.escalades
            if lire(x.si).champs & propres and condition_vraie(x.si, apres)
        ]
        repond = self.sop.responsable or ""
        if declenchees or resultat.signalements:
            motifs = list(dict.fromkeys([*(x.motif for x in declenchees), *resultat.signalements]))
            # Plusieurs règles : la dernière déclarée est la plus élevée dans la hiérarchie.
            vers = next((x.vers for x in reversed(declenchees) if x.vers != repond), repond)
            return self._demande(etape, "escalade", vers, motifs, resultat.sortie, etat)
        if niveau <= 1 and etape.validation:
            par = etape.validation.par
            return self._demande(etape, "validation", par, [], resultat.sortie, etat)
        if niveau == 2 and dans_l_echantillon(c.execution_id, etape.id):
            par = etape.validation.par if etape.validation else repond
            return self._demande(etape, "echantillon", par, [], resultat.sortie, etat)
        return None

    def _demande(
        self,
        etape: Etape,
        genre: str,
        role: str,
        motifs: list[str],
        proposition: Mapping[str, Any],
        etat: Etat,
    ) -> dict[str, Any]:
        champs = dict(etape.sortie)
        contexte = {**etat["donnees"], **proposition}
        if etape.type_agent == "verificateur":
            # Refuser un texte n'aide personne : l'humain peut le corriger ici.
            champs |= {c: "str" for c in ("objet", "message") if c in contexte}
        return _en_json(
            {
                "etape": etape.id,
                "genre": genre,
                "role": role,
                "motifs": motifs,
                "proposition": dict(proposition),
                "contexte": {k: v for k, v in contexte.items() if k != "validation"},
                "champs": champs,
                "delai": etape.validation.delai_max if etape.validation else "24h",
            }
        )

    @staticmethod
    def _controle(etape: Etape) -> Callable[[Etat], dict[str, Any]]:
        def controler(etat: Etat) -> dict[str, Any]:
            demande = etat.get("controle")
            if not demande:
                return {"controle": None}
            if demande["genre"] == "echantillon":
                # Relu après coup : le dossier continue. Le lanceur garde la demande.
                COURANT.get().echantillons.append(demande)
                return {"controle": None}
            decision = interrupt(demande)
            if decision["statut"] == "refusee":
                return {
                    "controle": None,
                    "arret": "refusee",
                    "donnees": {
                        "validation": {
                            "acceptee": False,
                            "corrigee": False,
                            "etape": etape.id,
                        }
                    },
                }
            corrige = decision.get("correction") or {}
            return {
                "controle": None,
                "donnees": {
                    **corrige,
                    "validation": {
                        "acceptee": True,
                        "corrigee": bool(corrige),
                        "etape": etape.id,
                    },
                },
            }

        return controler

    def _outil(self, etape: Etape, etat: Etat) -> dict[str, Any]:
        c = COURANT.get()
        assert etape.outil is not None and etape.action is not None
        self._autoriser(etape.outil, c)
        if etape.agit_dehors:
            # Contrôle du moteur, en plus de la condition écrite dans la SOP : l'accord doit
            # porter sur le texte de cette action, pas sur celui d'une étape précédente.
            accord = etat["donnees"].get("validation") or {}
            if accord.get("acceptee") is not True or accord.get("etape") != self._relue(etape):
                raise OutilInterdit(f"{etape.id} : aucun humain n'a accepté cette action")
        contenu = filtrer(etat["donnees"], self.sop.donnees_interdites)
        contenu = {k: v for k, v in contenu.items() if k not in ("document", "validation")}
        c.session.add(
            ActionFaite(
                entreprise_id=c.entreprise_id,
                execution_id=c.execution_id,
                etape=etape.id,
                outil=etape.outil,
                action=etape.action,
                contenu=_en_json(contenu),
            )
        )
        c.session.flush()
        return {"controle": None}

    def _relue(self, action: Etape) -> str | None:
        """Étape dont l'accord humain commande cette action."""
        avant = self.sop.etapes[: self.sop.etapes.index(action)]
        return next((e.id for e in reversed(avant) if e.validation or e.type == "humain"), None)

    def _autoriser(self, outil: str, c: Contexte) -> None:
        if outil not in self.sop.outils_autorises:
            raise OutilInterdit(f"« {outil} » n'est pas dans `outils_autorises`")
        if outil not in c.connecteurs:
            raise OutilInterdit(f"« {outil} » n'a pas de connecteur")

    def _reference(
        self, etape: Etape, donnees: Mapping[str, Any], c: Contexte
    ) -> dict[str, Any] | None:
        """Seconde source d'un rapprochement, lue dans l'outil et jamais dans le document."""
        entree = next((x for x in self.sop.entrees if x.nom == etape.entree), None)
        if etape.type_agent != "rapprocheur" or entree is None:
            return None
        genre, _, outil = entree.source.partition(":")
        if genre != "outil":
            return None
        self._autoriser(outil, c)
        cle = str(donnees.get("numero") or "")
        return c.connecteurs[outil].lire(entree.nom, cle) if cle else None

    @staticmethod
    def _corrections(agent: str, c: Contexte) -> tuple[str, ...]:
        requete = (
            select(Memoire)
            .where(Memoire.entreprise_id == c.entreprise_id, Memoire.agent == agent)
            .order_by(Memoire.cree_le.desc())
            .limit(CORRECTIONS_LUES)
        )
        return tuple(
            f"{m.champ} : « {m.corrige} » et non « {m.propose} »"
            for m in c.session.scalars(requete)
        )


def _en_json(valeurs: Mapping[str, Any]) -> dict[str, Any]:
    """Les dates deviennent du texte : l'état se relit tel quel après un redémarrage."""
    return {
        k: v.isoformat() if hasattr(v, "isoformat") else _en_json(v) if isinstance(v, dict) else v
        for k, v in valeurs.items()
    }
