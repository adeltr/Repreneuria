"""Texte des documents remis, page par page ou ligne par ligne."""

import csv
import io
from email import policy
from email.parser import BytesParser
from pathlib import Path

import docx
import openpyxl
import pypdf
from docx.table import Table

EXTENSIONS = frozenset({".pdf", ".docx", ".xlsx", ".csv", ".md", ".txt", ".eml"})
SAUT_DE_PAGE = "\f"  # sépare les pages d'un PDF et les feuilles d'un classeur


class DocumentIllisible(ValueError):
    """Le document n'a pas de texte exploitable."""


def _pdf(contenu: bytes) -> str:
    lecteur = pypdf.PdfReader(io.BytesIO(contenu))
    if lecteur.is_encrypted:
        raise DocumentIllisible("PDF protégé par un mot de passe")
    return SAUT_DE_PAGE.join(p.extract_text() or "" for p in lecteur.pages)


def _word(contenu: bytes) -> str:
    lignes = []
    for bloc in docx.Document(io.BytesIO(contenu)).iter_inner_content():
        if isinstance(bloc, Table):
            lignes += [" | ".join(c.text.strip() for c in ligne.cells) for ligne in bloc.rows]
        else:
            niveau = bloc.style.name if bloc.style is not None else None
            lignes.append(f"# {bloc.text}" if (niveau or "").startswith("Heading") else bloc.text)
            lignes.append("")
    return "\n".join(lignes)


def _excel(contenu: bytes) -> str:
    classeur = openpyxl.load_workbook(io.BytesIO(contenu), read_only=True, data_only=True)
    feuilles = []
    for feuille in classeur.worksheets:
        lignes = [
            " | ".join("" if v is None else str(v) for v in ligne)
            for ligne in feuille.iter_rows(values_only=True)
            if any(v is not None for v in ligne)
        ]
        feuilles.append("\n".join([f"# {feuille.title}", *lignes]))
    classeur.close()
    return SAUT_DE_PAGE.join(feuilles)


def _courriel(contenu: bytes) -> str:
    message = BytesParser(policy=policy.default).parsebytes(contenu)
    corps = message.get_body(preferencelist=("plain",))
    entetes = [
        f"{nom} : {message[cle]}"
        for nom, cle in (("De", "From"), ("À", "To"), ("Date", "Date"), ("Objet", "Subject"))
        if message[cle]
    ]
    return "\n".join([*entetes, "", corps.get_content() if corps is not None else ""])


def _texte(contenu: bytes) -> str:
    try:
        return contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenu.decode("cp1252", errors="replace")


def _tableau(contenu: bytes) -> str:
    texte = _texte(contenu)
    separateur = max(";,\t", key=texte.partition("\n")[0].count)
    return "\n".join(
        " | ".join(x) for x in csv.reader(io.StringIO(texte), delimiter=separateur) if any(x)
    )


_LECTEURS = {
    ".pdf": _pdf,
    ".docx": _word,
    ".xlsx": _excel,
    ".eml": _courriel,
    ".csv": _tableau,
    ".md": _texte,
    ".txt": _texte,
}


def lire_document(chemin: Path) -> str:
    """Échoue plutôt que de rendre un texte vide : un PDF scanné doit être signalé."""
    lecteur = _LECTEURS.get(chemin.suffix.lower())
    if lecteur is None:
        raise DocumentIllisible(f"Format non pris en charge : {chemin.name}")
    try:
        texte = lecteur(chemin.read_bytes()).replace("\x00", "")
    except DocumentIllisible as erreur:
        raise DocumentIllisible(f"{chemin.name} : {erreur}") from erreur
    except OSError:
        raise
    except Exception as erreur:  # chaque bibliothèque a ses propres erreurs de lecture
        raise DocumentIllisible(f"{chemin.name} : {type(erreur).__name__}") from erreur
    if not texte.strip():
        raise DocumentIllisible(f"{chemin.name} : aucun texte (document scanné ?)")
    return texte
