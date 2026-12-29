"""Gabarit SaaS (port de `saas.ts`)."""

from repreneuria.coeur.gabarits.commun import PONT, Gabarit

GABARIT = Gabarit(
    secteur="saas",
    entrees=(
        "ARR",
        "GROSS_CHURN",
        "EXPANSION_RATE",
        "EBITDA_MARGIN",
        "ENTRY_MULTIPLE",
        "EXIT_MULTIPLE",
        "HOLD_YEARS",
        "NET_DEBT_ENTRY",
        "FCF_ANNUAL",
    ),
    formules={
        "NRR": "1 + EXPANSION_RATE - GROSS_CHURN",
        "ARR_EXIT": "ARR * NRR ^ HOLD_YEARS",
        "REVENUE": "ARR",
        "EBITDA_ENTRY": "ARR * EBITDA_MARGIN",
        "EBITDA_EXIT": "ARR_EXIT * EBITDA_MARGIN",
        "NET_DEBT_EXIT": "NET_DEBT_ENTRY - FCF_ANNUAL * HOLD_YEARS",
        **PONT,
    },
)
