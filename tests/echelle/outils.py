"""Un faux service d'identité qui signe de vrais jetons, et deux organisations rivales."""

import base64
import hmac
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlsplit
from uuid import UUID, uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.tables import Entreprise, Organisation
from repreneuria.echelle.app import Reglages, creer_application
from repreneuria.echelle.auth.oidc import ServiceIdentite
from repreneuria.echelle.screening import evaluer_au_canada

EMETTEUR = "https://identite.exemple/realms/essai"
ADRESSE = "http://localhost"
CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@dataclass
class FauxService:
    """Rend, pour chaque code, les revendications préparées par le test."""

    cle: Any = CLE
    kid: str = "k1"
    algorithme: str = "RS256"
    revendications: dict[str, dict[str, Any]] = field(default_factory=dict)
    nonces: dict[str, str] = field(default_factory=dict)

    def _hmac(self, contenu: dict[str, Any]) -> str:
        """À la main : PyJWT refuse de signer avec une clé publique."""
        entete = {"alg": "HS256", "typ": "JWT", "kid": self.kid}
        corps = f"{_b64(json.dumps(entete).encode())}.{_b64(json.dumps(contenu).encode())}"
        return f"{corps}.{_b64(hmac.digest(self.cle, corps.encode(), 'sha256'))}"

    def repondre(self, requete: httpx.Request) -> httpx.Response:
        chemin = requete.url.path
        if chemin.endswith("openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": EMETTEUR,
                    "authorization_endpoint": f"{EMETTEUR}/auth",
                    "token_endpoint": f"{EMETTEUR}/token",
                    "jwks_uri": f"{EMETTEUR}/certs",
                    "end_session_endpoint": f"{EMETTEUR}/logout",
                },
            )
        if chemin.endswith("/certs"):
            publique = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(CLE.public_key()))
            return httpx.Response(200, json={"keys": [{**publique, "kid": "k1", "use": "sig"}]})
        donnees = dict(parse_qsl(requete.content.decode()))
        code = donnees["code"]
        assert donnees["code_verifier"]
        if code not in self.revendications:
            return httpx.Response(400, json={"error": "invalid_grant"})
        maintenant = int(time.time())
        contenu = {
            "iss": EMETTEUR,
            "aud": "repreneuria",
            "iat": maintenant,
            "exp": maintenant + 60,
            "nonce": self.nonces.get(code, ""),
            "email_verified": True,
            **self.revendications[code],
        }
        if self.algorithme == "HS256":
            return httpx.Response(200, json={"id_token": self._hmac(contenu)})
        jeton = jwt.encode(contenu, self.cle, algorithm=self.algorithme, headers={"kid": self.kid})
        return httpx.Response(200, json={"id_token": jeton})


def _b64(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).rstrip(b"=").decode()


def service(faux: FauxService) -> ServiceIdentite:
    return ServiceIdentite(
        EMETTEUR,
        "repreneuria",
        "secret",
        f"{ADRESSE}/connexion/retour",
        http=httpx.Client(transport=httpx.MockTransport(faux.repondre)),
    )


def reglages(moteur: Engine, faux: FauxService, racines: tuple[Path, ...] = ()) -> Reglages:
    def evaluer(m: Engine, organisation: UUID, siren: str, valide_par: str | None) -> UUID:
        with Session(moteur) as s:
            e = Entreprise(nom=f"Cible {siren}", secteur="saas", organisation_id=organisation)
            s.add(e)
            s.commit()
            return e.id

    return Reglages(
        moteur,
        service(faux),
        ADRESSE,
        evaluer,
        evaluer_au_canada(Path("cache-inexistant")),
        racines=racines,
    )


def navigateur(r: Reglages) -> TestClient:
    return TestClient(
        creer_application(r),
        base_url=ADRESSE,
        headers={"origin": ADRESSE},
        follow_redirects=False,
    )


def connecter(page: TestClient, faux: FauxService, courriel: str, **autres: Any) -> httpx.Response:
    depart = page.get("/connexion/partir")
    parametres = parse_qs(urlsplit(depart.headers["location"]).query)
    assert parametres["code_challenge_method"] == ["S256"]
    code = str(uuid4())
    faux.nonces[code] = parametres["nonce"][0]
    faux.revendications[code] = {"sub": f"sujet-{courriel}", "email": courriel, **autres}
    return page.get("/connexion/retour", params={"code": code, "state": parametres["state"][0]})


def organisation(s: Session, nom: str, **limites: Any) -> UUID:
    o = Organisation(nom=f"{nom} {uuid4()}", **limites)
    s.add(o)
    s.flush()
    return o.id
