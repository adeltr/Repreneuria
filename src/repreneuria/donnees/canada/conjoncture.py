"""Conjoncture canadienne : activité du secteur (Statistique Canada) et taux directeur."""

import csv
import io
import re
import zipfile

from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.series import Serie, ordonner

SOURCE, SOURCE_TAUX = "statistique-canada", "banque-du-canada"
URL = "https://www150.statcan.gc.ca/n1/tbl/csv/36100434-fra.zip"  # PIB mensuel par industrie
URL_TAUX = "https://www.bankofcanada.ca/valet/observations/V39079/json"
MOIS = 36
_SCIAN = "Système de classification des industries de l'Amérique du Nord (SCIAN)"
_CODE = re.compile(r"\[([^\]]+)\]$")


def _couvre(codes: str, scian: str) -> bool:
    """« 31-33 » couvre 332 ; « 41 » couvre 4182."""
    debut, _, fin = codes.partition("-")
    if not debut.isdigit() or (fin and not fin.isdigit()):
        return False
    return int(debut) <= int(scian[: len(debut)].ljust(len(debut), "0")) <= int(fin or debut)


def activite(client: ClientExterne, scian: str) -> Serie:
    """PIB réel désaisonnalisé de l'industrie publiée la plus proche du code demandé."""
    if not scian.isdigit() or not 2 <= len(scian) <= 6:
        raise ValueError(f"Code SCIAN invalide : {scian!r}")
    fichier = client.telecharger(SOURCE, URL, objet="PIB par industrie", age_max_jours=20)
    series: dict[str, tuple[str, dict[str, float]]] = {}
    with zipfile.ZipFile(fichier) as archive, archive.open("36100434.csv") as flux:
        for x in csv.DictReader(io.TextIOWrapper(flux, "utf-8-sig"), delimiter=";"):
            if not (
                x["Désaisonnalisation"].startswith("Désaisonnalisées")
                and x["Prix"].startswith("Dollars enchaînés")
                and x["VALEUR"]
                and (code := _CODE.search(x[_SCIAN]))
                and len(code[1].partition("-")[0]) <= len(scian)
                and _couvre(code[1], scian)
            ):
                continue
            nom = x[_SCIAN][: code.start()].strip()
            series.setdefault(code[1], (nom, {}))[1][x["PÉRIODE DE RÉFÉRENCE"]] = float(x["VALEUR"])
    if not series:
        raise ErreurSource(f"{SOURCE} : aucune série pour le code {scian}")
    code_retenu = max(series, key=lambda c: (len(c.partition("-")[0]), -len(c)))
    nom, valeurs = series[code_retenu]
    return Serie(
        libelle=f"PIB réel : {nom}",
        source=SOURCE,
        code=code_retenu,
        valeurs=dict(list(ordonner(valeurs).items())[-MOIS:]),
    )


def taux_directeur(client: ClientExterne) -> tuple[str, float]:
    """Date et taux, en fraction."""
    reponse = client.lire_json(
        SOURCE_TAUX, URL_TAUX, {"recent": 1}, objet="taux directeur", age_max_jours=2
    )
    derniere = reponse["observations"][-1]
    return derniere["d"], float(derniere["V39079"]["v"]) / 100
