"""Extension SaaS (port de `saas.ts`)."""

from repreneuria.coeur.vocabulaire.contrat import ExtensionSecteur, MetaMetrique

EXTENSION = ExtensionSecteur(
    metriques={
        "ARR": MetaMetrique("currency"),
        "GROSS_CHURN": MetaMetrique("percent"),
        "EXPANSION_RATE": MetaMetrique("percent"),
        "NRR": MetaMetrique("ratio"),
        "CAC": MetaMetrique("currency"),
        "LTV": MetaMetrique("currency"),
        "ARR_EXIT": MetaMetrique("currency"),
    },
    categories_leviers=(
        "RETENTION",
        "EXPANSION",
        "SALES_EFFICIENCY",
    ),
)
