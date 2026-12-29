"""Exports d'ERP et de CRM cohérents avec les comptes et les volumes du profil."""

import random
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

from repreneuria.donnees.synthetique.profil import Profil

FAMILLES = ("Fixation", "Outillage à main", "Électroportatif", "Protection", "Abrasifs", "Levage")
CANAUX = ("courriel", "téléphone", "commercial", "comptoir")
Tableau = tuple[list[str], list[list[Any]]]


def _nombre(valeur: float) -> str:
    return f"{valeur:.2f}".replace(".", ",")


def _jour(valeur: date) -> str:
    return valeur.strftime("%d/%m/%Y")


def _repartir(total: float, poids: Sequence[float]) -> list[float]:
    """Partage un montant au centime près : l'arrondi va sur la plus grosse ligne."""
    somme = sum(poids)
    parts = [round(total * p / somme, 2) for p in poids]
    parts[parts.index(max(parts))] += round(total - sum(parts), 2)
    return parts


def generer_ventes(
    profil: Profil, chiffre_affaires: float, stock: float, alea: random.Random
) -> tuple[dict[str, Tableau], dict[str, float]]:
    """Rend les tableaux à écrire, et les mesures que l'analyse devra retrouver."""
    v = profil.volumes
    debut = date(profil.exercice, 1, 1)
    ouvres = [
        jour
        for i in range((date(profil.exercice, 12, 31) - debut).days + 1)
        if (jour := debut + timedelta(days=i)).weekday() < 5
    ]
    clients = [f"C{i:04d}" for i in range(1, v.clients + 1)]
    premiers = profil.poids_premiers_clients
    queue = [alea.paretovariate(1.6) for _ in clients[len(premiers) :]]
    # Le plus gros des autres reste sous le troisième client.
    queue = [min(x, 25.0) for x in queue]
    reste = 1 - sum(premiers)
    parts = [*premiers, *(x / sum(queue) * reste for x in queue)]
    montants = dict(zip(clients, _repartir(chiffre_affaires, parts), strict=True))

    # Chaque client commande au moins une fois ; un gros client commande plus souvent.
    tirage = clients + alea.choices(clients, [p**0.7 for p in parts], k=v.commandes - v.clients)
    par_client: dict[str, int] = dict.fromkeys(clients, 0)
    for client in tirage:
        par_client[client] += 1
    ventes = []
    for client, nombre in par_client.items():
        poids = [alea.lognormvariate(0, 0.8) for _ in range(nombre)]
        for montant in _repartir(montants[client], poids):
            ventes.append((alea.choice(ouvres), client, montant))
    ventes.sort()

    commandes, factures, delais = [], [], []
    for i, (jour, client, montant) in enumerate(ventes, start=1):
        canal = alea.choices(CANAUX, [55, 20, 20, 5])[0]
        commandes.append([f"CD{i:06d}", client, _jour(jour), _nombre(montant), canal])
        delai = max(5, round(alea.gauss(profil.delai_reglement_moyen, 18)))
        delais.append((delai, montant))
        reglee = jour + timedelta(days=delai)
        factures.append(
            [
                f"FA{i:06d}",
                client,
                _jour(jour),
                _nombre(montant),
                _jour(jour + timedelta(days=45)),
                _jour(reglee) if reglee <= date(profil.exercice + 1, 2, 28) else "",
            ]
        )

    devis, reponses, gagnes = [], [], 0
    for i in range(1, v.devis + 1):
        demande = alea.choice(ouvres)
        attente = min(15, round(alea.expovariate(1 / profil.delai_reponse_devis_jours)))
        gagne = alea.random() < profil.taux_transformation
        gagnes += gagne
        reponses.append(attente)
        etat = "accepté" if gagne else alea.choice(("refusé", "sans réponse", "sans réponse"))
        client = alea.choices(clients, [p**0.5 for p in parts])[0]
        montant = alea.lognormvariate(7.2, 0.9)
        jours = (_jour(demande), _jour(demande + timedelta(days=attente)))
        devis.append([f"DV{i:06d}", client, *jours, _nombre(montant), etat])

    articles, stocks = [], []
    valeurs = _repartir(stock, [alea.lognormvariate(0, 1.2) for _ in range(v.articles)])
    for i, valeur in enumerate(valeurs, start=1):
        achat = round(alea.lognormvariate(2.5, 1), 2)
        vente = round(achat * alea.uniform(1.2, 1.7), 2)
        code = f"A{i:05d}"
        articles.append([code, alea.choice(FAMILLES), _nombre(achat), _nombre(vente)])
        stocks.append([code, max(1, round(valeur / achat)), _nombre(valeur)])

    def ouverture() -> str:
        return _jour(date(alea.randint(2008, profil.exercice), alea.randint(1, 12), 1))

    segments = ("industrie", "bâtiment", "collectivité", "maintenance")
    tableaux: dict[str, Tableau] = {
        "clients.csv": (
            ["Code client", "Ouvert le", "Segment", "Commercial"],
            [
                [c, ouverture(), alea.choice(segments), f"V{alea.randint(1, 16):02d}"]
                for c in clients
            ],
        ),
        "fournisseurs.csv": (
            ["Code fournisseur", "Ouvert le"],
            [[f"F{i:03d}", ouverture()] for i in range(1, v.fournisseurs + 1)],
        ),
        "articles.csv": (["Référence", "Famille", "PA", "PV"], articles),
        "stocks.csv": (["Référence", "Qté", "Valeur"], stocks),
        "commandes.csv": (["N° commande", "Client", "Date", "Montant HT", "Canal"], commandes),
        "factures.csv": (
            ["N° facture", "Client", "Date", "Montant HT", "Échéance", "Réglée le"],
            factures,
        ),
        "devis.csv": (["N° devis", "Client", "Demandé le", "Émis le", "Montant", "État"], devis),
    }
    total = sum(m for _, m in delais)
    mesures = {
        "part_trois_premiers_clients": sum(sorted(montants.values())[-3:]) / chiffre_affaires,
        "delai_moyen_reglement_jours": sum(d * m for d, m in delais) / total,
        "delai_moyen_reponse_devis_jours": sum(reponses) / len(reponses),
        "taux_transformation_devis": gagnes / v.devis,
        "commandes_an": v.commandes,
        "devis_an": v.devis,
    }
    return tableaux, {k: round(x, 4) for k, x in mesures.items()}
