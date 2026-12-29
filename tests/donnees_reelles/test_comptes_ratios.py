"""Fichier Parquet et réponses au format réel, avec des entreprises fictives."""

import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.reel.comptes import lire_comptes
from repreneuria.donnees.reel.ratios import Ratios, comparer, lire_ratios

LIASSE = {"FL": 1000, "FC": 900, "FI": 100, "GF": 950, "FS": 700, "FT": -50, "FW": 100}
LIASSE |= {"FY": 140, "FZ": 60, "DL": 300, "BX": 160, "HN": 40}
Ligne = tuple[str, date, str, str, dict[str, int]]


def client(tmp_path: Path, transport: Any) -> ClientExterne:
    return ClientExterne(
        lire_registre(),
        tmp_path,
        client=httpx.Client(transport=httpx.MockTransport(transport)),
        attendre=lambda _: None,
    )


class Depot:
    """Serveur factice qui sert un fichier Parquet par plages d'octets."""

    def __init__(self, tmp_path: Path, lignes: list[Ligne]) -> None:
        colonnes = list(zip(*lignes, strict=True))
        table = pa.table(
            {
                "siren": pa.array(colonnes[0]),
                "date_cloture_exercice": pa.array(colonnes[1], pa.date32()),
                "type_bilan": pa.array(colonnes[2]),
                "confidentiality": pa.array(colonnes[3]),
                "liasse": pa.array(
                    [list(x.items()) for x in colonnes[4]], pa.map_(pa.string(), pa.int32())
                ),
            }
        )
        tampon = io.BytesIO()
        pq.write_table(table, tampon, row_group_size=3, write_statistics=False)
        self.contenu = tampon.getvalue()
        self.appels = 0
        self.client = client(tmp_path, self._repondre)

    def _repondre(self, requete: httpx.Request) -> httpx.Response:
        self.appels += 1
        plage = re.fullmatch(r"bytes=(\d+)-(\d+)", requete.headers["Range"])
        assert plage
        debut, fin = int(plage[1]), int(plage[2])
        entetes = {"Content-Range": f"bytes {debut}-{fin}/{len(self.contenu)}"}
        return httpx.Response(206, content=self.contenu[debut : fin + 1], headers=entetes)


def lignes(**liasse: int) -> list[Ligne]:
    """12 entreprises de 5 exercices : chacune chevauche plusieurs groupes de 3 lignes."""
    return [
        (f"{i:09d}", date(annee, 12, 31), "C", "Public", {**LIASSE, "DL": i, **liasse})
        for i in range(1, 13)
        for annee in range(2020, 2025)
    ]


@pytest.mark.parametrize("numero", [1, 4, 7, 12])
def test_trois_derniers_exercices(tmp_path: Path, numero: int) -> None:
    comptes = lire_comptes(Depot(tmp_path, lignes()).client, f"{numero:09d}")
    assert [c.cloture.year for c in comptes] == [2024, 2023, 2022]
    assert (comptes[0].montant("641"), comptes[0].montant("645")) == (140, 60)
    assert comptes[0].montant("10") == numero
    assert comptes[0].chiffre_affaires == 1000


def test_second_appel_sans_reseau(tmp_path: Path) -> None:
    depot = Depot(tmp_path, lignes())
    premiers = lire_comptes(depot.client, "000000005")
    appels = depot.appels
    assert lire_comptes(depot.client, "000000005") == premiers
    assert depot.appels == appels


def test_comptes_confidentiels_simplifies_ou_absents(tmp_path: Path) -> None:
    jour = date(2024, 12, 31)
    depot = Depot(
        tmp_path,
        [
            ("000000001", jour, "C", "Confidential", LIASSE),
            ("000000002", jour, "S", "Public", LIASSE),
            ("000000004", jour, "K", "Public", LIASSE),
        ],
    )
    for siren in ("000000001", "000000002", "000000003", "000000004", "999999999"):
        with pytest.raises(ErreurSource, match="Aucun compte"):
            lire_comptes(depot.client, siren)


def test_depot_sans_compte_de_resultat(tmp_path: Path) -> None:
    bilan_seul = {"DL": 300, "EE": 900}
    depot = Depot(
        tmp_path,
        [
            ("000000001", date(2024, 12, 31), "C", "Public", bilan_seul),
            ("000000001", date(2023, 12, 31), "C", "Public", LIASSE),
        ],
    )
    assert [c.cloture.year for c in lire_comptes(depot.client, "000000001")] == [2023]


def test_un_total_qui_ne_correspond_pas_est_refuse(tmp_path: Path) -> None:
    with pytest.raises(ErreurSource, match="GF vaut 2000"):
        lire_comptes(Depot(tmp_path, lignes(GF=2000)).client, "000000001")


def brut(siren: str, annee: int, ebe: float | None = 50) -> dict[str, Any]:
    return {
        "siren": siren,
        "date_cloture_exercice": f"{annee}-12-31",
        "chiffre_d_affaires": 1000,
        "marge_brute": 300,
        "ebe": ebe,
        "resultat_net": 20,
        "credit_clients_jours": 45.5,
        "credit_fournisseurs_jours": 40,
        "rotation_des_stocks_jours": 60,
        "autonomie_financiere": 35,
    }


def test_ratios_par_lots(tmp_path: Path) -> None:
    demandes: list[str] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        filtre = requete.url.params["where"]
        demandes.append(filtre)
        tous = [brut(s, a) for s in re.findall(r'"(\d{9})"', filtre) for a in range(2016, 2025)]
        debut = int(requete.url.params["offset"])
        page = tous[debut : debut + int(requete.url.params["limit"])]
        return httpx.Response(200, text=json.dumps({"total_count": len(tous), "results": page}))

    ratios = lire_ratios(client(tmp_path, repondre), [f"{i:09d}" for i in range(1, 26)])
    assert len(ratios) == 25 * 9
    assert len(demandes) == 3  # un lot de 20 sur deux pages, un lot de 5
    assert ratios[0].cloture.year == 2024
    assert 'confidentiality="Public"' in demandes[0]


def ratio(numero: int, annee: int, ebe: float | None) -> Ratios:
    b = brut(f"{numero:09d}", annee, ebe)
    noms = {"credit_clients_jours": "delai_clients_jours"}
    noms |= {"credit_fournisseurs_jours": "delai_fournisseurs_jours"}
    noms |= {"rotation_des_stocks_jours": "rotation_stocks_jours"}
    noms |= {"chiffre_d_affaires": "chiffre_affaires", "date_cloture_exercice": "cloture"}
    return Ratios.model_validate({noms.get(k, k): v for k, v in b.items()})


def test_distribution_des_pairs() -> None:
    ratios = [ratio(i, 2024, i * 10) for i in range(1, 6)]
    ratios += [ratio(1, 2023, 900), ratio(6, 2024, None), ratio(7, 2015, 900)]
    ebe = next(d for d in comparer(ratios, date(2022, 1, 1)) if d.indicateur == "Taux d'EBE")
    assert ebe.effectif == 5
    quartiles = (ebe.premier_quartile, ebe.mediane, ebe.troisieme_quartile)
    assert quartiles == pytest.approx((0.02, 0.03, 0.04))
    assert comparer(ratios[:3], date(2022, 1, 1)) == []
