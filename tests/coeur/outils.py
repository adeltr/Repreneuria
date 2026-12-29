"""Aides partagées par les tests du cœur."""

from uuid import UUID

from repreneuria.coeur.domaine.modeles import (
    Hypothese,
    Levier,
    LevierDeScenario,
    Metrique,
    Scenario,
)
from repreneuria.coeur.domaine.types import StatutLevier, TypeDelta
from repreneuria.coeur.moteur.scenario import simuler

ENTREPRISE = UUID(int=1)


def levier(
    categorie: str,
    code: str,
    delta: float,
    type_delta: TypeDelta = "absolute",
    statut: StatutLevier = "valide",
    identifiant: str = "l1",
) -> Levier:
    return Levier(
        id=identifiant,
        noeud_id="n1",
        libelle=f"{categorie} sur {code}",
        mecanisme="mécanisme de test",
        categorie=categorie,
        code_metrique=code,
        delta_attendu=delta,
        type_delta=type_delta,
        delai_impact_jours=90,
        effort="moyen",
        confiance=0.6,
        base_confiance="cas de test",
        source="modele",
        statut=statut,
    )


def jouer(
    metriques: list[Metrique], *leviers: Levier, hypotheses: dict[str, float] | None = None
) -> dict[str, float]:
    scenario = Scenario(
        id="s1",
        leviers=tuple(
            LevierDeScenario(levier_id=x.id, delta=x.delta_attendu, type_delta=x.type_delta)
            for x in leviers
        ),
        hypotheses=tuple(
            Hypothese(code_metrique=c, valeur=v) for c, v in (hypotheses or {}).items()
        ),
    )
    resultats = simuler(scenario, metriques, leviers)
    assert all(r.calcule_par == "moteur" for r in resultats)
    return {r.code_metrique: r.valeur for r in resultats}
