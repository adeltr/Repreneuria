"""Vocabulaire commun à toutes les entreprises (port de `base.ts`)."""

from typing import get_args

from repreneuria.coeur.domaine.types import TypeDelta, TypeNoeud, Unite
from repreneuria.coeur.vocabulaire.contrat import MetaMetrique

TYPES_NOEUDS: tuple[str, ...] = get_args(TypeNoeud)
UNITES: tuple[str, ...] = get_args(Unite)
TYPES_DELTA: tuple[str, ...] = get_args(TypeDelta)

# L'expansion de multiple est une hypothèse de scénario : elle n'est pas un levier.
CATEGORIES_LEVIERS: tuple[str, ...] = (
    "PRICING",
    "VOLUME",
    "MIX",
    "COST_PROCUREMENT",
    "COST_OPS",
    "WC_DSO",
    "WC_DIO",
    "WC_DPO",
    "CAPEX_DISCIPLINE",
)

CATEGORIES_CAUSES: tuple[str, ...] = (
    "COMMERCIAL",
    "OPERATIONAL",
    "FINANCIAL",
    "ORGANIZATIONAL",
    "MARKET",
)

METRIQUES: dict[str, MetaMetrique] = {
    "REVENUE": MetaMetrique("currency", "fibo-fnd-acc-cur:Revenue"),
    "COGS": MetaMetrique("currency"),
    "GROSS_PROFIT": MetaMetrique("currency"),
    "OPEX": MetaMetrique("currency"),
    "EBITDA_ENTRY": MetaMetrique("currency", "fibo-fnd-acc-aeq:EBITDA"),
    "EBITDA_MARGIN": MetaMetrique("percent"),
    "DSO": MetaMetrique("days"),
    "DIO": MetaMetrique("days"),
    "DPO": MetaMetrique("days"),
    "WORKING_CAPITAL": MetaMetrique("currency", "fibo-fnd-acc-cur:WorkingCapital"),
    "CAPEX": MetaMetrique("currency"),
    "FCF_ANNUAL": MetaMetrique("currency"),
    "ENTRY_MULTIPLE": MetaMetrique("ratio"),
    "EXIT_MULTIPLE": MetaMetrique("ratio"),
    "HOLD_YEARS": MetaMetrique("years"),
    "NET_DEBT_ENTRY": MetaMetrique("currency", "fibo-fnd-acc-cur:NetDebt"),
    "NET_DEBT_EXIT": MetaMetrique("currency"),
    "EBITDA_EXIT": MetaMetrique("currency"),
    "EQUITY_ENTRY": MetaMetrique("currency"),
    "EQUITY_EXIT": MetaMetrique("currency"),
    "MOIC": MetaMetrique("ratio"),
}

# Posées par l'analyste seulement : aucun levier ne peut les viser.
HYPOTHESES_ANALYSTE = frozenset({"ENTRY_MULTIPLE", "EXIT_MULTIPLE", "HOLD_YEARS"})
