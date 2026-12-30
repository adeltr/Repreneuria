"""Écrit les SOPs prioritaires d'une entreprise : base, puis fichiers YAML."""

from pathlib import Path

import yaml

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga.dossier import Atelier
from repreneuria.design_orga.scoring import sops_candidates
from repreneuria.sops.actuel import ProcessusActuel, reconstituer
from repreneuria.sops.bibliotheque import parametres_sop
from repreneuria.sops.cible import SopEcrite, ecrire_sop
from repreneuria.sops.registre import RegistreSops, SopInvalide
from repreneuria.sops.schema import ecrire_yaml

AUTEUR = "écriture automatique"


class Production(Modele):
    actuel: ProcessusActuel
    ecrite: SopEcrite


def actuel_en_yaml(actuel: ProcessusActuel) -> str:
    contenu = actuel.model_dump(mode="json", exclude_defaults=False)
    contenu["etapes"] = [
        {k: v for k, v in e.items() if v not in (None, [], ())} for e in contenu["etapes"]
    ]
    return yaml.safe_dump(contenu, allow_unicode=True, sort_keys=False, width=96)


def produire(
    atelier: Atelier,
    client: ClientModele | None,
    sortie: Path,
    nombre: int | None = None,
    processus: str | None = None,
) -> list[Production]:
    """Les SOPs les mieux classées, en brouillon. Pas davantage avant d'en avoir exécuté une."""
    p = parametres_sop()
    vue, lignes = atelier.lignes_de_taches()
    registre = RegistreSops(atelier.session, atelier.depot)
    candidates = [s for s in sops_candidates(lignes) if s.valeur["central"] > 0]
    if not candidates:
        raise ValueError(
            "Aucune SOP candidate n'a de valeur : confirmer d'abord des voies de capture"
        )
    choisies = candidates[: nombre or p.priorites]
    if processus is not None:
        choisies = [s for s in candidates if s.processus == processus]
        if not choisies:
            raise LookupError(f"Aucune SOP candidate pour « {processus} »")
    productions = []
    for candidate in choisies:
        siennes = [x for x in lignes if x.processus == candidate.processus]
        actuel = reconstituer(candidate.processus, siennes, vue, p)
        ecrite = ecrire_sop(
            actuel,
            siennes,
            vue,
            atelier.depot.entreprise().nom,
            client,
            p,
            parametres_de_depart(),
        )
        for f in ecrite.fiches:
            registre.deposer_fiche(f, AUTEUR)
        if problemes := registre.problemes(ecrite.sop):
            raise SopInvalide(problemes)
        registre.deposer(ecrite.sop, AUTEUR, actuel_en_yaml(actuel))
        productions.append(Production(actuel=actuel, ecrite=ecrite))
    _ecrire_fichiers(productions, sortie)
    return productions


def _ecrire_fichiers(productions: list[Production], sortie: Path) -> None:
    (sortie / "agents").mkdir(parents=True, exist_ok=True)
    for x in productions:
        nom = x.ecrite.sop.sop
        (sortie / f"{nom}.yaml").write_text(ecrire_yaml(x.ecrite.sop), "utf-8")
        (sortie / f"{nom}.actuel.yaml").write_text(actuel_en_yaml(x.actuel), "utf-8")
        for f in x.ecrite.fiches:
            (sortie / "agents" / f"{f.agent}.yaml").write_text(ecrire_yaml(f), "utf-8")
