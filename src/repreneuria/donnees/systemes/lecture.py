"""Lecture d'un export CSV ou Excel et conversion de ses valeurs."""

import csv
import io
import math
import re
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.systemes.correspondance import SCHEMAS, Export, TypeChamp


class ExportIllisible(ValueError):
    """Le fichier ne correspond pas à ce qu'annonce la correspondance."""


class Rejet(Modele):
    ligne: int
    motif: str


class Lecture(Modele):
    export: Export
    lues: int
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


def _cellule(valeur: Any) -> str:
    """Excel rend 641 sous la forme 641.0, et une date sous la forme d'un objet."""
    if valeur is None:
        return ""
    if isinstance(valeur, datetime):
        return valeur.date().isoformat()
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    return str(valeur)


def _lignes_brutes(chemin: Path, feuille: str | None) -> Iterator[tuple[int, list[str]]]:
    if chemin.suffix.lower() == ".csv":
        texte = _texte(chemin)
        entete = texte.split("\n", 1)[0]
        lecteur = csv.reader(io.StringIO(texte), delimiter=max(";,\t", key=entete.count))
        for ligne in lecteur:
            yield lecteur.line_num, ligne
    elif chemin.suffix.lower() == ".xlsx":
        classeur = openpyxl.load_workbook(chemin, read_only=True, data_only=True)
        try:
            if feuille is not None and feuille not in classeur.sheetnames:
                raise ExportIllisible(f"{chemin.name} : feuille « {feuille} » absente")
            page = classeur[feuille] if feuille else classeur.worksheets[0]
            for numero, cellules in enumerate(page.iter_rows(values_only=True), start=1):
                yield numero, [_cellule(x) for x in cellules]
        finally:
            classeur.close()
    else:
        raise ExportIllisible(f"{chemin.name} : format non pris en charge")


def lire_entetes(chemin: Path, feuille: str | None = None) -> list[str]:
    _, premiere = next(_lignes_brutes(chemin, feuille), (0, []))
    return [x.strip() for x in premiere]


def _agreger_paie(lignes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Une ligne par salarié devient une ligne par rôle : aucun salaire individuel ne sort."""
    roles: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ligne in lignes:
        roles[ligne["role"]].append(ligne)
    return [
        {
            "role": role,
            "effectif": float(len(salaries)),
            "cout_charge": sum(s["cout_charge"] for s in salaries),
            **(
                {"heures": sum(s["heures"] for s in salaries)}
                if all("heures" in s for s in salaries)
                else {}
            ),
        }
        for role, salaries in roles.items()
    ]


def _texte(chemin: Path) -> str:
    brut = chemin.read_bytes()
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252")


def lire_export(
    dossier: Path, export: Export, pseudonyme: Callable[[str], str] | None = None
) -> Lecture:
    """Ne garde que les colonnes mises en correspondance ; dit pourquoi une ligne est rejetée."""
    schema = SCHEMAS[export.type]
    brutes = _lignes_brutes(dossier / export.fichier, export.feuille)
    _, premiere = next(brutes, (0, []))
    entetes = [x.strip() for x in premiere]
    cles = () if export.est_une_paie_par_salarie else schema.cle
    lues = 0
    positions = {}
    for champ, colonne in export.colonnes.items():
        if entetes.count(colonne) != 1:
            etat = "en double" if colonne in entetes else "absente"
            raise ExportIllisible(f"{export.fichier} : colonne « {colonne} » {etat}")
        positions[champ] = entetes.index(colonne)

    lignes: list[dict[str, Any]] = []
    rejets: list[Rejet] = []
    vues: set[tuple[Any, ...]] = set()
    for numero, brute in brutes:
        if not any(x.strip() for x in brute):
            continue
        lues += 1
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
                if pseudonyme is not None and champ in schema.personnes:
                    ligne[champ] = pseudonyme(ligne[champ])
            if export.type == "comptes" and not re.fullmatch(r"[1-8][0-9]*", ligne["numero_pcg"]):
                raise ValueError("numero_pcg : hors du plan comptable général")
            cle = tuple(ligne[c] for c in cles)
            if cles and cle in vues:
                raise ValueError(f"{', '.join(cles)} : en double")
        except ValueError as erreur:
            rejets.append(Rejet(ligne=numero, motif=str(erreur)))
            continue
        vues.add(cle)
        lignes.append(ligne)
    if export.est_une_paie_par_salarie:
        lignes = _agreger_paie(lignes)
    return Lecture(export=export, lues=lues, lignes=tuple(lignes), rejets=tuple(rejets))
