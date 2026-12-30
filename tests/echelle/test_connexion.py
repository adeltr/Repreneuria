"""Connexion : jetons falsifiés, comptes non invités, sessions."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from repreneuria.avant_rachat import intelligence
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.donnees.externe.client import ErreurSource
from repreneuria.echelle.tables import SessionWeb
from tests.echelle.outils import CLE, FauxService, connecter, navigateur, organisation, reglages


@pytest.fixture
def banc(moteur: Engine) -> tuple[Any, FauxService, Any, str]:
    faux = FauxService()
    r = reglages(moteur, faux)
    courriel = f"ana-{uuid4()}@exemple.fr"
    with Session(moteur) as s:
        o = organisation(s, "Fonds")
        s.commit()
    r.comptes.inviter(o, courriel.upper(), "Ana", "proprietaire")
    return navigateur(r), faux, r, courriel


def test_parcours_complet(banc: tuple[Any, FauxService, Any, str]) -> None:
    page, faux, _, courriel = banc
    assert page.get("/entreprises").headers["location"] == "/connexion"
    arrivee = connecter(page, faux, courriel)
    assert arrivee.headers["location"] == "/entreprises"
    temoin = arrivee.headers["set-cookie"].lower()
    assert "httponly" in temoin
    assert "samesite=lax" in temoin
    assert "Ana" in page.get("/entreprises").text
    sortie = page.post("/deconnexion", data={})
    assert "logout" in sortie.text
    assert page.get("/entreprises").status_code == 303


@pytest.mark.parametrize(
    "revendications",
    [
        {"email_verified": False},
        {"email_verified": "true"},
        {"email": "inconnu@exemple.fr"},
        {"aud": "autre-application"},
        {"iss": "https://pirate.exemple"},
        {"exp": 1},
        {"nonce": "rejoue"},
    ],
)
def test_jetons_refuses(
    banc: tuple[Any, FauxService, Any, str], revendications: dict[str, Any]
) -> None:
    page, faux, _, courriel = banc
    assert connecter(page, faux, courriel, **revendications).status_code == 403
    assert page.get("/entreprises").status_code == 303


def _autre_cle(faux: FauxService) -> None:
    faux.cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _cle_inconnue(faux: FauxService) -> None:
    faux.kid = "k2"


def _sans_signature(faux: FauxService) -> None:
    faux.cle, faux.algorithme = None, "none"


@pytest.mark.parametrize("attaque", [_autre_cle, _cle_inconnue, _sans_signature])
def test_signatures_refusees(
    banc: tuple[Any, FauxService, Any, str], attaque: Callable[[FauxService], None]
) -> None:
    page, faux, _, courriel = banc
    attaque(faux)
    assert connecter(page, faux, courriel).status_code == 403


def test_cle_publique_utilisee_comme_secret(banc: tuple[Any, FauxService, Any, str]) -> None:
    """Confusion d'algorithme : la clé publique, connue de tous, ne signe rien."""
    page, faux, _, courriel = banc
    publique = CLE.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    faux.cle, faux.algorithme = publique, "HS256"
    assert connecter(page, faux, courriel).status_code == 403


def test_retour_vole_ou_rejoue(banc: tuple[Any, FauxService, Any, str], moteur: Engine) -> None:
    page, faux, r, courriel = banc
    connecter(page, faux, courriel)
    code = next(iter(faux.revendications))
    victime = navigateur(r)
    # Un lien de retour envoyé à quelqu'un d'autre n'ouvre rien dans son navigateur.
    assert victime.get("/connexion/retour", params={"code": code, "state": "x"}).status_code == 403


def test_session_expiree_puis_compte_retire(
    banc: tuple[Any, FauxService, Any, str], moteur: Engine
) -> None:
    page, faux, r, courriel = banc
    connecter(page, faux, courriel)
    reel = r.comptes.maintenant
    for heures, statut in ((0, 200), (2, 303)):
        r.comptes.maintenant = lambda h=heures: datetime.now(UTC) + timedelta(hours=h)
        assert page.get("/entreprises").status_code == statut
    r.comptes.maintenant = reel
    connecter(page, faux, courriel)
    with Session(moteur) as s:
        s.execute(text("UPDATE utilisateur SET actif = false WHERE courriel = :c"), {"c": courriel})
        s.commit()
    assert page.get("/entreprises").status_code == 303


def test_une_session_active_finit_quand_meme(banc: tuple[Any, FauxService, Any, str]) -> None:
    page, faux, r, courriel = banc
    connecter(page, faux, courriel)
    for minutes in range(50, 13 * 60, 50):
        r.comptes.maintenant = lambda m=minutes: datetime.now(UTC) + timedelta(minutes=m)
        encore = page.get("/entreprises").status_code == 200
        assert encore == (minutes < 12 * 60), minutes


def test_le_jeton_n_est_pas_en_base(
    banc: tuple[Any, FauxService, Any, str], moteur: Engine
) -> None:
    page, faux, _, courriel = banc
    connecter(page, faux, courriel)
    jeton = page.cookies["session"]
    with Session(moteur) as s:
        assert jeton not in set(s.scalars(select(SessionWeb.empreinte)))


def test_requete_d_un_autre_site(banc: tuple[Any, FauxService, Any, str]) -> None:
    page, faux, _, courriel = banc
    connecter(page, faux, courriel)
    for entetes in ({"origin": "https://pirate.exemple"}, {"origin": "null"}):
        assert page.post("/screening", data={"siren": "1"}, headers=entetes).status_code == 403


def test_cible_canadienne_depuis_le_web(
    banc: Any, moteur: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Leviers relus d'abord, dollars partout, et la cible rangée comme canadienne."""

    def panne(*_: Any, **__: Any) -> Any:
        raise ErreurSource("source coupée pour le test")

    monkeypatch.setattr(intelligence.contrats, "lire_contrats", panne)
    monkeypatch.setattr(intelligence.canadienne, "activite", panne)
    monkeypatch.setattr(intelligence.canadienne, "taux_directeur", panne)
    page, faux, _, courriel = banc
    connecter(page, faux, courriel)
    exemple = Path(__file__).parents[2] / "donnees_test/canada/comptes-exemple.csv"
    champs = {
        "marche": "canada",
        "nom": "Outils <b>Fictifs</b>",
        "scian": "418",
        "province": "QC",
        "comptes": exemple.read_text("utf-8"),
    }
    assert "Évaluer une cible au Canada" in page.get("/entreprises").text
    avant = page.post("/screening", data=champs)
    assert avant.status_code == 200
    assert "k$ CA" in avant.text
    assert "<b>Fictifs" not in avant.text
    with Session(moteur) as s:
        assert not s.scalars(select(Entreprise).where(Entreprise.nom == champs["nom"])).first()
    assert page.post("/screening", data={**champs, "leviers": "valides"}).status_code == 303
    rapport = page.get("/rapports").text
    assert "Marché canadien" in rapport
    assert "€" not in rapport
    with Session(moteur) as s:
        e = s.scalars(select(Entreprise).where(Entreprise.nom == champs["nom"])).one()
        assert (e.marche, e.siren) == ("canada", None)
    faux_comptes = page.post("/screening", data={**champs, "comptes": "Poste;2025\nVentes;1"})
    assert faux_comptes.status_code == 400
