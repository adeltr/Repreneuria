"""Extension distribution entre professionnels. Contenu à relire par le porteur du projet."""

from repreneuria.coeur.vocabulaire.contrat import (
    ExtensionSecteur,
    MetaMetrique,
    ProcessusType,
    RoleType,
)

EXTENSION = ExtensionSecteur(
    metriques={
        # Entrées reliées au pont de valeur
        "REVENUE_GROWTH": MetaMetrique("percent"),
        "OPEX_GROWTH": MetaMetrique("percent"),
        "WORKING_CAPITAL_ENTRY": MetaMetrique("currency"),
        # Calculées
        "REVENUE_EXIT": MetaMetrique("currency"),
        "COGS_EXIT": MetaMetrique("currency"),
        "OPEX_EXIT": MetaMetrique("currency"),
        # Diagnostic, sans formule
        "SERVICE_LEVEL": MetaMetrique("percent"),
        "STOCK_TURN": MetaMetrique("ratio"),
        "QUOTE_WIN_RATE": MetaMetrique("percent"),
        "AVERAGE_ORDER_VALUE": MetaMetrique("currency"),
        "REPEAT_ORDER_SHARE": MetaMetrique("percent"),
    },
    categories_leviers=("QUOTE_CONVERSION", "ASSORTMENT", "SERVICE_QUALITY"),
    categories_causes=("SUPPLIER_DEPENDENCY",),
    # Catégories de niveau 1 du PCF ; le détail est chargé en E2.
    processus=(
        ProcessusType("3.0", "Commercialiser et vendre"),
        ProcessusType("4.0", "Acheter, stocker et livrer"),
        ProcessusType("6.0", "Servir le client"),
        ProcessusType("7.0", "Gérer les personnes"),
        ProcessusType("8.0", "Gérer les systèmes d'information"),
        ProcessusType("9.0", "Gérer les finances"),
    ),
    capacites=(
        "Tenir un prix compétitif sur un large catalogue",
        "Livrer complet et à l'heure",
        "Répondre vite à une demande de prix",
        "Garder les clients réguliers",
        "Obtenir de bonnes conditions d'achat",
        "Encaisser à l'échéance",
    ),
    # Codes à confronter aux référentiels chargés en E2.
    roles=(
        RoleType("Direction générale", "M1302", "11-1021.00"),
        RoleType("Direction commerciale", "D1406", "11-2022.00"),
        RoleType("Commercial itinérant", "D1407", "41-4012.00"),
        RoleType("Assistanat commercial", "D1401", "43-4051.00"),
        RoleType("Achats", "M1101", "13-1023.00"),
        RoleType("Préparation de commandes", "N1103", "53-7065.00"),
        RoleType("Direction administrative et financière", "M1205", "11-3031.00"),
        RoleType("Comptabilité", "M1203", "43-3031.00"),
    ),
    outils=("ERP", "CRM", "Logiciel de paie", "Messagerie", "Tableur"),
    sources_externes=("conjoncture", "tiers", "marches_publics"),
    reste_qualitatif=("Dépendance à un fournisseur ou à une marque", "Solidité des accords"),
)
