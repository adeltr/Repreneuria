"""Extension Aéronautique et défense (port de `aero.ts`)."""

from repreneuria.coeur.vocabulaire.contrat import ExtensionSecteur, MetaMetrique

EXTENSION = ExtensionSecteur(
    metriques={
        "BOOK_TO_BILL": MetaMetrique("ratio"),
        "FIXED_PRICE_SHARE": MetaMetrique("percent"),
        "COST_OVERRUN_RATE": MetaMetrique("percent"),
        "BACKLOG": MetaMetrique("currency"),
        "ON_TIME_DELIVERY": MetaMetrique("percent"),
        "WIN_RATE": MetaMetrique("percent"),
        "TOP5_CONTRACT_SHARE": MetaMetrique("percent"),
        "FACILITY_UTILIZATION": MetaMetrique("percent"),
        "MRO_CYCLE_DAYS": MetaMetrique("days"),
        "REVENUE_EXIT": MetaMetrique("currency"),
        "EBITDA_MARGIN_EXIT": MetaMetrique("percent"),
    },
    categories_leviers=(
        "PROGRAM_EXECUTION",
        "CONTRACT_MIX",
        "COMMERCIAL_PIPELINE",
        "EXPORT_FMS",
        "MRO_EFFICIENCY",
        "CAPACITY_UTILIZATION",
        "SUPPLY_CHAIN_CONTROL",
        "OFFSET_STRATEGY",
        "WC_MILESTONES",
    ),
    categories_causes=(
        "GEOPOLITICAL",
        "REGULATORY",
        "PROGRAM",
    ),
    reste_qualitatif=(
        "Sanctions et contrôle des exportations",
        "Risque géopolitique",
        "Conformité",
    ),
)
