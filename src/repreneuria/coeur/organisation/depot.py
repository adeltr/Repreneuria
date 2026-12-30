"""Seul accès à l'ontologie d'une entreprise : toute requête est filtrée par `entreprise_id`."""

from collections.abc import Collection
from typing import Any
from uuid import UUID

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.tables import (
    Capacite,
    DansEntreprise,
    Entreprise,
    Fait,
    JournalValidation,
    Tache,
)
from repreneuria.coeur.organisation.valeurs import (
    Maturite,
    Statut,
    VoieCapture,
    source_valide,
)

# Modifiés par des actions dédiées et journalisées, jamais par `modifier`.
_RESERVES = {"id", "entreprise_id", "statut", "cree_le", "modifie_le"}
_CAPTURE = {"voie_capture", "capture_confirmee"}


class FaitIntrouvable(LookupError):
    """Le fait n'existe pas dans cette entreprise."""


class RegleOntologie(ValueError):
    """Une règle de provenance ou de validation n'est pas respectée."""


class Depot:
    def __init__(self, session: Session, entreprise_id: UUID) -> None:
        self._session = session
        self.entreprise_id = entreprise_id

    def entreprise(self) -> Entreprise:
        entreprise = self._session.get(Entreprise, self.entreprise_id)
        if entreprise is None:
            raise FaitIntrouvable(f"Entreprise inconnue : {self.entreprise_id}")
        return entreprise

    def lister[T: DansEntreprise](
        self, table: type[T], statuts: Collection[Statut] | None = None
    ) -> list[T]:
        requete = select(table).where(table.entreprise_id == self.entreprise_id)
        if statuts is not None:
            if not issubclass(table, Fait):
                raise TypeError(f"{table.__name__} n'a pas de statut")
            requete = requete.where(table.statut.in_(statuts))
        return list(self._session.scalars(requete.order_by(table.cree_le, table.id)))

    def obtenir[T: DansEntreprise](self, table: type[T], identifiant: UUID) -> T:
        requete = select(table).where(
            table.entreprise_id == self.entreprise_id, table.id == identifiant
        )
        ligne = self._session.scalars(requete).one_or_none()
        if ligne is None:
            raise FaitIntrouvable(f"{table.__name__} {identifiant} introuvable")
        return ligne

    def ajouter[T: Fait](self, fait: T) -> T:
        """Une saisie humaine peut naître validée ; tout autre fait naît `propose`."""
        if fait.entreprise_id not in (None, self.entreprise_id):
            raise RegleOntologie("Ce fait appartient à une autre entreprise")
        if not fait.source or not source_valide(fait.source):
            raise RegleOntologie(f"Source inconnue : {fait.source!r}")
        if fait.source == "saisie":
            fait.confiance = 1 if fait.confiance is None else fait.confiance
        elif (fait.statut or "propose") != "propose":
            raise RegleOntologie(f"Un fait de source {fait.source!r} naît `propose`")
        elif isinstance(fait, Tache) and fait.capture_confirmee:
            raise RegleOntologie("Seul un humain confirme une voie de capture")
        if isinstance(fait, Capacite):
            for maturite in (fait.maturite_actuelle, fait.maturite_cible):
                if maturite is not None:
                    Maturite.model_validate(maturite)
        fait.entreprise_id = self.entreprise_id
        self._session.add(fait)
        self._session.flush()
        return fait

    def valider(self, fait: Fait, auteur: str) -> None:
        self._changer_statut(fait, "valide", auteur)

    def rejeter(self, fait: Fait, auteur: str) -> None:
        self._changer_statut(fait, "rejete", auteur)

    def modifier(self, fait: Fait, auteur: str, **champs: Any) -> None:
        """Correction humaine : le fait devient une saisie validée."""
        self._controler(fait)
        colonnes = {c.key for c in inspect(type(fait)).column_attrs}
        reserves = _RESERVES | {"source", "confiance"}
        if isinstance(fait, Tache):
            reserves |= _CAPTURE
        interdits = set(champs) - (colonnes - reserves)
        if interdits:
            raise RegleOntologie(f"Champs non modifiables ici : {sorted(interdits)}")
        avant = {champ: getattr(fait, champ) for champ in champs}
        for champ, valeur in champs.items():
            setattr(fait, champ, valeur)
        fait.source, fait.confiance, fait.statut = "saisie", 1, "valide"
        self._journaliser(fait, "modifier", auteur, f"avant : {avant}")

    def confirmer_capture(self, tache: Tache, voie: VoieCapture, auteur: str) -> None:
        """Un humain dit comment le temps libéré devient du résultat."""
        self._controler(tache)
        tache.voie_capture, tache.capture_confirmee = voie, True
        self._journaliser(tache, "confirmer_capture", auteur, voie)

    def _changer_statut(self, fait: Fait, statut: Statut, auteur: str) -> None:
        self._controler(fait)
        fait.statut = statut
        self._journaliser(fait, statut, auteur)

    def _controler(self, fait: Fait) -> None:
        if fait.entreprise_id != self.entreprise_id:
            raise FaitIntrouvable("Ce fait appartient à une autre entreprise")

    def _journaliser(self, fait: Fait, action: str, auteur: str, detail: str | None = None) -> None:
        if not auteur.strip():
            raise RegleOntologie("Une décision humaine porte le nom de son auteur")
        self._session.add(
            JournalValidation(
                entreprise_id=self.entreprise_id,
                entite=type(fait).__name__,
                fait_id=fait.id,
                action=action,
                auteur=auteur.strip(),
                detail=detail,
            )
        )
        self._session.flush()
