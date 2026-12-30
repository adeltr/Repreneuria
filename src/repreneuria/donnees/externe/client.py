"""Seul point de sortie vers les sources externes."""

import hashlib
import io
import json
import os
import re
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from repreneuria.donnees.externe.registre import Registre, Source, SourceRefusee

ESSAIS = 4
VARIABLE_ACADEMIQUE = "PROJET_ACADEMIQUE"
TAILLE_MAXIMALE = 1_000_000_000  # octets d'un fichier téléchargé
_PERSONNEL = re.compile(r"\bP-\d+\b|[^\s@]+@[^\s@]+\.[^\s@]+")


def _a_jour(fichier: Path, age_max_jours: int | None) -> bool:
    if not fichier.exists():
        return False
    return age_max_jours is None or time.time() - fichier.stat().st_mtime < age_max_jours * 86400


class ErreurSource(RuntimeError):
    """La source a répondu par une erreur, ou n'a pas répondu."""


class ClientExterne:
    """Contrôle le registre, limite le débit, met en cache et journalise.

    `confidentiel` vaut pour une cible en négociation : interroger une source révèle notre
    intérêt, donc seules les sources officielles sont admises.

    `academique` ouvre les sources dont la licence interdit un usage commercial. Sans valeur, il
    suit `PROJET_ACADEMIQUE=oui`. À retirer le jour où l'outil est vendu.
    """

    def __init__(
        self,
        registre: Registre,
        cache: Path,
        *,
        confidentiel: bool = False,
        academique: bool | None = None,
        client: httpx.Client | None = None,
        attendre: Callable[[float], None] = time.sleep,
        horloge: Callable[[], float] = time.monotonic,
    ) -> None:
        self._registre = registre
        self._cache = cache
        self._confidentiel = confidentiel
        self._academique = (
            os.environ.get(VARIABLE_ACADEMIQUE, "").strip().lower() == "oui"
            if academique is None
            else academique
        )
        self._client = client or httpx.Client(timeout=30)
        self._attendre = attendre
        self._horloge = horloge
        self._dernier_appel: dict[str, float] = {}

    def lire_json(
        self,
        source_id: str,
        url: str,
        parametres: Mapping[str, str | int] | None = None,
        *,
        objet: str,
        entetes: Mapping[str, str] | None = None,
        age_max_jours: int | None = None,
    ) -> Any:
        """`objet` dit pourquoi on appelle. `entetes` n'entre ni au cache ni au journal.

        `age_max_jours` : au-delà, le cache est relu à la source. Sans valeur, il ne périme pas.
        """
        return self._lire(
            source_id, url, parametres, objet, entetes, "json", json.loads, age_max_jours
        )

    def telecharger(
        self, source_id: str, url: str, *, objet: str, age_max_jours: int | None = None
    ) -> Path:
        """Garde un gros fichier en cache et rend son chemin. Écrit au fil de l'eau."""
        adresse = httpx.URL(url)
        source = self._controler(source_id, adresse)
        fichier = self._cache / source.id / hashlib.sha256(url.encode()).hexdigest()
        if _a_jour(fichier, age_max_jours):
            self._journaliser(source, objet, "cache")
            return fichier
        fichier.parent.mkdir(parents=True, exist_ok=True)
        provisoire = fichier.with_suffix(".partiel")
        self._respecter_le_debit(source)
        try:
            with self._client.stream("GET", adresse, follow_redirects=False) as reponse:
                # Une redirection reste possible vers un autre hôte inscrit pour cette source.
                suivante = reponse.next_request
                if suivante is not None:
                    self._controler(source_id, suivante.url)
                    with self._client.stream("GET", suivante.url) as finale:
                        self._ecrire(source, finale, provisoire)
                else:
                    self._ecrire(source, reponse, provisoire)
        except httpx.HTTPError as erreur:
            self._journaliser(source, objet, type(erreur).__name__)
            raise ErreurSource(f"{source.id} injoignable") from erreur
        self._journaliser(source, objet, "200")
        provisoire.replace(fichier)
        return fichier

    @staticmethod
    def _ecrire(source: Source, reponse: httpx.Response, fichier: Path) -> None:
        if reponse.status_code != 200:
            raise ErreurSource(f"{source.id} a répondu {reponse.status_code}")
        taille = 0
        with fichier.open("wb") as sortie:
            for morceau in reponse.iter_bytes():
                taille += len(morceau)
                if taille > TAILLE_MAXIMALE:
                    raise ErreurSource(f"{source.id} : fichier trop gros")
                sortie.write(morceau)

    def lire_texte(self, source_id: str, url: str, *, objet: str) -> str:
        """Pour un référentiel téléchargé en entier."""
        return self._lire(source_id, url, None, objet, None, "txt", str)

    def ouvrir_fichier(self, source_id: str, url: str, *, objet: str) -> "FichierDistant":
        """Ouvre un gros fichier sans le télécharger : seuls les morceaux lus transitent."""
        adresse = httpx.URL(url)
        source = self._controler(source_id, adresse)
        self._journaliser(source, objet, "ouverture")
        return FichierDistant(
            lambda debut, fin: self._lire_morceau(source, adresse, debut, fin, objet)
        )

    def _lire_morceau(
        self, source: Source, url: httpx.URL, debut: int, fin: int, objet: str
    ) -> tuple[bytes, int]:
        """Octets `debut` à `fin` inclus, et taille totale du fichier."""
        cle = hashlib.sha256(f"{url}#{debut}-{fin}".encode()).hexdigest()
        fichier = self._cache / source.id / f"{cle}.bin"
        if fichier.exists():
            taille, contenu = fichier.read_bytes().split(b"\n", 1)
            return contenu, int(taille)
        reponse = self._appeler(
            source, url, {"Range": f"bytes={debut}-{fin}"}, objet, attendu=206, journal=False
        )
        taille = reponse.headers.get("Content-Range", "").rpartition("/")[2].encode()
        if not taille.isdigit() or len(reponse.content) != fin - debut + 1:
            raise ErreurSource(f"{source.id} : lecture partielle incorrecte")
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_bytes(taille + b"\n" + reponse.content)
        return reponse.content, int(taille)

    def _lire[T](
        self,
        source_id: str,
        url: str,
        parametres: Mapping[str, str | int] | None,
        objet: str,
        entetes: Mapping[str, str] | None,
        extension: str,
        decoder: Callable[[str], T],
        age_max_jours: int | None = None,
    ) -> T:
        requete = httpx.URL(url)
        if parametres:
            requete = requete.copy_merge_params(dict(parametres))
        source = self._controler(source_id, requete)
        empreinte = hashlib.sha256(str(requete).encode()).hexdigest()
        fichier = self._cache / source.id / f"{empreinte}.{extension}"
        if _a_jour(fichier, age_max_jours):
            self._journaliser(source, objet, "cache")
            return decoder(fichier.read_text("utf-8"))
        reponse = self._appeler(source, requete, dict(entetes or {}), objet)
        try:
            donnees = decoder(reponse.text)
        except ValueError as erreur:
            raise ErreurSource(f"{source.id} : réponse illisible") from erreur
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(reponse.text, "utf-8")
        return donnees

    def _controler(self, source_id: str, url: httpx.URL) -> Source:
        source = self._registre.get(source_id)
        if source is None:
            raise SourceRefusee(f"Source absente du registre : {source_id}")
        if source.statut == "academique" and not self._academique:
            raise SourceRefusee(
                f"{source_id} : sa licence interdit un usage commercial. "
                f"Réservée à un projet académique ({VARIABLE_ACADEMIQUE}=oui)"
            )
        if source.statut not in ("admise", "academique"):
            raise SourceRefusee(f"Source non admise : {source_id} ({source.statut})")
        if url.scheme != "https" or url.host not in source.hotes or url.userinfo:
            raise SourceRefusee(f"Adresse hors du registre pour {source_id} : {url.host}")
        if self._confidentiel and not source.officielle:
            raise SourceRefusee(f"Cible en négociation : {source_id} n'est pas officielle")
        if any(_PERSONNEL.search(f"{c} {v}") for c, v in url.params.multi_items()):
            raise SourceRefusee(f"Donnée personnelle dans l'appel à {source_id}")
        return source

    def _appeler(
        self,
        source: Source,
        url: httpx.URL,
        entetes: dict[str, str],
        objet: str,
        attendu: int = 200,
        journal: bool = True,
    ) -> httpx.Response:
        for essai in range(ESSAIS):
            self._respecter_le_debit(source)
            try:
                # Pas de redirection suivie : elle sortirait du registre.
                reponse = self._client.get(url, headers=entetes, follow_redirects=False)
            except httpx.HTTPError as erreur:
                self._journaliser(source, objet, type(erreur).__name__)
                raise ErreurSource(f"{source.id} injoignable") from erreur
            if journal or reponse.status_code != attendu:
                self._journaliser(source, objet, str(reponse.status_code))
            if reponse.status_code in (429, 503) and essai < ESSAIS - 1:
                demande = reponse.headers.get("Retry-After", "")
                self._attendre(min(float(demande), 60) if demande.isdigit() else 2.0**essai)
                continue
            if reponse.status_code != attendu:
                break
            return reponse
        raise ErreurSource(f"{source.id} a répondu {reponse.status_code}")

    def _respecter_le_debit(self, source: Source) -> None:
        intervalle = 1 / (source.conditions.appels_par_seconde or 1)
        dernier = self._dernier_appel.get(source.id)
        if dernier is not None and (reste := dernier + intervalle - self._horloge()) > 0:
            self._attendre(reste)
        self._dernier_appel[source.id] = self._horloge()

    def _journaliser(self, source: Source, objet: str, resultat: str) -> None:
        self._cache.mkdir(parents=True, exist_ok=True)
        ligne = {
            "date": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": source.id,
            "objet": objet,
            "resultat": resultat,
        }
        with (self._cache / "journal.jsonl").open("a", encoding="utf-8") as journal:
            journal.write(json.dumps(ligne, ensure_ascii=False) + "\n")


class FichierDistant(io.RawIOBase):
    """Fichier en lecture seule dont chaque `read` ne demande que les octets voulus."""

    def __init__(self, lire: Callable[[int, int], tuple[bytes, int]]) -> None:
        self._lire = lire
        self._position = 0
        _, self._taille = lire(0, 0)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._position

    def seek(self, decalage: int, origine: int = io.SEEK_SET) -> int:
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._position, io.SEEK_END: self._taille}
        self._position = max(0, base[origine] + decalage)
        return self._position

    def read(self, nombre: int | None = -1) -> bytes:
        reste = max(0, self._taille - self._position)
        voulu = reste if nombre is None or nombre < 0 else min(nombre, reste)
        if not voulu:
            return b""
        contenu, _ = self._lire(self._position, self._position + voulu - 1)
        self._position += voulu
        return contenu
