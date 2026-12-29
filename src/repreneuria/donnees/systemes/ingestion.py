"""Enregistrement en base des exports et des documents d'une entreprise."""

import hashlib
import json
from collections.abc import Callable, Iterable
from datetime import date
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Compte
from repreneuria.donnees.systemes.correspondance import Export
from repreneuria.donnees.systemes.lecture import Lecture, lire_export
from repreneuria.donnees.systemes.tables import Document, ImportSysteme

# Exploitant, personnel, associés : leur libellé porte souvent un nom.
COMPTES_DE_PERSONNES = ("108", "42", "455")
EXTENSIONS_TEXTE = {".md", ".txt", ".csv"}
# Une seule requête par export : ligne à ligne, 50 000 lignes prendraient une minute.
INSERTION = text("""
    INSERT INTO enregistrement (id, entreprise_id, import_id, type, rang, donnees)
    SELECT gen_random_uuid(), :entreprise_id, :import_id, :type, rang, ligne
    FROM jsonb_array_elements(CAST(:lignes AS jsonb)) WITH ORDINALITY AS t (ligne, rang)
""")


def _empreinte(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def importer_export(
    session: Session,
    depot: Depot,
    dossier: Path,
    export: Export,
    auteur: str,
    pseudonyme: Callable[[str], str] | None = None,
) -> Lecture:
    """Les comptes deviennent des faits `propose` ; le reste est gardé tel que lu."""
    lecture = lire_export(dossier, export, pseudonyme)
    trace = ImportSysteme(
        entreprise_id=depot.entreprise_id,
        type=export.type,
        fichier=export.fichier,
        empreinte=_empreinte(dossier / export.fichier),
        importe_par=auteur,
        lignes_lues=lecture.lues,
        lignes_importees=lecture.lues - len(lecture.rejets),
        rejets=[r.model_dump() for r in lecture.rejets],
    )
    session.add(trace)
    session.flush()
    if export.type == "comptes":
        for ligne in lecture.lignes:
            valeurs = {**ligne, "exercice": int(ligne["exercice"])}
            if pseudonyme is not None and ligne["numero_pcg"].startswith(COMPTES_DE_PERSONNES):
                valeurs["libelle"] = "Compte de personne (libellé masqué)"
            depot.ajouter(Compte(**valeurs, source="systeme:balance", confiance=1))
    elif lecture.lignes:
        lignes = [
            {c: v.isoformat() if isinstance(v, date) else v for c, v in ligne.items()}
            for ligne in lecture.lignes
        ]
        session.execute(
            INSERTION,
            {
                "entreprise_id": depot.entreprise_id,
                "import_id": trace.id,
                "type": export.type,
                "lignes": json.dumps(lignes, ensure_ascii=False),
            },
        )
    return lecture


def importer_documents(
    session: Session, depot: Depot, racine: Path, chemins: Iterable[Path]
) -> int:
    """Le type d'un document est le nom de son dossier."""
    nombre = 0
    for chemin in sorted(chemins):
        if chemin.suffix not in EXTENSIONS_TEXTE:
            raise ValueError(f"Format de document non pris en charge : {chemin.name}")
        session.add(
            Document(
                entreprise_id=depot.entreprise_id,
                nom=str(chemin.relative_to(racine)),
                type=chemin.parent.name,
                empreinte=_empreinte(chemin),
                texte=chemin.read_text("utf-8"),
            )
        )
        nombre += 1
    session.flush()
    return nombre
