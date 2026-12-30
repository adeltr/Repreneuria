"""Contrôles d'une SOP. Chaque message dit quoi corriger."""

from collections.abc import Collection, Mapping

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.sops.conditions import ConditionInvalide, lire
from repreneuria.sops.schema import (
    AUTONOMIE_MAXIMALE,
    TYPES_SIMPLES,
    Etape,
    FicheAgent,
    Sop,
)

# Champs que le moteur ajoute après une validation humaine
CHAMPS_DU_MOTEUR = {"validation": {"acceptee", "corrigee"}}


class ReferencesSop(Modele):
    """Ce que l'ontologie connaît. None : contrôle impossible, donc non fait."""

    roles: frozenset[str] | None = None  # slugs
    outils: frozenset[str] | None = None
    # tâche (slug) : sa voie de capture est confirmée
    taches: dict[str, bool] | None = None


def _type_valide(declare: str) -> bool:
    """`str`, ou une liste fermée : « simple | ferme | litige »."""
    if declare in TYPES_SIMPLES:
        return True
    choix = [x.strip() for x in declare.split("|")]
    return len(choix) >= 2 and all(x and x not in TYPES_SIMPLES for x in choix)


def choix_de(declare: str) -> list[str]:
    return [x.strip() for x in declare.split("|")] if "|" in declare else []


def controler(
    sop: Sop,
    references: ReferencesSop | None = None,
    fiches: Mapping[str, FicheAgent] | None = None,
) -> list[str]:
    """Liste des problèmes ; vide si la SOP est bonne."""
    refs = references or ReferencesSop()
    problemes: list[str] = []
    dire = problemes.append

    if sop.responsable is None:
        dire("Aucun responsable : ajouter `responsable: role:<rôle>`, un humain répond de la SOP")
    if not sop.escalades:
        dire("Aucune escalade : ajouter au moins une règle sous `escalades`")
    ids = [e.id for e in sop.etapes]
    for double in sorted({i for i in ids if ids.count(i) > 1}):
        dire(f"Étape « {double} » en double : donner un identifiant unique")

    connus: dict[str, str] = {}
    for entree in sop.entrees:
        connus |= entree.champs
        genre, _, nom = entree.source.partition(":")
        if genre == "outil" and nom not in sop.outils_autorises:
            dire(f"Entrée « {entree.nom} » : ajouter « {nom} » à `outils_autorises`")
    for champ, declare in connus.items():
        if not _type_valide(declare):
            dire(f"Champ « {champ} » : type « {declare} » inconnu ({', '.join(TYPES_SIMPLES)})")

    valide_avant = False
    validee: Etape | None = None  # dernière étape à porter un accord humain
    for rang, etape in enumerate(sop.etapes):
        if etape.condition:
            problemes += _condition(etape.condition, connus, f"Étape « {etape.id} »")
        problemes += _etape(etape, sop, connus)
        if etape.type == "agent" and etape.type_agent == "redacteur" and etape.exterieur:
            suite = sop.etapes[rang + 1 :]
            if etape.validation is None and not any(
                e.type_agent == "verificateur" or e.type == "humain" or e.validation for e in suite
            ):
                dire(
                    f"Étape « {etape.id} » : un texte destiné à l'extérieur demande ensuite un "
                    "vérificateur ou une `validation`"
                )
        if etape.agit_dehors and not (
            valide_avant and etape.condition and "validation.acceptee" in etape.condition
        ):
            dire(
                f"Étape « {etape.id} » : l'action « {etape.action} » touche l'extérieur. Une étape "
                "précédente doit porter une `validation`, et celle-ci la condition "
                "`validation.acceptee`"
            )
        if etape.agit_dehors and validee is not None and etape.condition:
            oublies = _champs(validee.condition) - _champs(etape.condition)
            if oublies:
                dire(
                    f"Étape « {etape.id} » : reprendre la condition de « {validee.id} » "
                    f"({', '.join(sorted(oublies))}), sinon l'accord donné à une autre étape "
                    "suffirait à la déclencher"
                )
        valide_avant = valide_avant or etape.validation is not None or etape.type == "humain"
        if etape.validation is not None or etape.type == "humain":
            validee = etape
        connus |= etape.sortie

    for x in sop.escalades:
        problemes += _condition(x.si, connus, f"Escalade vers {x.vers}")
    problemes += _references(sop, refs)
    if fiches is not None:
        problemes += _fiches(sop, fiches)
    return problemes


def _champs(condition: str | None) -> frozenset[str]:
    if condition is None:
        return frozenset()
    try:
        return lire(condition).champs
    except ConditionInvalide:
        return frozenset()


