import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from pydantic import ValidationError
from typer.testing import CliRunner

from repreneuria.cli import app
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.registre import SourceRefusee, lire_registre

ADMISE: dict[str, Any] = {
    "id": "essai",
    "nom": "Source d'essai",
    "editeur": "État",
    "officielle": True,
    "hotes": ["api.exemple.fr"],
    "url_documentation": "https://api.exemple.fr/docs",
    "usage": ["tiers"],
    "authentification": "aucune",
    "conditions": {"usage_commercial": "oui", "licence": "Etalab 2.0", "appels_par_seconde": 2},
    "donnees_envoyees": "SIREN",
    "donnees_personnelles": False,
    "essai_reussi": True,
    "verifiee_le": "2026-12-29",
    "statut": "admise",
    "repli": "aucun",
}
URL = "https://api.exemple.fr/entreprise"
Reponse = Callable[[httpx.Request], httpx.Response]


class Banc:
    def __init__(
        self, cache: Path, *reponses: httpx.Response, confidentiel: bool = False, **source: Any
    ) -> None:
        self.appels: list[httpx.Request] = []
        self.attentes: list[float] = []
        file = list(reponses) or [httpx.Response(200, json={"ok": 1})]

        def repondre(requete: httpx.Request) -> httpx.Response:
            self.appels.append(requete)
            return file.pop(0) if len(file) > 1 else file[0]

        self.client = ClientExterne(
            lire_registre(yaml.safe_dump([{**ADMISE, **source}])),
            cache,
            confidentiel=confidentiel,
            client=httpx.Client(transport=httpx.MockTransport(repondre)),
            attendre=self.attentes.append,
            horloge=lambda: 100.0,
        )

    def lire(self, url: str = URL, source: str = "essai", **parametres: str | int) -> Any:
        return self.client.lire_json(source, url, parametres, objet="fiche")


def test_le_registre_livre_est_valide() -> None:
    registre = lire_registre()
    assert len(registre) >= 14
    for source in registre.values():
        assert source.statut != "admise" or not source.points_manquants()


@pytest.mark.parametrize(
    "champs",
    [
        {"verifiee_le": None},
        {"essai_reussi": False},
        {"donnees_personnelles": True},
        {"conditions": {**ADMISE["conditions"], "usage_commercial": "a_verifier"}},
        {"conditions": {**ADMISE["conditions"], "appels_par_seconde": None}},
        {"officielle": False},
        {"statut": "refusee"},
    ],
)
def test_admission_refusee_tant_qu_un_point_manque(champs: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        lire_registre(yaml.safe_dump([{**ADMISE, **champs}]))


def test_refuse_toute_adresse_hors_registre(tmp_path: Path) -> None:
    banc = Banc(tmp_path)
    for url in (
        "https://ailleurs.fr/x",
        "http://api.exemple.fr/x",
        "https://api.exemple.fr.pirate.com/x",
        "https://api.exemple.fr@pirate.com/x",
    ):
        with pytest.raises(SourceRefusee):
            banc.lire(url)
    with pytest.raises(SourceRefusee, match="absente"):
        banc.lire(source="inconnue")
    assert banc.appels == []


def test_refuse_une_source_candidate(tmp_path: Path) -> None:
    with pytest.raises(SourceRefusee, match="candidate"):
        Banc(tmp_path, statut="candidate").lire()


def test_mode_confidentiel(tmp_path: Path) -> None:
    tiers = {"officielle": False, "repli": "INSEE"}
    assert Banc(tmp_path / "a", **tiers).lire()
    with pytest.raises(SourceRefusee, match="négociation"):
        Banc(tmp_path / "b", confidentiel=True, **tiers).lire()


@pytest.mark.parametrize("valeur", ["P-12", "jean@exemple.fr"])
def test_aucune_donnee_personnelle_ne_part(tmp_path: Path, valeur: str) -> None:
    banc = Banc(tmp_path)
    with pytest.raises(SourceRefusee, match="personnelle"):
        banc.lire(q=valeur)
    with pytest.raises(SourceRefusee, match="personnelle"):
        banc.lire(f"{URL}?q={valeur}")
    assert banc.appels == []


def test_un_second_appel_vient_du_cache(tmp_path: Path) -> None:
    banc = Banc(tmp_path)
    assert banc.lire(siren="1") == banc.lire(siren="1") == {"ok": 1}
    banc.lire(siren="2")
    assert len(banc.appels) == 2
    assert banc.attentes == [0.5]  # 2 appels par seconde
    lignes = (tmp_path / "journal.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(x)["resultat"] for x in lignes] == ["200", "cache", "200"]


def test_attente_progressive_en_cas_de_refus(tmp_path: Path) -> None:
    refus = httpx.Response(429)
    banc = Banc(
        tmp_path,
        refus,
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(200, json=[]),
    )
    assert banc.lire() == []
    assert [a for a in banc.attentes if a != 0.5] == [1, 7]
    with pytest.raises(ErreurSource, match="429"):
        Banc(tmp_path / "b", refus).lire()


@pytest.mark.parametrize(
    "reponse",
    [
        httpx.Response(302, headers={"Location": "https://ailleurs.fr"}),
        httpx.Response(404),
        httpx.Response(200, text="<html>"),
    ],
)
def test_reponse_inutilisable_jamais_en_cache(tmp_path: Path, reponse: httpx.Response) -> None:
    banc = Banc(tmp_path, reponse)
    with pytest.raises(ErreurSource):
        banc.lire()
    assert len(banc.appels) == 1
    assert not list(tmp_path.rglob("*.json"))


def test_commande_sources() -> None:
    sortie = CliRunner().invoke(app, ["externe", "sources"])
    assert sortie.exit_code == 0
    assert "bodacc" in sortie.output
