"""Gabarit aéronautique et défense (port de `aero.ts`).

Un dépassement de coûts ne détruit la marge que sur les contrats à prix fixe : sur les
contrats en régie, il est refacturé.
"""

from repreneuria.coeur.gabarits.commun import PONT, Gabarit

GABARIT = Gabarit(
    secteur="aero",
    entrees=(
        "REVENUE",
        "EBITDA_MARGIN",
        "BOOK_TO_BILL",
        "FIXED_PRICE_SHARE",
        "COST_OVERRUN_RATE",
        "ENTRY_MULTIPLE",
        "EXIT_MULTIPLE",
        "HOLD_YEARS",
        "NET_DEBT_ENTRY",
        "FCF_ANNUAL",
    ),
    formules={
        "REVENUE_EXIT": "REVENUE * BOOK_TO_BILL ^ HOLD_YEARS",
        "EBITDA_MARGIN_EXIT": "EBITDA_MARGIN - COST_OVERRUN_RATE * FIXED_PRICE_SHARE",
        "EBITDA_ENTRY": "REVENUE * EBITDA_MARGIN",
        "EBITDA_EXIT": "REVENUE_EXIT * EBITDA_MARGIN_EXIT",
        "NET_DEBT_EXIT": "NET_DEBT_ENTRY - FCF_ANNUAL * HOLD_YEARS",
        **PONT,
    },
)
