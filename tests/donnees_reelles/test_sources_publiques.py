"""Sources ajoutées en fin d'E2, en France et au Canada : lecture, limites et licences."""

import io
import json
import zipfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from repreneuria.donnees.canada import conjoncture as conjoncture_canada
from repreneuria.donnees.canada import contrats, emplois, entreprises, quebec
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.externe.registre import SourceRefusee, lire_registre
from repreneuria.donnees.externe.series import Serie
from repreneuria.donnees.reel import adresses, conjoncture, marches_publics, rome

Reponse = Callable[[httpx.Request], httpx.Response]


def client(cache: Path, repondre: Reponse, academique: bool = False) -> ClientExterne:
    return ClientExterne(
        lire_registre(),
        cache,
        academique=academique,
        client=httpx.Client(transport=httpx.MockTransport(repondre)),
        attendre=lambda _: None,
    )


def rend(objet: Any) -> Reponse:
    return lambda _: httpx.Response(200, json=objet)


def archive(**fichiers: str) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for nom, contenu in fichiers.items():
            z.writestr(nom.replace("__", "."), contenu.encode("utf-8-sig"))
    return tampon.getvalue()


# --- licences


def test_source_non_commerciale_reservee_a_l_academique(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contenu: Reponse = lambda _: httpx.Response(200, content=b"zip")  # noqa: E731
    monkeypatch.delenv("PROJET_ACADEMIQUE", raising=False)
    with pytest.raises(SourceRefusee, match="usage commercial"):
        quebec.telecharger(client(tmp_path, contenu))
    assert quebec.telecharger(client(tmp_path, contenu, academique=True)).read_bytes() == b"zip"
    monkeypatch.setenv("PROJET_ACADEMIQUE", "oui")
    ClientExterne(lire_registre(), tmp_path)._controler("registre-quebec", httpx.URL(quebec.URL))


def test_une_licence_libre_ne_se_dit_pas_academique() -> None:
    source = next(s for s in lire_registre().values() if s.id == "rome")
    brut = {**source.model_dump(mode="json"), "statut": "academique"}
    with pytest.raises(ValueError, match="academique"):
        lire_registre(yaml.safe_dump([brut]))


# --- téléchargement


def test_redirection_seulement_vers_un_hote_inscrit(tmp_path: Path) -> None:
    def repondre(vers: str) -> Reponse:
        def f(r: httpx.Request) -> httpx.Response:
            if r.url.host == "open.canada.ca":
                return httpx.Response(302, headers={"location": vers})
            return httpx.Response(200, content=b"donnees")

        return f

    url = "https://open.canada.ca/fichier.csv"
    bon = client(tmp_path / "a", repondre("https://opencanada.blob.core.windows.net/x"))
    assert bon.telecharger("guichet-emplois", url, objet="x").read_bytes() == b"donnees"
    mauvais = client(tmp_path / "b", repondre("https://ailleurs.exemple/x"))
    with pytest.raises(SourceRefusee, match="hors du registre"):
        mauvais.telecharger("guichet-emplois", url, objet="x")
    assert not [p for p in (tmp_path / "b").rglob("*") if p.is_file() and p.suffix != ".jsonl"]


def test_un_cache_trop_vieux_est_relu(tmp_path: Path) -> None:
    import os

    appels = []

    def repondre(r: httpx.Request) -> httpx.Response:
        appels.append(r)
        return httpx.Response(200, content=b"x")

    c = client(tmp_path, repondre)
    for _ in range(2):
        fichier = c.telecharger("rome", rome.URL, objet="x", age_max_jours=1)
    assert len(appels) == 1
    os.utime(fichier, (0, 0))
    c.telecharger("rome", rome.URL, objet="x", age_max_jours=1)
    assert len(appels) == 2


# --- France


def test_adresse_douteuse_ecartee(tmp_path: Path) -> None:
    def trouve(score: float) -> Any:
        p = {"label": "1 rue A", "citycode": "75107", "city": "Paris", "score": score}
        return {"features": [{"properties": p, "geometry": {"coordinates": [2.3, 48.8]}}]}

    a = adresses.geocoder(client(tmp_path / "a", rend(trouve(0.9))), "1 rue A")
    assert a is not None
    assert (a.latitude, a.longitude) == (48.8, 2.3)
    assert adresses.geocoder(client(tmp_path / "b", rend(trouve(0.3))), "1 rue A") is None


def test_un_marche_publie_deux_fois_compte_une_fois(tmp_path: Path) -> None:
    def ligne(acheteur: str, i: str, montant: float) -> dict[str, Any]:
        jour = "2025-03-01"
        return {"acheteur_id": acheteur, "id": i, "montant": montant, "datenotification": jour}

    lignes = [ligne("A", "1", 100), ligne("A", "1", 100), ligne("A", "2", 300), ligne("B", "1", 0)]
    c = client(tmp_path, rend({"total_count": 4, "results": lignes}))
    m = marches_publics.lire_marches(c, "562010223", date(2024, 1, 1))
    assert (m.nombre, m.acheteurs, m.complet) == (3, 2, True)
    assert m.part_premier_acheteur == pytest.approx(2 / 3)
    assert m.montant_median == 300  # un montant nul n'est pas un prix


def test_conjoncture_elargit_au_secteur_publie(tmp_path: Path) -> None:
    demandes = []

    def repondre(r: httpx.Request) -> httpx.Response:
        code = r.url.params["nace_r2"]
        demandes.append(code)
        if code == "G466":
            return httpx.Response(400, json={"error": "absent"})
        mois = {
            f"{a}-{m:02d}": i
            for i, (a, m) in enumerate((a, m) for a in (2025, 2026) for m in range(1, 13))
        }
        valeurs = {str(i): 100.0 if i < 12 else 110.0 for i in range(24)}
        temps = {"time": {"category": {"index": mois}}}
        return httpx.Response(200, json={"value": valeurs, "dimension": temps})

    s = conjoncture.activite(client(tmp_path, repondre), "46.69B")
    assert s is not None
    assert demandes == ["G466", "G46"]
    assert (s.code, s.dernier_mois) == ("G46", "2026-12")
    assert s.evolution_annuelle == pytest.approx(0.1)
    assert conjoncture.prix(client(tmp_path, repondre), "46.69B") is None


def test_evolution_refusee_sans_deux_ans() -> None:
    serie = Serie(libelle="x", source="x", code="x", valeurs={"2026-01": 1.0})
    assert serie.evolution_annuelle is None


@pytest.fixture
def fichier_rome(tmp_path: Path) -> Path:
    chemin = tmp_path / "rome.zip"
    chemin.write_bytes(
        archive(
            version__txt="Numero de version : 63",
            unix_referentiel_code_rome_v463_utf8__csv="code_rome,libelle_rome\nM1101,Acheteur\n"
            "E1409,Acheteur média\n",
            unix_referentiel_appellation_v463_utf8__csv="libelle_appellation_court,code_rome\n"
            "Acheteur / Acheteuse d'espaces affichage,E1409\nAcheteur / Acheteuse,M1101\n",
        )
    )
    return chemin


def test_metier_exact_avant_metier_voisin(fichier_rome: Path) -> None:
    assert rome.metiers_proches(fichier_rome, "Acheteuse")[0].code == "M1101"
    assert rome.metiers_proches(fichier_rome, "Astronaute") == []


# --- Canada


def test_societe_federale(tmp_path: Path) -> None:
    fiche = {
        "corporationId": "1007",
        "status": "Actif",
        "act": "LCSA",
        "corporationNames": [
            {"CorporationName": {"name": "Ancien", "current": False}},
            {"CorporationName": {"name": "Actuel", "current": True}},
        ],
        "adresses": [{"address": {"city": "OTTAWA", "provinceCode": "ON", "current": True}}],
        "annualReturns": [{"annualReturn": {"yearOfFiling": "2025"}}],
    }
    s = entreprises.lire_societe(client(tmp_path / "a", rend([None, fiche])), "1007")
    assert (s.nom, s.province, s.dernier_rapport_annuel) == ("Actuel", "ON", 2025)
    with pytest.raises(ErreurSource, match="Aucune société"):
        entreprises.lire_societe(client(tmp_path / "b", rend(["inconnu", "inconnu"])), "9")


def test_contrats_ecarte_homonymes_et_modifications(tmp_path: Path) -> None:
    def ligne(nom: str, numero: str, valeur: str, jour: str = "2025-05-01") -> dict[str, Any]:
        return {
            "vendor_name": nom, "procurement_id": numero, "reference_number": "r",
            "contract_value": valeur, "contract_date": jour, "owner_org": "min",
        }  # fmt: skip

    lignes = [
        ligne("Boreal Outils Inc.", "1", "100.0"),
        ligne("BORÉAL OUTILS INC", "1", "250.0"),  # modification du même contrat
        ligne("Outils du Boreal", "2", "999.0"),
        ligne("Boreal Outils Inc.", "3", "50.0", "2001-01-01"),
    ]
    c = client(tmp_path, rend({"result": {"total": 4, "records": lignes}}))
    r = contrats.lire_contrats(c, "Boréal Outils", date(2024, 1, 1))
    assert (r.nombre, r.total) == (1, 250.0)


def test_quebec_ne_garde_que_les_societes_actives(tmp_path: Path) -> None:
    entete = (
        "NEQ,COD_INTVAL_EMPLO_QUE,COD_STAT_IMMAT,COD_FORME_JURI,COD_ACT_ECON_CAE,"
        "ADR_DOMCL_LIGN2_ADR,DAT_IMMAT,IND_FAIL\n"
    )
    lignes = [
        "1,F,IM,CIE,5311,Laval,2001-01-01,N",
        "2,F,RO,CIE,5311,Laval,2001-01-01,N",  # radiée
        "3,F,IM,APE,5311,Laval,2001-01-01,N",  # association
        "4,B,IM,CIE,5311,Laval,2001-01-01,N",  # trop petite
        "5,F,IM,IND,5311,Laval,2001-01-01,N",  # personne seule
        "6,F,IM,CIE,2431,Laval,2001-01-01,N",  # autre activité
    ]
    fichier = tmp_path / "req.zip"
    fichier.write_bytes(
        archive(
            Entreprise__csv=entete + "\n".join(lignes),
            Nom__csv="NEQ,NOM_ASSUJ,STAT_NOM,TYP_NOM_ASSUJ\n1,Vieux nom,A,N\n1,Outils Laval,V,N\n",
            DomaineValeur__csv="TYP_DOM_VAL,COD_DOM_VAL,VAL_DOM_FRAN\nACT_ECON,5311,Gros\n",
        )
    )
    (e,) = quebec.chercher(fichier, ["5"])
    assert (e.neq, e.nom, e.activite, e.effectif) == ("1", "Outils Laval", "Gros", "100 à 249")
    with pytest.raises(ValueError, match="effectif"):
        quebec.chercher(fichier, effectifs=["Z"])


def test_pib_canadien_prend_l_industrie_la_plus_precise(tmp_path: Path) -> None:
    scian = "Système de classification des industries de l'Amérique du Nord (SCIAN)"
    colonnes = ["PÉRIODE DE RÉFÉRENCE", "Désaisonnalisation", "Prix", scian, "VALEUR"]
    lignes = [";".join(f'"{c}"' for c in colonnes)]
    for nom, valeur in (("Gros [41]", 1), ("Divers [418]", 2), ("Fabrication [31-33]", 3)):
        cellules = ["2026-10", "Désaisonnalisées au taux annuel", "Dollars enchaînés", nom, valeur]
        lignes.append(";".join(f'"{c}"' for c in cellules))
    contenu = archive(**{"36100434__csv": "\n".join(lignes)})
    c = client(tmp_path, lambda _: httpx.Response(200, content=contenu))
    for demande, attendu in (("4182", "418"), ("415", "41"), ("332", "31-33")):
        assert conjoncture_canada.activite(c, demande).code == attendu
    with pytest.raises(ErreurSource, match="aucune série"):
        conjoncture_canada.activite(c, "62")


def test_offres_d_emploi(tmp_path: Path) -> None:
    colonnes = [
        "Code CNP 2021", "Code CNP21 nom", "Provinces/Territoires", "Nombre de postes vacants",
        "Salaire par", "Salaire Minimum", "Salaire Maximum",
    ]  # fmt: skip
    lignes = [
        colonnes,
        ["14200", "Commis", "Québec", "2", "Heure", "20", "30"],
        ["14200", "Commis", "Québec", "1", "Année", "50000", ""],
        ["14200", "Commis", "Ontario", "1", "Heure", "40", ""],
        ["14400", "Expéditeurs", "Québec", "9", "Heure", "10", "10"],
    ]
    fichier = tmp_path / "offres"
    fichier.write_bytes("\n".join("\t".join(x) for x in lignes).encode("utf-16"))
    m = emplois.marche(fichier, "14200", "Québec")
    assert (m.offres, m.postes, m.salaire_horaire_median, m.salaires_lus) == (2, 3, 25.0, 1)


def test_rien_de_personnel_dans_les_reponses(tmp_path: Path) -> None:
    """L'employeur, les administrateurs et les dirigeants ne sortent pas des connecteurs."""
    for modele in (entreprises.SocieteFederale, quebec.EntrepriseQuebec, emplois.MarcheDuTravail):
        champs = json.dumps(list(modele.model_fields))
        assert not any(x in champs for x in ("administrateur", "dirigeant", "employeur", "rue"))
