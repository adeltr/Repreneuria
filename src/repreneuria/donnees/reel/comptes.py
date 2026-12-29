"""Comptes annuels détaillés (liasse fiscale), à partir du jeu ouvert de Signaux Faibles.

Le fichier pèse 2,8 Go et il est trié par SIREN : une recherche par dichotomie n'en lit
que quelques mégaoctets.
"""

from datetime import date
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.reel.entreprises import controler_siren

SOURCE = "signaux-faibles"
URL = (
    "https://static.data.gouv.fr/resources/"
    "donnees-financieres-detaillees-des-entreprises-format-parquet/"
    "20260210-082327/export-detail-bilan.parquet"
)
TOLERANCE = 0.001

# Cases de la liasse (formulaires 2050 à 2053) : compte du plan comptable, libellé.
PRODUITS = {
    "FC": ("707", "Ventes de marchandises"),
    "FF": ("701", "Production vendue de biens"),
    "FI": ("706", "Production vendue de services"),
}
CHARGES = {
    "FS": ("607", "Achats de marchandises"),
    "FT": ("6037", "Variation de stock de marchandises"),
    "FU": ("601", "Achats de matières premières"),
    "FV": ("6031", "Variation de stock de matières premières"),
    "FW": ("61", "Autres achats et charges externes (61 et 62)"),
    "FX": ("63", "Impôts, taxes et versements assimilés"),
    "FY": ("641", "Salaires et traitements"),
    "FZ": ("645", "Charges sociales"),
    "GA": ("6811", "Dotations aux amortissements"),
    "GB": ("6816", "Dépréciations d'immobilisations"),
    "GC": ("6817", "Dépréciations d'actifs circulants"),
    "GD": ("6815", "Provisions pour risques et charges"),
    "GE": ("65", "Autres charges de gestion courante"),
}
# Hors des deux totaux contrôlés ci-dessus.
AUTRES = {
    "FM": ("713", "Production stockée"),
    "FN": ("72", "Production immobilisée"),
    "FO": ("74", "Subventions d'exploitation"),
    "GR": ("661", "Intérêts et charges assimilées"),
    "HD": ("77", "Produits exceptionnels"),
    "HH": ("67", "Charges exceptionnelles"),
    "HK": ("695", "Impôt sur les bénéfices"),
    "HN": ("12", "Résultat net"),
}
BILAN = {
    "CU": ("26", "Participations"),
    "BB": ("267", "Créances rattachées à des participations"),
    "DL": ("10", "Capitaux propres"),
    "DS": ("161", "Emprunts obligataires convertibles"),
    "DT": ("163", "Autres emprunts obligataires"),
    "DU": ("164", "Emprunts auprès des établissements de crédit"),
    "DV": ("168", "Emprunts et dettes financières divers"),
    "BT": ("37", "Stocks de marchandises, brut"),
    "BL": ("31", "Stocks de matières premières, brut"),
    "BN": ("33", "En-cours de production de biens, brut"),
    "BP": ("34", "En-cours de production de services, brut"),
    "BR": ("35", "Stocks de produits finis, brut"),
    "BX": ("411", "Clients, brut"),
    "DX": ("401", "Fournisseurs"),
    "CD": ("503", "Valeurs mobilières de placement"),
    "CF": ("512", "Disponibilités"),
}


class LigneDeCompte(Modele):
    numero_pcg: str
    libelle: str
    montant: float


class ComptesAnnuels(Modele):
    siren: str
    cloture: date
    chiffre_affaires: float
    lignes: tuple[LigneDeCompte, ...]

    def present(self, numero_pcg: str) -> bool:
        return any(x.numero_pcg == numero_pcg for x in self.lignes)

    def montant(self, numero_pcg: str) -> float:
        return next((x.montant for x in self.lignes if x.numero_pcg == numero_pcg), 0.0)


def _controler_total(liasse: dict[str, int], cases: dict[str, Any], total: str) -> None:
    """Le total déclaré vérifie la correspondance entre cases et comptes."""
    attendu, somme = liasse.get(total, 0), sum(liasse.get(c, 0) for c in cases)
    if abs(somme - attendu) > max(5, TOLERANCE * abs(attendu)):
        raise ErreurSource(f"{SOURCE} : la case {total} vaut {attendu}, ses postes font {somme}")


def _comptes(ligne: dict[str, Any]) -> ComptesAnnuels:
    liasse = dict(ligne["liasse"])
    _controler_total(liasse, PRODUITS, "FL")
    _controler_total(liasse, CHARGES, "GF")
    return ComptesAnnuels(
        siren=ligne["siren"],
        cloture=ligne["date_cloture_exercice"],
        chiffre_affaires=liasse["FL"],
        lignes=tuple(
            LigneDeCompte(numero_pcg=numero, libelle=libelle, montant=liasse[case])
            for case, (numero, libelle) in {**PRODUITS, **CHARGES, **AUTRES, **BILAN}.items()
            if liasse.get(case)
        ),
    )


def lire_comptes(client: ClientExterne, siren: str, exercices: int = 3) -> list[ComptesAnnuels]:
    """Derniers comptes sociaux complets et publics, du plus récent au plus ancien."""
    siren = controler_siren(siren)
    distant = client.ouvrir_fichier(SOURCE, URL, objet=f"comptes {siren}")
    fichier = pq.ParquetFile(distant)

    def premier(groupe: int) -> str:
        return str(fichier.read_row_group(groupe, columns=["siren"])["siren"][0].as_py())

    # Premier groupe qui commence à ce SIREN ou après : l'entreprise est dans celui d'avant,
    # et peut déborder sur les suivants.
    bas, haut = 0, fichier.metadata.num_row_groups
    while bas < haut:
        milieu = (bas + haut) // 2
        if premier(milieu) < siren:
            bas = milieu + 1
        else:
            haut = milieu
    lignes: list[dict[str, Any]] = []
    groupe = max(0, bas - 1)
    while groupe < fichier.metadata.num_row_groups:
        colonne = fichier.read_row_group(groupe, columns=["siren"])["siren"]
        if pc.any(pc.equal(colonne, pa.scalar(siren))).as_py():
            table = fichier.read_row_group(groupe)
            lignes += table.filter(pc.equal(table["siren"], pa.scalar(siren))).to_pylist()
        if colonne[-1].as_py() > siren:
            break
        groupe += 1
    publics = {
        x["date_cloture_exercice"]: x
        for x in lignes
        if x["type_bilan"] == "C"
        and x["confidentiality"] == "Public"
        # Quelques dépôts n'ont que le bilan : sans compte de résultat, rien à analyser.
        and {"FL", "GF"} <= {case for case, _ in x["liasse"]}
    }
    if not publics:
        raise ErreurSource(f"Aucun compte complet et public pour le SIREN {siren}")
    return [_comptes(publics[d]) for d in sorted(publics, reverse=True)[:exercices]]
