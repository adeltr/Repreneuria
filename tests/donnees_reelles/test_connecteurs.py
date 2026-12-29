"""Les réponses reprennent le format réel des sources, avec des entreprises fictives."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.reel.cessions import lister_annonces
from repreneuria.donnees.reel.entreprises import SirenInvalide, lire_fiche, lister_pairs
from repreneuria.donnees.reel.metiers import charger_onet, taches_du_metier


def entreprise(siren: str) -> dict[str, Any]:
    return {
        "siren": siren,
        "nom_complet": f"EXEMPLE {siren} (EXEMPLE)",
        "nom_raison_sociale": f"EXEMPLE {siren}",
        "nombre_etablissements_ouverts": 3,
        "siege": {
            "departement": "69",
            "libelle_commune": "LYON",
            "latitude": "45.70",
            "longitude": "4.91",
        },
        "activite_principale": "46.69B",
        "date_creation": "1961-01-01",
        "etat_administratif": "A",
        "tranche_effectif_salarie": "22",
        "dirigeants": [
            {
                "nom": "DUPONT",
                "prenoms": "JEAN",
                "qualite": "Président",
                "type_dirigeant": "personne physique",
            },
            {"denomination": "HOLDING", "siren": "000000009", "qualite": "Directeur général"},
        ],
        "finances": {"2024": {"ca": 65_000_000, "resultat_net": 900_000}},
    }


class Banc:
    def __init__(self, cache: Path, repondre: Callable[[httpx.URL], Any]) -> None:
        self.urls: list[httpx.URL] = []

        def transport(requete: httpx.Request) -> httpx.Response:
            self.urls.append(requete.url)
            corps = repondre(requete.url)
            texte = corps if isinstance(corps, str) else json.dumps(corps)
            return httpx.Response(200, text=texte)

        self.client = ClientExterne(
            lire_registre(),
            cache,
            client=httpx.Client(transport=httpx.MockTransport(transport)),
            attendre=lambda _: None,
        )


def test_fiche_sans_nom_de_personne(tmp_path: Path) -> None:
    autres = [entreprise("000000002"), entreprise("000000001")]
    banc = Banc(tmp_path, lambda _: {"results": autres})
    fiche = lire_fiche(banc.client, "000 000 001")
    assert (fiche.siren, fiche.commune, fiche.latitude) == ("000000001", "LYON", 45.7)
    assert fiche.chiffres[0].chiffre_affaires == 65_000_000
    assert [(d.qualite, d.siren) for d in fiche.dirigeants] == [
        ("Président", None),
        ("Directeur général", "000000009"),
    ]
    assert "DUPONT" not in fiche.model_dump_json()


@pytest.mark.parametrize("siren", ["12345678", "1234567890", '000000001" or 1=1', "٠٠٠٠٠٠٠٠١"])
def test_siren_invalide(tmp_path: Path, siren: str) -> None:
    banc = Banc(tmp_path, lambda _: {})
    for appel in (lire_fiche, lister_annonces):
        with pytest.raises(SirenInvalide):
            appel(banc.client, siren)
    assert banc.urls == []


def test_entreprise_absente_ou_format_change(tmp_path: Path) -> None:
    with pytest.raises(ErreurSource, match="Aucune"):
        lire_fiche(Banc(tmp_path / "a", lambda _: {"results": []}).client, "000000001")
    with pytest.raises(ErreurSource, match="format"):
        brut = {"results": [{"siren": "000000001"}]}
        lire_fiche(Banc(tmp_path / "b", lambda _: brut).client, "000000001")


def test_adresse_masquee(tmp_path: Path) -> None:
    masquee = entreprise("000000001")
    masquee["siege"] = dict.fromkeys(masquee["siege"], "[PROTÉGÉ]")
    fiche = lire_fiche(Banc(tmp_path, lambda _: {"results": [masquee]}).client, "000000001")
    assert (fiche.departement, fiche.latitude) == (None, None)


def test_pairs_sur_plusieurs_pages(tmp_path: Path) -> None:
    pages = {"1": ["000000001", "000000002"], "2": ["000000002", "000000003"]}
    banc = Banc(
        tmp_path,
        lambda url: {
            "total_pages": 2,
            "total_results": 3,
            "results": [entreprise(s) for s in pages[url.params["page"]]],
        },
    )
    pairs = lister_pairs(banc.client, "46.69B", departement="69")
    assert [p.siren for p in pairs] == ["000000001", "000000002", "000000003"]
    assert banc.urls[0].params["tranche_effectif_salarie"] == "22,31"
    assert banc.urls[0].params["departement"] == "69"


def test_annonces(tmp_path: Path) -> None:
    toutes = [
        {
            "id": f"A{i}",
            "dateparution": "2025-01-02",
            "familleavis": "vente",
            "familleavis_lib": "Ventes et cessions",
            "commercant": "DUPONT JEAN",
        }
        for i in range(120)
    ]

    def repondre(url: httpx.URL) -> dict[str, Any]:
        debut = int(url.params["offset"])
        return {"total_count": 120, "results": toutes[debut : debut + int(url.params["limit"])]}

    banc = Banc(tmp_path, repondre)
    annonces = lister_annonces(banc.client, "000000001", ["vente"])
    assert len(annonces) == 120
    assert len(banc.urls) == 2
    assert 'familleavis in ("vente")' in banc.urls[0].params["where"]
    assert "DUPONT" not in annonces[0].model_dump_json()


ONET = (
    "O*NET-SOC Code,Title,Task ID,Task,Task Type,Date\n"
    '43-3031.00,Bookkeeping Clerks,1,"Check figures, postings.",Core,08/2023\n'
    "43-3031.00,Bookkeeping Clerks,2,Operate computers.,,08/2023\n"
)


def test_chargement_onet_rejouable(tmp_path: Path, moteur: Engine) -> None:
    banc = Banc(tmp_path, lambda _: ONET)
    with Session(moteur) as session:
        assert charger_onet(session, banc.client) == 2
        assert charger_onet(session, banc.client) == 2
        taches = taches_du_metier(session, "43-3031.00")
        assert [(t.libelle, t.type_tache) for t in taches] == [
            ("Check figures, postings.", "Core"),
            ("Operate computers.", None),
        ]
    assert len(banc.urls) == 1
    with pytest.raises(ErreurSource, match="colonne"), Session(moteur) as session:
        charger_onet(session, Banc(tmp_path / "b", lambda _: "a,b\n1,2\n").client)
