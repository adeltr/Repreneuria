import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.coeur.bdd import ConfigurationManquante
from repreneuria.coeur.modeles.client import (
    Appel,
    ClientModele,
    ErreurModele,
    FormatReponse,
    TransportFactice,
    TransportHttp,
)
from repreneuria.coeur.modeles.tables import AppelModele, JournalAppels
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise


class Ville(BaseModel):
    nom: str
    habitants: int


BON = '{"nom": "Lyon", "habitants": 520000}'


def client(*reponses: str) -> tuple[ClientModele, TransportFactice, list[Appel]]:
    transport, appels = TransportFactice({"essai": list(reponses)}), list[Appel]()
    return ClientModele(transport, "factice", appels.append), transport, appels


def demander(c: ClientModele) -> Ville:
    return c.appel_type(Ville, "Extrais la ville.", "Lyon, 520 000 habitants", etape="essai")


@pytest.mark.parametrize("texte", [BON, f"```json\n{BON}\n```"])
def test_reponse_conforme(texte: str) -> None:
    c, _, appels = client(texte)
    assert demander(c) == Ville(nom="Lyon", habitants=520000)
    assert [(a.etape, a.reussi) for a in appels] == [("essai", True)]


def test_relance_en_expliquant_l_erreur() -> None:
    c, transport, appels = client("pas du json", '{"nom": "Lyon"}', BON)
    assert demander(c).nom == "Lyon"
    assert len(appels) == 3
    assert "habitants" in transport.recus[2][-1]["content"]


def test_echec_apres_deux_relances() -> None:
    c, _, appels = client("{}", "{}", "{}", BON)
    with pytest.raises(ErreurModele, match="après 2 relances"):
        demander(c)
    assert len(appels) == 3


def test_transport_http() -> None:
    recues: list[httpx.Request] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        recues.append(requete)
        corps = {
            "choices": [{"message": {"content": BON}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 5},
        }
        return httpx.Response(200, json=corps)

    faux = httpx.Client(transport=httpx.MockTransport(repondre))
    appels: list[Appel] = []
    transport = TransportHttp("http://local/v1/", "un-modele", "cle", faux)
    demander(ClientModele(transport, "un-modele", appels.append))
    assert str(recues[0].url) == "http://local/v1/chat/completions"
    assert recues[0].headers["Authorization"] == "Bearer cle"
    assert json.loads(recues[0].content)["model"] == "un-modele"
    assert (appels[0].jetons_entree, appels[0].jetons_sortie) == (12, 5)


@pytest.mark.parametrize(
    ("forme", "attendu"),
    [
        ("json_object", {"type": "json_object"}),
        ("json_schema", "json_schema"),
        ("json_object_schema", "schema"),
    ],
)
def test_le_serveur_recoit_le_schema(forme: FormatReponse, attendu: object) -> None:
    recus: list[dict[str, Any]] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        recus.append(json.loads(requete.content)["response_format"])
        return httpx.Response(200, json={"choices": [{"message": {"content": BON}}]})

    faux = httpx.Client(transport=httpx.MockTransport(repondre))
    demander(ClientModele(TransportHttp("http://l", "m", "", faux, forme), "m", lambda _: None))
    assert recus[0] == attendu or attendu in recus[0]


@pytest.mark.parametrize("reponse", [httpx.Response(500), httpx.Response(200, json={})])
def test_panne_du_modele_tracee(reponse: httpx.Response) -> None:
    faux = httpx.Client(transport=httpx.MockTransport(lambda _: reponse))
    appels: list[Appel] = []
    c = ClientModele(TransportHttp("http://local", "m", "", faux), "m", appels.append)
    with pytest.raises(ErreurModele):
        demander(c)
    assert [a.reussi for a in appels] == [False]


def test_configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in ("LLM_BASE_URL", "LLM_MODEL"):
        monkeypatch.delenv(nom, raising=False)
    with pytest.raises(ConfigurationManquante):
        ClientModele.depuis_environnement(lambda _: None)
    fichier = tmp_path / "r.json"
    fichier.write_text(json.dumps({"essai": [BON]}), "utf-8")
    monkeypatch.setenv("LLM_BASE_URL", f"factice://{fichier}")
    assert demander(ClientModele.depuis_environnement(lambda _: None)).nom == "Lyon"


def test_appel_enregistre_en_base(moteur: Engine) -> None:
    with Session(moteur) as session:
        entreprise = Entreprise(nom="E", secteur="saas")
        session.add(entreprise)
        session.flush()
        depot = Depot(session, entreprise.id)
        c = ClientModele(
            TransportFactice({"essai": [BON]}), "factice", JournalAppels(session, depot)
        )
        demander(c)
        assert [a.etape for a in depot.lister(AppelModele)] == ["essai"]
