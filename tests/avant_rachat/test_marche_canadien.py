"""Option « marché canadien » : comptes du cédant, dollars, impôt, et rien de changé en France."""

from datetime import date
from pathlib import Path

import httpx
import pytest

from repreneuria.avant_rachat import screening as sc
from repreneuria.avant_rachat.format import en_monnaie, k_euros, nombres_inconnus
from repreneuria.avant_rachat.marches import parametres_du_marche, regles
from repreneuria.avant_rachat.parametres import parametres_screening
from repreneuria.avant_rachat.rapport import rendre
from repreneuria.donnees.canada.comptes import (
    SOURCE,
    ComptesIllisibles,
    lire_etats_financiers,
    modele,
)
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre

EXEMPLE = (Path(__file__).parents[2] / "donnees_test/canada/comptes-exemple.csv").read_text("utf-8")
CIBLE = sc.Cible(
    nom="Outils Fictifs", siren=None, secteur="distribution", code_naf="418", marche="canada"
)


def evaluer(cible: sc.Cible = CIBLE, **options: object) -> sc.Screening:
    comptes = lire_etats_financiers(EXEMPLE)
    return sc.evaluer(cible, comptes, SOURCE, None, date(2026, 6, 1), "analyste", **options)


def test_lecture_des_etats_financiers() -> None:
    recent, ancien = lire_etats_financiers(EXEMPLE)
    assert (recent.cloture, ancien.cloture) == (date(2025, 12, 31), date(2024, 12, 31))
    assert recent.chiffre_affaires == 48_000_000
    e = evaluer().finance.dernier
    assert e.ebitda == 48_000_000 - 33_600_000 - 8_200_000 - 2_900_000 - 150_000
    assert e.dette_nette == 3_200_000 - 900_000


def test_ecritures_anglaise_tableur_et_negative() -> None:
    anglais = EXEMPLE.replace("48 000 000", "$48,000,000.00").replace(
        "Encaisse;900 000", "Encaisse;(900 000)"
    )
    comptes = lire_etats_financiers("\ufeff" + anglais.replace(";", "\t"))
    assert comptes[0].montant("707") == 48_000_000
    assert comptes[0].montant("512") == -900_000


@pytest.mark.parametrize(
    ("avant", "apres", "message"),
    [
        ("Stocks;7 400 000;7 200 000\n", "", "Postes à remplir.*Stocks"),
        ("Stocks;", "Inventaire bizarre;", "Poste inconnu"),
        ("Encaisse;", "Stocks;", "Poste en double"),
        ("8 200 000", "beaucoup", "n'est pas un nombre"),
        ("8 200 000", "", "n'est pas un nombre"),
        ("8 200 000", "nan", "n'est pas un nombre"),
        ("33 600 000", "41 800 000", "salaires du coût des ventes"),
        ("2024-12-31", "2025-12-31", "date de clôture différente"),
        ("2024-12-31", "hier", "Date de clôture illisible"),
    ],
)
def test_tableau_refuse(avant: str, apres: str, message: str) -> None:
    assert avant in EXEMPLE
    with pytest.raises(ComptesIllisibles, match=message):
        lire_etats_financiers(EXEMPLE.replace(avant, apres, 1))


def test_le_modele_vide_se_remplit_et_se_relit() -> None:
    vide = modele((2025, 2024))
    with pytest.raises(ComptesIllisibles, match="Postes à remplir"):
        lire_etats_financiers(vide)
    remplis = dict(x.split(";", 1) for x in EXEMPLE.splitlines())
    lignes = [f"{(p := x.split(';')[0])};{remplis.get(p, '0;0')}" for x in vide.splitlines()]
    assert lire_etats_financiers("\n".join(lignes))[0].montant("707") == 48_000_000


def test_rapport_en_dollars_sans_source_francaise() -> None:
    rapport = rendre(evaluer())
    assert "Marché canadien, montants en dollars canadiens" in rapport
    assert "k$ CA" in rapport
    assert "€" not in rapport
    assert "SIREN" not in rapport
    assert k_euros(1000) == "1 k€"  # la monnaie ne déborde pas du rapport


def test_les_nombres_en_dollars_se_controlent() -> None:
    with en_monnaie(regles("canada").monnaie):
        assert nombres_inconnus("Ventes de 48 k$ CA.", {"x": 48_000}) == []
        assert nombres_inconnus("Ventes de 49 k$ CA.", {"x": 48_000}) == ["49 k$ CA"]


def test_impot_selon_la_province() -> None:
    assert regles("canada").taux_par_province.keys() == {"QC", "ON", "AB", "BC"}
    assert parametres_du_marche("canada", "ab").taux_impot == 0.23
    assert parametres_du_marche("canada", "NS", 0.29).taux_impot == 0.29
    with pytest.raises(ValueError, match="--taux-impot"):
        parametres_du_marche("canada", "NS")
    flux = []
    for province in ("AB", "BC"):
        moic = evaluer(p=parametres_du_marche("canada", province)).moic
        assert moic is not None
        flux.append(moic.flux_annuel)
    assert flux[0] > flux[1]


def test_la_france_ne_change_pas() -> None:
    assert parametres_du_marche("france") == parametres_screening()


def test_sources_en_panne_dites_dans_le_rapport(tmp_path: Path) -> None:
    demandes: list[str] = []

    def repondre(r: httpx.Request) -> httpx.Response:
        demandes.append(r.url.host)
        return httpx.Response(500)

    client = ClientExterne(
        lire_registre(),
        tmp_path,
        client=httpx.Client(transport=httpx.MockTransport(repondre)),
        attendre=lambda _: None,
    )
    rapport = rendre(evaluer(client=client))
    assert "| Contrats fédéraux | — | à confirmer | non lu" in rapport
    assert demandes
    assert all(h.endswith((".ca", ".gc.ca")) for h in demandes)  # aucune source française
