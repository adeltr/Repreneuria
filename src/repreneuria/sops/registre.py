"""Versions des SOPs et des fiches d'une entreprise, et passage de `brouillon` à `validee`."""

from collections.abc import Sequence
from uuid import UUID

import yaml
from pydantic import ValidationError
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import JournalValidation, Outil, Role, Tache
from repreneuria.sops.schema import FicheAgent, Sop, ecrire_yaml, lire_fiche, lire_sop, slug
from repreneuria.sops.tables import FicheAgentVersion, SopVersion
from repreneuria.sops.validation import ReferencesSop, controler


class SopInvalide(ValueError):
    def __init__(self, problemes: Sequence[str]) -> None:
        self.problemes = tuple(problemes)
        super().__init__("SOP refusée :\n" + "\n".join(f"- {p}" for p in problemes))


def references(depot: Depot) -> ReferencesSop:
    """Seulement ce qui est validé : une SOP ne s'appuie pas sur une hypothèse."""
    return ReferencesSop(
        roles=frozenset(slug(r.intitule) for r in depot.lister(Role, ["valide"])),
        outils=frozenset(slug(o.nom) for o in depot.lister(Outil, ["valide"])),
        taches={slug(t.libelle): t.capture_confirmee for t in depot.lister(Tache, ["valide"])},
    )


def lire_strict(texte: str) -> Sop:
    """Erreurs de forme en messages lisibles."""
    try:
        return lire_sop(texte)
    except ValidationError as erreur:
        raise SopInvalide(
            [f"{'.'.join(map(str, e['loc'])) or 'SOP'} : {e['msg']}" for e in erreur.errors()]
        ) from erreur
    except (yaml.YAMLError, ValueError) as erreur:
        raise SopInvalide([f"Fichier illisible : {str(erreur).splitlines()[0]}"]) from erreur


class RegistreSops:
    def __init__(self, session: Session, depot: Depot) -> None:
        self._session = session
        self.depot = depot

    def dernieres(self) -> list[SopVersion]:
        """La dernière version de chaque SOP."""
        par_nom: dict[str, SopVersion] = {}
        for v in sorted(self.depot.lister(SopVersion), key=lambda x: (x.nom, x.version)):
            par_nom[v.nom] = v
        return list(par_nom.values())

    def obtenir(self, identifiant: UUID) -> SopVersion:
        return self.depot.obtenir(SopVersion, identifiant)

    def fiches(self) -> dict[str, FicheAgent]:
        par_nom: dict[str, FicheAgent] = {}
        for v in sorted(self.depot.lister(FicheAgentVersion), key=lambda x: (x.nom, x.version)):
            par_nom[v.nom] = lire_fiche(v.contenu)
        return par_nom

    def problemes(self, sop: Sop) -> list[str]:
        return controler(sop, references(self.depot), self.fiches())

    def deposer_fiche(self, fiche: FicheAgent, auteur: str) -> None:
        """Une fiche identique n'est pas redéposée : un agent sert plusieurs SOPs."""
        versions = [v for v in self.depot.lister(FicheAgentVersion) if v.nom == fiche.agent]
        contenu = ecrire_yaml(fiche)
        if versions and max(versions, key=lambda v: v.version).contenu == contenu:
            return
        self._session.add(
            FicheAgentVersion(
                entreprise_id=self.depot.entreprise_id,
                nom=fiche.agent,
                version=len(versions) + 1,
                contenu=contenu,
                auteur=auteur,
            )
        )
        self._session.flush()

    def deposer(self, sop: Sop, auteur: str, actuel: str | None = None) -> SopVersion:
        """Crée un brouillon, avec le numéro de version suivant."""
        if not auteur.strip():
            raise ValueError("Une version porte le nom de son auteur")
        versions = [v for v in self.depot.lister(SopVersion) if v.nom == sop.sop]
        numero = max((v.version for v in versions), default=0) + 1
        if actuel is None and versions:
            actuel = max(versions, key=lambda v: v.version).actuel
        version = SopVersion(
            entreprise_id=self.depot.entreprise_id,
            nom=sop.sop,
            version=numero,
            statut="brouillon",
            contenu=ecrire_yaml(sop.model_copy(update={"version": numero})),
            actuel=actuel,
            auteur=auteur.strip(),
        )
        self._session.add(version)
        self._session.flush()
        self._journaliser(version, "creer_version", auteur)
        return version

    def valider(self, version: SopVersion, auteur: str) -> None:
        """Refuse une SOP qui a un problème, ou une version dépassée. Retire la précédente."""
        if not auteur.strip():
            raise ValueError("Une décision humaine porte le nom de son auteur")
        if version not in self.dernieres():
            raise ValueError("Une version plus récente existe : valider celle-là")
        if version.statut != "brouillon":
            raise ValueError(f"Seul un brouillon se valide (statut : {version.statut})")
        if problemes := self.problemes(lire_strict(version.contenu)):
            raise SopInvalide(problemes)
        for autre in self.depot.lister(SopVersion):
            if autre.nom == version.nom and autre.statut in ("validee", "en_service"):
                autre.statut = "retiree"
        version.statut = "validee"
        self._journaliser(version, "valider", auteur)

    def _journaliser(self, version: SopVersion, action: str, auteur: str) -> None:
        self._session.add(
            JournalValidation(
                entreprise_id=self.depot.entreprise_id,
                entite="Sop",
                fait_id=version.id,
                action=action,
                auteur=auteur.strip(),
                detail=f"{version.nom}, version {version.version}",
            )
        )
        self._session.flush()
