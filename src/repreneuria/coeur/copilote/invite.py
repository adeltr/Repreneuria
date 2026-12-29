"""Consigne du copilote et demande d'une proposition (port de `proxy.ts`)."""

import json
from collections.abc import Callable, Iterable

from repreneuria.coeur.catalogue.catalogue import RefAnalyse
from repreneuria.coeur.copilote.proposition import Proposition, assainir
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.coeur.vocabulaire.socle import HYPOTHESES_ANALYSTE


def construire_consigne(secteur: str, catalogue: Iterable[RefAnalyse] = ()) -> str:
    vocabulaire = vocabulaire_actif(secteur)
    metriques = [c for c in vocabulaire.metriques if c not in HYPOTHESES_ANALYSTE]
    analyses = "\n".join(f"- {a.id} : {a.titre}" for a in catalogue)
    return "\n".join(
        [
            "Tu proposes des causes racines et des leviers de création de valeur.",
            "Réponds par un objet JSON : {causes: [...], leviers: [...]}.",
            f"Catégories de leviers admises : {', '.join(vocabulaire.categories_leviers)}.",
            f"Catégories de causes admises : {', '.join(vocabulaire.categories_causes)}.",
            f"Codes de métriques admis : {', '.join(metriques)}.",
            "Chaque levier a un type_delta (absolute ou percent) et une base_confiance non vide.",
            "Interdit : résultat chiffré de scénario, multiple, hypothèse de simulation.",
            *([f"Analyses à citer dans `preuve` :\n{analyses}"] if analyses else []),
        ]
    )


def demander_proposition(
    secteur: str,
    demande: str,
    appeler: Callable[[str, str], str],
    catalogue: Iterable[RefAnalyse] = (),
) -> Proposition:
    """`appeler(consigne, demande)` rend le texte brut du modèle."""
    brut = json.loads(appeler(construire_consigne(secteur, catalogue), demande))
    if not isinstance(brut, dict):
        raise ValueError("La réponse du modèle n'est pas un objet JSON")
    return assainir(brut, vocabulaire_actif(secteur))
