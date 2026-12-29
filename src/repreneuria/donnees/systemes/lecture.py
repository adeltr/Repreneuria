"""Lecture d'un export CSV et conversion de ses valeurs."""

import csv
import io
import math
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.systemes.correspondance import SCHEMAS, Export, TypeChamp


class ExportIllisible(ValueError):
    """Le fichier ne correspond pas à ce qu'annonce la correspondance."""


class Rejet(Modele):
    ligne: int
    motif: str


class Lecture(Modele):
    export: Export
    lignes: tuple[dict[str, Any], ...]
    rejets: tuple[Rejet, ...]


def en_nombre(texte: str) -> float:
    """Accepte 1 234,56 — 1.234,56 — 1234.56 — (12,00) — 12,00- et le symbole €."""
    texte = re.sub(r"[\s€]", "", texte)
    negatif = (texte.startswith("(") and texte.endswith(")")) or texte.endswith("-")
    texte = texte.strip("()").removesuffix("-")
    if "," in texte:
        texte = texte.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?", texte) or not math.isfinite(float(texte)):
        raise ValueError("nombre illisible")
    return -float(texte) if negatif else float(texte)


def en_date(texte: str) -> date:
    for forme in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(texte.strip(), forme).date()
        except ValueError:
            continue
    raise ValueError("date illisible")


CONVERSIONS: Mapping[TypeChamp, Callable[[str], Any]] = {
    "texte": str.strip,
    "nombre": en_nombre,
    "date": en_date,
}


def _texte(chemin: Path) -> str:
    brut = chemin.read_bytes()
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252")


def lire_export(dossier: Path, export: Export) -> Lecture:
    """Ne garde que les colonnes mises en correspondance ; dit pourquoi une ligne est rejetée."""
    schema = SCHEMAS[export.type]
    texte = _texte(dossier / export.fichier)
    entete = texte.split("\n", 1)[0]
    lecteur = csv.reader(io.StringIO(texte), delimiter=max(";,\t", key=entete.count))
    entetes = [x.strip() for x in next(lecteur, [])]
    positions = {}
    for champ, colonne in export.colonnes.items():
        if entetes.count(colonne) != 1:
            etat = "en double" if colonne in entetes else "absente"
            raise ExportIllisible(f"{export.fichier} : colonne « {colonne} » {etat}")
        positions[champ] = entetes.index(colonne)

    lignes: list[dict[str, Any]] = []
    rejets: list[Rejet] = []
    vues: set[tuple[Any, ...]] = set()
    for brute in lecteur:
        if not any(x.strip() for x in brute):
            continue
        try:
            ligne: dict[str, Any] = {}
            for champ, position in positions.items():
                valeur = brute[position] if position < len(brute) else ""
                if not valeur.strip():
                    if champ in schema.obligatoires:
                        raise ValueError(f"{champ} : valeur absente")
                    continue
                try:
                    ligne[champ] = CONVERSIONS[schema.champs[champ]](valeur)
                except ValueError as erreur:
                    raise ValueError(f"{champ} : {erreur}") from None
            if export.type == "comptes" and not re.fullmatch(r"[1-8][0-9]*", ligne["numero_pcg"]):
                raise ValueError("numero_pcg : hors du plan comptable général")
            cle = tuple(ligne[c] for c in schema.cle)
            if cle in vues:
                raise ValueError(f"{', '.join(schema.cle)} : en double")
        except ValueError as erreur:
            rejets.append(Rejet(ligne=lecteur.line_num, motif=str(erreur)))
            continue
        vues.add(cle)
        lignes.append(ligne)
    return Lecture(export=export, lignes=tuple(lignes), rejets=tuple(rejets))