def _etape(etape: Etape, sop: Sop, connus: Collection[str]) -> list[str]:
    nom = f"Étape « {etape.id} »"
    if etape.type == "humain":
        return [] if etape.role else [f"{nom} : dire qui la fait avec `role: role:<rôle>`"]
    if etape.type == "regle":
        return [] if etape.condition else [f"{nom} : une règle demande une `condition`"]
    if etape.type == "outil":
        if not etape.outil or not etape.action:
            return [f"{nom} : préciser `outil` et `action`"]
        if etape.outil not in sop.outils_autorises:
            return [f"{nom} : l'outil « {etape.outil} » n'est pas dans `outils_autorises`"]
        return []
    problemes = []
    if etape.type_agent is None:
        problemes.append(f"{nom} : déclarer un `type_agent` parmi les huit")
    if not etape.agent or not etape.consigne:
        problemes.append(f"{nom} : préciser `agent` et `consigne`")
    if not etape.sortie:
        problemes.append(f"{nom} : déclarer une `sortie` typée")
    for champ, declare in etape.sortie.items():
        if not _type_valide(declare):
            problemes.append(
                f"{nom} : type « {declare} » inconnu pour « {champ} » ({', '.join(TYPES_SIMPLES)} "
                "ou une liste « a | b »)"
            )
        if etape.type_agent == "classeur" and (c := choix_de(declare)) and "incertain" not in c:
            problemes.append(f"{nom} : un classeur doit pouvoir répondre « incertain »")
    if etape.autonomie is None:
        problemes.append(f"{nom} : fixer `autonomie`, de 0 à 3")
        return problemes
    if etape.type_agent and etape.autonomie > AUTONOMIE_MAXIMALE[etape.type_agent]:
        problemes.append(
            f"{nom} : autonomie {etape.autonomie}, le maximum d'un {etape.type_agent} est "
            f"{AUTONOMIE_MAXIMALE[etape.type_agent]}"
        )
    if etape.exterieur and etape.autonomie > 1:
        problemes.append(f"{nom} : tournée vers l'extérieur, elle démarre au niveau 1 au plus")
    if etape.autonomie == 3 and not etape.justification_autonomie:
        problemes.append(
            f"{nom} : le niveau 3 se justifie par une mesure (`justification_autonomie`)"
        )
    if etape.autonomie == 3 and sop.differenciante:
        problemes.append(f"{nom} : capacité différenciante, aucun agent au niveau 3")
    return problemes


def _condition(texte: str, connus: Collection[str], ou: str) -> list[str]:
    try:
        condition = lire(texte)
    except ConditionInvalide as erreur:
        return [f"{ou} : {erreur}"]
    problemes = []
    for champ in sorted(condition.champs):
        racine, _, reste = champ.partition(".")
        if reste in CHAMPS_DU_MOTEUR.get(racine, ()):
            continue
        if champ not in connus:
            problemes.append(f"{ou} : le champ « {champ} » n'est produit par aucune étape avant")
    if problemes or not isinstance(connus, Mapping):
        return problemes
    for groupe in condition.alternatives:
        for c in groupe:
            admis = choix_de(str(connus.get(c.champ, "")))
            if admis and c.valeur not in admis:
                problemes.append(
                    f"{ou} : « {c.champ} » ne vaut jamais « {c.valeur} » ({', '.join(admis)})"
                )
    return problemes


def _references(sop: Sop, refs: ReferencesSop) -> list[str]:
    problemes = []
    if refs.roles is not None:
        cites = {sop.responsable} | {x.vers for x in sop.escalades}
        cites |= {e.role for e in sop.etapes} | {
            e.validation.par for e in sop.etapes if e.validation
        }
        problemes += [
            f"Rôle inconnu de l'entreprise : {r}"
            for r in sorted(x for x in cites if x)
            if r.removeprefix("role:") not in refs.roles
        ]
    if refs.outils is not None:
        problemes += [
            f"Outil inconnu de l'entreprise : {o}"
            for o in sop.outils_autorises
            if o not in refs.outils
        ]
    if refs.taches is not None:
        for t in sop.valeur_prevue.taches:
            cle = t.removeprefix("tache:")
            if cle not in refs.taches:
                problemes.append(f"Tâche inconnue dans `valeur_prevue` : {t}")
            elif not refs.taches[cle]:
                problemes.append(
                    f"Tâche sans voie de capture confirmée : {t}. La confirmer dans la revue, ou "
                    "la retirer de `valeur_prevue`"
                )
    return problemes


def _fiches(sop: Sop, fiches: Mapping[str, FicheAgent]) -> list[str]:
    problemes = []
    for e in sop.etapes:
        if e.type != "agent" or not e.agent:
            continue
        fiche = fiches.get(e.agent)
        if fiche is None:
            problemes.append(f"Étape « {e.id} » : aucune fiche pour l'agent « {e.agent} »")
            continue
        if fiche.type != e.type_agent:
            problemes.append(
                f"Étape « {e.id} » : « {e.agent} » est un {fiche.type}, pas un {e.type_agent}"
            )
        if e.autonomie is not None and e.autonomie > fiche.autonomie_max:
            problemes.append(
                f"Étape « {e.id} » : autonomie {e.autonomie}, la fiche en permet "
                f"{fiche.autonomie_max}"
            )
    return problemes
