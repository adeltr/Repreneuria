"""États financiers remis par le cédant : au Canada, une société non cotée ne les publie pas.

Un tableau d'une ligne par poste et d'une colonne par exercice. Les postes sont rangés dans les
comptes qu'emploie déjà le screening : l'analyse est la même qu'en France.
"""

import csv
import io
import re
from datetime import date

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.donnees.reel.comptes import ComptesAnnuels, LigneDeCompte

SOURCE = "états financiers remis par le cédant"
TOLERANCE = 0.01  # part des ventes
VENTES = "Ventes nettes"
# Poste, compte interne, obligatoire, effet sur le bénéfice net
POSTES: tuple[tuple[str, str, bool, int], ...] = (
    (VENTES, "707", True, 1),
    ("Coût des ventes hors salaires et amortissement", "607", True, -1),
    ("Salaires et avantages sociaux", "641", True, -1),
    ("Cotisations de l'employeur", "645", False, -1),
    ("Autres frais d'exploitation", "61", True, -1),
    ("Taxes foncières et permis", "63", False, -1),
    ("Aide gouvernementale", "74", False, 1),
    ("Amortissement", "6811", True, -1),
    ("Intérêts", "661", True, -1),
    ("Éléments inhabituels, gains", "77", False, 1),
    ("Éléments inhabituels, pertes", "67", False, -1),
    ("Impôts sur le bénéfice", "695", True, -1),
    ("Bénéfice net", "12", True, 0),
    ("Encaisse", "512", True, 0),
    ("Placements à court terme", "503", False, 0),
    ("Comptes clients", "411", True, 0),
    ("Stocks", "37", True, 0),
    ("Placements dans des filiales", "26", False, 0),
    ("Comptes fournisseurs", "401", True, 0),
    ("Dette bancaire et dette à long terme", "164", True, 0),
    ("Dû aux actionnaires", "168", False, 0),
    ("Capitaux propres", "10", True, 0),
)


class ComptesIllisibles(ValueError):
    """Le tableau remis ne permet pas l'analyse."""


def modele(annees: tuple[int, ...]) -> str:
    """Tableau vide à remplir. Un poste absent de l'entreprise se note 0."""
    lignes = [";".join(["Poste", *(f"{a}-12-31" for a in annees)])]
    lignes += [f"{poste}{';' * len(annees)}" for poste, *_ in POSTES]
    return "\n".join(lignes) + "\n"


def _nombre(texte: str, ou: str) -> float:
    brut = re.sub(r"[\s\u00a0\u202f$]", "", texte)
    negatif = brut.startswith("(") and brut.endswith(")")
    brut = brut.strip("()")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", brut):  # écriture anglaise : 1,234,567.89
        brut = brut.replace(",", "")
    try:
        valeur = float(brut.replace(",", "."))
    except ValueError:
        raise ComptesIllisibles(f"{ou} : « {texte} » n'est pas un nombre") from None
    if valeur != valeur or abs(valeur) == float("inf"):
        raise ComptesIllisibles(f"{ou} : « {texte} » n'est pas un nombre")
    return -valeur if negatif else valeur


def _cloture(texte: str) -> date:
    texte = texte.strip()
    try:
        return date.fromisoformat(f"{texte}-12-31" if re.fullmatch(r"\d{4}", texte) else texte)
    except ValueError:
        raise ComptesIllisibles(
            f"Date de clôture illisible : « {texte} » (attendu : 2025-12-31)"
        ) from None


def _controler(exercice: date, montants: dict[str, float]) -> None:
    """Le bénéfice déclaré vérifie le classement, et surtout les salaires comptés deux fois."""
    ventes = montants["707"]
    if ventes <= 0:
        raise ComptesIllisibles(f"{exercice} : les ventes doivent être positives")
    calcule = sum(signe * montants.get(compte, 0) for _, compte, _, signe in POSTES)
    ecart = calcule - montants["12"]
    if abs(ecart) > TOLERANCE * ventes:
        raise ComptesIllisibles(
            f"{exercice} : les postes donnent un bénéfice net de {calcule:.0f}, contre "
            f"{montants['12']:.0f} déclaré (écart {ecart:.0f}). Vérifier que chaque charge est "
            "positive et comptée une seule fois, surtout les salaires du coût des ventes"
        )


def lire_etats_financiers(contenu: str) -> list[ComptesAnnuels]:
    premiere = contenu.lstrip("\ufeff").partition("\n")[0]
    separateur = max(";\t,", key=premiere.count)
    lignes = [
        x
        for x in csv.reader(io.StringIO(contenu.lstrip("\ufeff")), delimiter=separateur)
        if any(c.strip() for c in x)
    ]
    if not lignes or len(lignes[0]) < 2:
        raise ComptesIllisibles("Tableau vide ou sans exercice")
    clotures = [_cloture(c) for c in lignes[0][1:] if c.strip()]
    if not clotures or len(set(clotures)) != len(clotures):
        raise ComptesIllisibles("Chaque colonne doit porter une date de clôture différente")
    connus = {normaliser(p): (p, compte) for p, compte, _, _ in POSTES}
    lus: dict[str, list[float]] = {}
    for x in lignes[1:]:
        trouve = connus.get(normaliser(x[0]))
        if trouve is None:
            raise ComptesIllisibles(f"Poste inconnu : « {x[0].strip()} »")
        poste, compte = trouve
        if compte in lus:
            raise ComptesIllisibles(f"Poste en double : {poste}")
        cellules = [*x[1:], *[""] * len(clotures)]
        if any(c.strip() for c in cellules[len(clotures) :]):
            raise ComptesIllisibles(f"{poste} : plus de montants que d'exercices")
        cellules = cellules[: len(clotures)]
        if any(c.strip() for c in cellules):
            lus[compte] = [_nombre(c, poste) for c in cellules]
    if manquants := [p for p, compte, requis, _ in POSTES if requis and compte not in lus]:
        raise ComptesIllisibles(f"Postes à remplir (0 si absent) : {', '.join(manquants)}")
    libelles = {compte: poste for poste, compte, _, _ in POSTES}
    exercices = []
    for i, cloture in enumerate(clotures):
        montants = {compte: valeurs[i] for compte, valeurs in lus.items()}
        _controler(cloture, montants)
        exercices.append(
            ComptesAnnuels(
                siren="",
                cloture=cloture,
                chiffre_affaires=montants["707"],
                lignes=tuple(
                    LigneDeCompte(numero_pcg=c, libelle=libelles[c], montant=m)
                    for c, m in montants.items()
                ),
            )
        )
    return sorted(exercices, key=lambda e: e.cloture, reverse=True)
