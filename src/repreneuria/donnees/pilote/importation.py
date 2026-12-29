"""Import des exports d'une PME pilote, et suppression complète d'un pilote.

Les documents en texte libre ne sont pas importés ici : les noms qu'ils contiennent doivent
d'abord être pseudonymisés (E4.1).
"""

import json
import re
import shutil
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from uuid import UUID

import yaml
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.coeur.valeur.controle import Ecart
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.donnees.pilote.pseudonymes import Pseudonymes
from repreneuria.donnees.pilote.tables import DossierPilote
from repreneuria.donnees.systemes.correspondance import SCHEMAS, Correspondance, TypeExport
from repreneuria.donnees.systemes.ingestion import importer_export
from repreneuria.donnees.systemes.lecture import Lecture, lire_entetes

_CODE = re.compile(r"[a-z][a-z0-9_]{0,39}")
COMPTES_DE_VENTE = ("70",)


class PiloteInvalide(ValueError):
    """Le dossier du pilote ne permet pas l'opération."""


class Accord(Modele):
    """Accord écrit de l'entreprise : sans lui, rien n'est importé."""

    reference: TexteNonVide
    date: date


class FicheEntreprise(Modele):
    nom: TexteNonVide
    secteur: TexteNonVide
    siren: str | None = None
    code_naf: str | None = None
    effectif: int | None = Field(default=None, gt=0)


class CorrespondancePilote(Correspondance):
    accord: Accord
    validee_par: TexteNonVide
    entreprise: FicheEntreprise


class RapportImport(Modele):
    entreprise_id: UUID
    lectures: tuple[Lecture, ...]
    ecarts: tuple[Ecart, ...]


class ColonnesProposees(Modele):
    colonnes: dict[str, str]


def controler_code(code: str) -> str:
    if not _CODE.fullmatch(code):
        raise PiloteInvalide(f"Code de pilote refusé : {code!r}")
    return code


def dossier_du_pilote(racine: Path, code: str) -> Path:
    dossier = racine / controler_code(code)
    if dossier.is_symlink() or not dossier.is_dir():
        raise PiloteInvalide(f"Dossier de pilote introuvable : {dossier}")
    return dossier


def _dossier_en_base(session: Session, code: str) -> DossierPilote | None:
    return session.scalars(select(DossierPilote).where(DossierPilote.code == code)).first()


def rapprocher(lectures: Sequence[Lecture]) -> list[Ecart]:
    """Compare les totaux des exports à la balance. Un écart s'affiche, il ne bloque pas."""

    def lignes(type_export: TypeExport) -> list[dict[str, object]]:
        return [x for lu in lectures if lu.export.type == type_export for x in lu.lignes]

    comptes = lignes("comptes")
    if not comptes:
        return [Ecart(objet="Aucune balance importée : rien à rapprocher", attendu=0, constate=0)]
    parametres = parametres_de_depart()
    exercice = max(int(float(str(c["exercice"]))) for c in comptes)

    def solde(prefixes: tuple[str, ...]) -> float:
        montants = [
            float(str(c["montant"]))
            for c in comptes
            if float(str(c["exercice"])) == exercice and str(c["numero_pcg"]).startswith(prefixes)
        ]
        # Selon l'export, un produit est en débit ou en crédit : le signe ne compte pas.
        return abs(sum(montants))

    ventes = [
        float(str(f["montant"]))
        for f in lignes("factures")
        if isinstance(f["date"], date) and f["date"].year == exercice
    ]
    paie = [float(str(p["cout_charge"])) for p in lignes("paie")]
    ecarts = []
    for nom, montants, prefixes in (
        ("Factures", ventes, COMPTES_DE_VENTE),
        ("Paie", paie, parametres.comptes_personnel),
    ):
        attendu, constate = solde(prefixes), sum(montants)
        if montants and abs(constate - attendu) > parametres.tolerance_comptes * attendu:
            objet = f"{nom} {exercice} face aux comptes {'+'.join(prefixes)}"
            ecarts.append(Ecart(objet=objet, attendu=attendu, constate=constate))
    return ecarts


def importer(session: Session, racine: Path, code: str, auteur: str) -> RapportImport:
    dossier = dossier_du_pilote(racine, code)
    if not auteur.strip():
        raise PiloteInvalide("Un import porte le nom de son auteur")
    if _dossier_en_base(session, code) is not None:
        raise PiloteInvalide(f"{code} est déjà importé : le supprimer avant de recommencer")
    contenu = (dossier / "correspondance.yaml").read_text("utf-8")
    correspondance = CorrespondancePilote.model_validate(yaml.safe_load(contenu))
    vocabulaire_actif(correspondance.entreprise.secteur)  # son extension doit exister
    noms = Pseudonymes(dossier)

    entreprise = Entreprise(**correspondance.entreprise.model_dump())
    session.add(entreprise)
    session.flush()
    depot = Depot(session, entreprise.id)
    session.add(
        DossierPilote(
            entreprise_id=entreprise.id,
            code=code,
            accord_reference=correspondance.accord.reference,
            accord_date=correspondance.accord.date,
            correspondance_validee_par=correspondance.validee_par,
        )
    )
    lectures = tuple(
        importer_export(session, depot, dossier, export, auteur.strip(), noms.pour)
        for export in correspondance.exports
    )
    noms.enregistrer()
    return RapportImport(
        entreprise_id=entreprise.id, lectures=lectures, ecarts=tuple(rapprocher(lectures))
    )


def proposer_colonnes(
    client: ClientModele, racine: Path, code: str, fichier: str, type_export: TypeExport
) -> dict[str, str]:
    """Première version à relire. Seuls les en-têtes partent au modèle, jamais une ligne."""
    if Path(fichier).name != fichier:
        raise PiloteInvalide("Le fichier doit être dans le dossier du pilote")
    entetes = lire_entetes(dossier_du_pilote(racine, code) / fichier)
    champs = SCHEMAS[type_export].champs
    proposition = client.appel_type(
        ColonnesProposees,
        "Associe chaque champ attendu à l'en-tête de colonne qui lui correspond. "
        "N'invente aucun en-tête ; omets un champ sans correspondance.",
        json.dumps({"champs": champs, "entetes": entetes}, ensure_ascii=False),
        etape="correspondance",
    )
    return {c: e for c, e in proposition.colonnes.items() if c in champs and e in entetes}


def supprimer(session: Session, racine: Path, code: str) -> None:
    """Efface tout ce qui concerne un pilote, en base et sur disque. Irréversible.

    Rejouable : si une moitié a déjà disparu, l'autre est effacée.
    """
    pilote = _dossier_en_base(session, controler_code(code))
    dossier = racine / code
    if dossier.is_symlink():
        raise PiloteInvalide(f"{dossier} est un lien : le retirer à la main")
    if pilote is None and not dossier.is_dir():
        raise PiloteInvalide(f"Pilote inconnu : {code}")
    if pilote is not None:
        session.execute(delete(Entreprise).where(Entreprise.id == pilote.entreprise_id))
        session.flush()
    if dossier.is_dir():
        shutil.rmtree(dossier)
