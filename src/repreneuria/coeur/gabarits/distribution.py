"""Gabarit distribution entre professionnels.

- `COGS` suit le chiffre d'affaires ; `OPEX` a sa propre croissance.
- `FCF_ANNUAL` est le flux annuel avant variation du BFR et avant tout levier : les gains
  de coût n'y sont pas ajoutés, ce qui est prudent.
- `EBITDA_ENTRY` et `WORKING_CAPITAL_ENTRY` sont figés à l'entrée.
"""

from repreneuria.coeur.gabarits.commun import PONT, Gabarit

_BFR = "(REVENUE{0} * DSO + COGS{0} * DIO - COGS{0} * DPO) / 365"

GABARIT = Gabarit(
    secteur="distribution",
    entrees=(
        "REVENUE",
        "COGS",
        "OPEX",
        "REVENUE_GROWTH",
        "OPEX_GROWTH",
        "DSO",
        "DIO",
        "DPO",
        "ENTRY_MULTIPLE",
        "EXIT_MULTIPLE",
        "HOLD_YEARS",
        "NET_DEBT_ENTRY",
        "FCF_ANNUAL",
    ),
    figees={
        "EBITDA_ENTRY": "REVENUE - COGS - OPEX",
        "WORKING_CAPITAL_ENTRY": _BFR.format(""),
    },
    formules={
        "REVENUE_EXIT": "REVENUE * (1 + REVENUE_GROWTH) ^ HOLD_YEARS",
        "COGS_EXIT": "COGS * (1 + REVENUE_GROWTH) ^ HOLD_YEARS",
        "OPEX_EXIT": "OPEX * (1 + OPEX_GROWTH) ^ HOLD_YEARS",
        "EBITDA_EXIT": "REVENUE_EXIT - COGS_EXIT - OPEX_EXIT",
        "WORKING_CAPITAL": _BFR.format("_EXIT"),
        "NET_DEBT_EXIT": (
            "NET_DEBT_ENTRY - FCF_ANNUAL * HOLD_YEARS + WORKING_CAPITAL - WORKING_CAPITAL_ENTRY"
        ),
        **PONT,
    },
)
