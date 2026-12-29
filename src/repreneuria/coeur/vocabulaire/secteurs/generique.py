"""Extension générique : un compte d'exploitation simple, sans rien de propre à un secteur."""

from collections.abc import Mapping

from repreneuria.coeur.vocabulaire.contrat import ExtensionSecteur, MetaMetrique

# Reliées au pont de valeur par `gabarits/exploitation.py`.
METRIQUES_EXPLOITATION: Mapping[str, MetaMetrique] = {
    "REVENUE_GROWTH": MetaMetrique("percent"),
    "OPEX_GROWTH": MetaMetrique("percent"),
    "WORKING_CAPITAL_ENTRY": MetaMetrique("currency"),
    "REVENUE_EXIT": MetaMetrique("currency"),
    "COGS_EXIT": MetaMetrique("currency"),
    "OPEX_EXIT": MetaMetrique("currency"),
}

EXTENSION = ExtensionSecteur(metriques=METRIQUES_EXPLOITATION, categories_leviers=())
