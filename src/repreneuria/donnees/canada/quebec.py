"""Registre des entreprises du Québec : chercher des cibles par effectif et par activité.

Licence CC BY-NC-SA 4.0 : **usage non commercial seulement**. Mention à afficher : « Registraire
des entreprises du Québec ». Le jeu ne contient aucun nom de personne physique, sauf quand il
fait partie du nom de l'entreprise : les entreprises individuelles sont donc écartées.
"""

import csv
import io
import zipfile
from collections.abc import Collection, Iterator
from pathlib import Path

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne

SOURCE = "registre-quebec"
URL = (
    "https://www.registreentreprises.gouv.qc.ca/RQAnonymeGR/GR/GR03/"
    "GR03A2_22A_PIU_RecupDonnPub_PC/FichierDonneesOuvertes.aspx"
)
MENTION = "Registraire des entreprises du Québec, CC BY-NC-SA 4.0"
# Salariés au Québec, déclarés par l'entreprise elle-même
EFFECTIFS = {
    "D": "26 à 49", "E": "50 à 99", "F": "100 à 249", "G": "250 à 499", "H": "500 à 749",
}  # fmt: skip
# Les sociétés seulement : ni associations, ni syndicats, ni personnes seules
FORMES = frozenset({"CIE", "SEC", "SENC", "SENCRL", "COP"})


class EntrepriseQuebec(Modele):
    neq: str
    nom: str
    effectif: str
    code_activite: str
    activite: str
    ville: str
    immatriculee_le: str
    en_faillite: bool


def telecharger(client: ClientExterne) -> Path:
    return client.telecharger(SOURCE, URL, objet="registre du Québec", age_max_jours=30)


def _table(archive: zipfile.ZipFile, nom: str) -> Iterator[dict[str, str]]:
    with archive.open(nom) as flux:
        yield from csv.DictReader(io.TextIOWrapper(flux, "utf-8-sig"))


def activites(fichier: Path) -> dict[str, str]:
    with zipfile.ZipFile(fichier) as archive:
        return {
            x["COD_DOM_VAL"]: x["VAL_DOM_FRAN"]
            for x in _table(archive, "DomaineValeur.csv")
            if x["TYP_DOM_VAL"] == "ACT_ECON"
        }


def chercher(
    fichier: Path, prefixes: Collection[str] = (), effectifs: Collection[str] = ("F",)
) -> list[EntrepriseQuebec]:
    """`prefixes` : débuts de code d'activité (« 5 » : commerce de gros). Vide : tous."""
    if inconnus := set(effectifs) - set(EFFECTIFS):
        raise ValueError(f"Tranches d'effectif inconnues : {sorted(inconnus)}")
    libelles = activites(fichier)
    debuts = tuple(prefixes)
    with zipfile.ZipFile(fichier) as archive:
        retenues = {
            x["NEQ"]: x
            for x in _table(archive, "Entreprise.csv")
            if x["COD_INTVAL_EMPLO_QUE"] in effectifs
            and x["COD_STAT_IMMAT"] == "IM"
            and x["COD_FORME_JURI"] in FORMES
            and (not debuts or x["COD_ACT_ECON_CAE"].startswith(debuts))
        }
        noms = {
            x["NEQ"]: x["NOM_ASSUJ"]
            for x in _table(archive, "Nom.csv")
            if x["NEQ"] in retenues and x["STAT_NOM"] == "V" and x["TYP_NOM_ASSUJ"] in ("N", "M")
        }
    return sorted(
        (
            EntrepriseQuebec(
                neq=neq,
                nom=noms.get(neq, "Nom non trouvé"),
                effectif=EFFECTIFS[x["COD_INTVAL_EMPLO_QUE"]],
                code_activite=x["COD_ACT_ECON_CAE"],
                activite=libelles.get(x["COD_ACT_ECON_CAE"], "inconnue"),
                ville=x["ADR_DOMCL_LIGN2_ADR"],
                immatriculee_le=x["DAT_IMMAT"],
                en_faillite=x["IND_FAIL"] == "O",
            )
            for neq, x in retenues.items()
        ),
        key=lambda e: (e.code_activite, e.nom),
    )
