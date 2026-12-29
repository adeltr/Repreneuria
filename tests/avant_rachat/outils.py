"""Entreprise inventée, aux montants ronds pour les calculs à la main."""

from datetime import date

from repreneuria.donnees.reel.comptes import ComptesAnnuels, LigneDeCompte

MONTANTS = {
    "707": 900_000,
    "706": 100_000,
    "607": 580_000,
    "6037": 20_000,
    "61": 120_000,
    "63": 10_000,
    "641": 120_000,
    "645": 50_000,
    "6811": 15_000,
    "77": 3_000,
    "67": 8_000,
    "12": 40_000,
    "10": 300_000,
    "164": 90_000,
    "168": 10_000,
    "512": 60_000,
    "37": 60_000,
    "411": 100_000,
    "401": 50_000,
}


def comptes(annee: int = 2024, **remplacements: float) -> ComptesAnnuels:
    """`n641=…` remplace le compte 641."""
    montants = MONTANTS | {c.removeprefix("n"): v for c, v in remplacements.items()}
    return ComptesAnnuels(
        siren="000000001",
        cloture=date(annee, 12, 31),
        chiffre_affaires=montants["707"] + montants["706"],
        lignes=tuple(
            LigneDeCompte(numero_pcg=n, libelle=n, montant=m) for n, m in montants.items()
        ),
    )


TROIS_ANS = [comptes(2024), comptes(2023, n707=850_000), comptes(2022, n707=800_000)]
