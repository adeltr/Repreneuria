"""Connexion par un service d'identité OpenID Connect : code d'autorisation avec PKCE.

L'application ne voit jamais de mot de passe. L'annuaire d'une PME (Microsoft Entra ID, Google…)
se branche dans le service d'identité, pas ici.
"""

import base64
import hashlib
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from repreneuria.coeur.domaine.modeles import Modele

ALGORITHMES = ("RS256", "PS256", "ES256")  # jamais un algorithme à clé partagée, ni « none »
TOLERANCE_S = 30
CLES_VALABLES_S = 3600


class ConnexionRefusee(PermissionError):
    """Le service d'identité n'a pas prouvé qui se connecte."""


class Identite(Modele):
    emetteur: str
    sujet: str
    courriel: str | None
    courriel_verifie: bool
    nom: str | None


class Depart(Modele):
    adresse: str
    etat: str
    nonce: str
    verificateur: str


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


@dataclass
class ServiceIdentite:
    emetteur: str  # adresse publique, celle que porte le jeton
    client_id: str
    secret: str
    retour: str  # adresse de l'application où l'utilisateur revient
    interne: str | None = None  # même service, vu depuis le réseau des conteneurs
    http: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=10))
    horloge: Callable[[], float] = time.monotonic
    _config: dict[str, Any] | None = None
    _cles: tuple[float, list[dict[str, Any]]] | None = None

    def _lire(self, adresse: str) -> dict[str, Any]:
        try:
            reponse = self.http.get(adresse)
            reponse.raise_for_status()
            contenu: dict[str, Any] = reponse.json()
        except (httpx.HTTPError, ValueError) as erreur:
            raise ConnexionRefusee("Le service d'identité ne répond pas") from erreur
        return contenu

    def configuration(self) -> dict[str, Any]:
        if self._config is None:
            racine = (self.interne or self.emetteur).rstrip("/")
            config = self._lire(f"{racine}/.well-known/openid-configuration")
            if config.get("issuer") != self.emetteur:
                raise ConnexionRefusee("Le service d'identité annonce un autre émetteur")
            self._config = config
        return self._config

    def depart(self) -> Depart:
        verificateur = secrets.token_urlsafe(64)
        defi = base64.urlsafe_b64encode(hashlib.sha256(verificateur.encode()).digest())
        etat, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        parametres = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.retour,
            "scope": "openid email profile",
            "state": etat,
            "nonce": nonce,
            "code_challenge": defi.rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        adresse = f"{self.configuration()['authorization_endpoint']}?{urlencode(parametres)}"
        return Depart(adresse=adresse, etat=etat, nonce=nonce, verificateur=verificateur)

    def arrivee(self, code: str, nonce: str, verificateur: str) -> Identite:
        try:
            reponse = self.http.post(
                self.configuration()["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.retour,
                    "client_id": self.client_id,
                    "client_secret": self.secret,
                    "code_verifier": verificateur,
                },
            )
            reponse.raise_for_status()
            jeton = str(reponse.json()["id_token"])
        except (httpx.HTTPError, ValueError, KeyError) as erreur:
            raise ConnexionRefusee("Le service d'identité a refusé la connexion") from erreur
        return self._verifier(jeton, nonce)

    def _cle(self, kid: str | None, relire: bool = False) -> jwt.PyJWK:
        """Une clé inconnue fait relire la liste une fois : le service a pu en changer."""
        if relire or self._cles is None or self.horloge() - self._cles[0] > CLES_VALABLES_S:
            cles = self._lire(self.configuration()["jwks_uri"]).get("keys", [])
            self._cles = (self.horloge(), cles)
            relire = True
        for cle in self._cles[1]:
            if cle.get("kid") == kid and cle.get("use", "sig") == "sig":
                return jwt.PyJWK(cle)
        if not relire:
            return self._cle(kid, relire=True)
        raise ConnexionRefusee("Jeton signé par une clé inconnue")

    def _verifier(self, jeton: str, nonce: str) -> Identite:
        try:
            entete = jwt.get_unverified_header(jeton)
            contenu = jwt.decode(
                jeton,
                self._cle(entete.get("kid")),
                algorithms=list(ALGORITHMES),
                audience=self.client_id,
                issuer=self.emetteur,
                leeway=TOLERANCE_S,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as erreur:
            raise ConnexionRefusee("Jeton d'identité invalide") from erreur
        if not secrets.compare_digest(str(contenu.get("nonce", "")), nonce):
            raise ConnexionRefusee("Jeton d'identité déjà utilisé ou détourné")
        courriel = contenu.get("email")
        return Identite(
            emetteur=self.emetteur,
            sujet=str(contenu["sub"]),
            courriel=str(courriel).strip().lower() if courriel else None,
            courriel_verifie=contenu.get("email_verified") is True,
            nom=str(contenu["name"]) if contenu.get("name") else None,
        )

    def adresse_de_sortie(self, retour: str) -> str:
        """Ferme aussi la session du service d'identité, si elle le propose."""
        sortie = self.configuration().get("end_session_endpoint")
        if not sortie:
            return retour
        parametres = {"client_id": self.client_id, "post_logout_redirect_uri": retour}
        return f"{sortie}?{urlencode(parametres)}"
