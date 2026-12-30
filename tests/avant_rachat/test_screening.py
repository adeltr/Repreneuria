import json
import re
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.avant_rachat import screening as sc
from repreneuria.avant_rachat.dependance import MesuresDependance
from repreneuria.avant_rachat.finance import ebitda_normatif
from repreneuria.avant_rachat.format import nombres_inconnus
from repreneuria.avant_rachat.intelligence import Intelligence
from repreneuria.avant_rachat.rapport import rediger_synthese, rendre
from repreneuria.avant_rachat.simulation import DEPENDANCE, IA
from repreneuria.coeur.modeles.client import ClientModele, ErreurModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Compte, Entreprise, MetriqueEntree, Moat
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.donnees.reel.entreprises import lire_fiche
from tests.avant_rachat.outils import TROIS_ANS, comptes

RACINE = Path(__file__).parents[2]
JOUR = date(2025, 6, 1)
CIBLE = sc.Cible(nom="Essai", siren=None, secteur="distribution", code_naf="46.69B")
VIDE = Intelligence(situation=(), marche_local=(), signaux=(), conjoncture=(), pairs=None)


def evaluer(analyste: str | None = "analyste", **champs: Any) -> sc.Screening:
    exercices = champs.pop("exercices", TROIS_ANS)
    # Multiple de 5, pour des calculs à la main plus simples
    champs["ajustements"] = {
        "multiple_entree": 5,
        "multiple_sortie": 5,
        **champs.get("ajustements", {}),
    }
    return sc.evaluer(CIBLE, exercices, "essai", VIDE, JOUR, analyste, **champs)


SCREENING = evaluer()


def test_moic_calcule_a_la_main() -> None:
    m = SCREENING.moic
    assert m is not None
    # EBITDA 100 000 ; prix 500 000 ; dette 250 000 ; fonds propres 250 000
    assert m.fonds_propres == pytest.approx(250_000)
    # 100 000 - 15 000 - 12 500 d'intérêts - 25 % x 72 500
    assert m.flux_annuel == pytest.approx(54_375)
    assert m.prix_des_titres == pytest.approx(460_000)
    ia = SCREENING.potentiel.gain_net["central"]
    perte = SCREENING.dependance.perte["central"]
    # Sans croissance, seule la baisse de chiffre d'affaires allège les créances clients :
    # perte x 36,5 / 365
    ebitda = 100_000 + ia - perte
    dette = 250_000 - 5 * 54_375 - perte * 0.1
    assert m.moic["central"] == pytest.approx((ebitda * 5 - dette) / 250_000)
    assert m.moic["bas"] < m.moic["central"] < m.moic["haut"]


def test_decomposition() -> None:
    m = SCREENING.moic
    assert m is not None
    apports = {c.libelle: c.moic for c in m.decomposition}
    assert sum(apports.values()) == pytest.approx(m.moic["central"])
    assert apports["Mise de départ"] == pytest.approx(1)
    assert apports["Désendettement"] == pytest.approx(5 * 54_375 / 250_000)
    assert apports["Croissance"] == pytest.approx(0)  # aucun pair : croissance nulle
    assert apports["Gain IA"] > 0 > apports["Perte liée à la dépendance"]
    assert m.moic_sans_ia == pytest.approx(m.moic["central"] - apports["Gain IA"])


def test_sensibilite() -> None:
    m = SCREENING.moic
    assert m is not None
    grille = {(x.multiple_entree, x.part_du_potentiel_ia): x.moic for x in m.sensibilite}
    assert grille[5, 1] == pytest.approx(m.moic["central"])
    assert grille[5, 0] == pytest.approx(m.moic_sans_ia)
    assert grille[4, 1] > grille[5, 1] > grille[6, 1]


@pytest.mark.parametrize("analyste", [None, "", "  "])
def test_sans_validation_aucune_simulation(analyste: str | None) -> None:
    with pytest.raises(sc.LeviersNonValides, match="Simulation refusée") as erreur:
        evaluer(analyste)
    assert {x.id for x in erreur.value.leviers} == {IA, DEPENDANCE}
    assert {x.statut for x in erreur.value.leviers} == {"hypothese"}


def test_hypotheses_de_l_analyste() -> None:
    m = evaluer(ajustements={"multiple_entree": 4, "multiple_sortie": 4, "duree": 3}).moic
    assert m is not None
    assert (m.hypotheses.multiple_entree, m.hypotheses.duree) == (4, 3)
    trop = evaluer(ajustements={"dette": 500_000})
    assert trop.moic is None
    assert "dette couvre tout le prix" in rendre(trop)


def test_ebitda_negatif() -> None:
    s = evaluer(exercices=[comptes(n641=300_000)])
    assert s.moic is None
    assert "MOIC non calculable" in s.verdict[0]
    assert "EBITDA négatif" in s.risques[0]
    assert "Non calculable" in rendre(s)


def test_marge_trop_faible_pour_un_multiple() -> None:
    """Cas Ober : un EBITDA presque nul donnait un MOIC flatteur, porté par la seule IA."""
    faible = comptes(n641=205_000, n10=900_000)  # EBITDA de 15 000, soit 1,5 %
    s = evaluer(exercices=[faible])
    assert s.moic is None
    assert "inférieur à 2 % du chiffre d'affaires" in s.verdict[0]
    assert "Capitaux propres des comptes : 900\u202fk€" in s.verdict[1].replace(" k€", "\u202fk€")
    normal = evaluer(exercices=[faible], retraitements=[ebitda_normatif(90_000, [faible])])
    assert normal.finance.ebitda_retraite == pytest.approx(90_000)
    assert normal.moic is not None


def test_dette_superieure_au_prix() -> None:
    s = evaluer(exercices=[comptes(n164=700_000)])
    assert s.moic is None
    assert "les titres ne valent rien" in s.verdict[0]


def test_filiales_signalees() -> None:
    s = evaluer(exercices=[comptes(n26=150_000)])
    assert any("ne montrent pas le groupe" in r for r in s.risques)


def test_prix_peu_credible() -> None:
    s = evaluer(exercices=[comptes(n10=900_000)])
    assert any("Prix peu crédible" in r for r in s.risques)


def test_these_qui_ne_tient_que_par_l_ia() -> None:
    # EBITDA de 50 000, entièrement absorbé par les investissements : aucun désendettement
    faible = comptes(n607=380_000, n61=50_000, n641=440_000, n6811=50_000)
    mesures = MesuresDependance(
        part_trois_premiers_clients=0.1,
        part_suivie_par_une_personne=0.2,
        part_recurrente=0.8,
        part_processus_ecrits=0.8,
        part_taches_a_personne_unique=0.2,
        part_fonctions_avec_second=0.8,
    )
    s = evaluer(exercices=[faible], mesures=mesures, ajustements={"dette": 0})
    assert s.moic is not None
    assert s.moic.moic_sans_ia < 1 <= s.moic.moic["central"]
    assert any("Sans gain IA, le capital est perdu" in x for x in s.risques)


def test_marge_exposee_selon_le_secteur() -> None:
    generique = CIBLE.model_copy(update={"secteur": "generic"})
    s = sc.evaluer(generique, TROIS_ANS, "essai", VIDE, JOUR, "analyste")
    # Valeur ajoutée 280 000 au lieu de 400 000 de marge brute
    assert s.dependance.perte["central"] == pytest.approx(280_000 * 0.15 * 0.7 * 0.3)


def test_un_seul_calcul_de_moic() -> None:
    """Règle 6 : la formule du MOIC n'existe que dans le pont des gabarits."""
    formule = re.compile(r"EQUITY_EXIT\W+/\W+EQUITY_ENTRY|EQUITY_EXIT / EQUITY_ENTRY")
    sources = (RACINE / "src").rglob("*.py")
    trouves = [f.name for f in sources if formule.search(f.read_text("utf-8"))]
    assert trouves == ["commun.py"]


def test_tout_montant_du_rapport_est_dans_les_donnees() -> None:
    rapport = rendre(SCREENING)
    montants = re.findall(r"-?\d[\d\u202f]*(?:,\d+)?(?: k€|x| %)", rapport)
    assert len(montants) > 80
    assert nombres_inconnus(" ; ".join(montants), SCREENING.model_dump()) == []


def test_sans_data_room_des_questions_et_pas_de_note() -> None:
    rapport = rendre(SCREENING)
    assert re.search(r"\| Données \| — \| à confirmer", rapport)
    assert "Quelles données un concurrent ne peut-il pas obtenir" in rapport
    assert "Hypothèse non validée sur un cas réel" in rapport


def synthese(texte: str) -> sc.Screening:
    transport = TransportFactice({"synthese": [json.dumps({"texte": texte})]})
    return rediger_synthese(ClientModele(transport, "factice", lambda _: None), SCREENING)


def test_synthese_du_modele_controlee() -> None:
    assert SCREENING.moic
    moic = f"{SCREENING.moic.moic['central']:.2f}x".replace(".", ",")
    s = synthese(f"Le MOIC central est de {moic}.")
    assert f"est de {moic}" in rendre(s)
    for faux in ("Le MOIC est de 9,87x.", "Le chiffre d'affaires est de 1 234 k€.", "Marge : 71 %"):
        with pytest.raises(ErreurModele, match="absents des données"):
            synthese(faux)


def test_enregistrement_en_base(moteur: Engine) -> None:
    with Session(moteur) as session:
        entreprise = Entreprise(nom="E", secteur="distribution")
        session.add(entreprise)
        session.flush()
        depot = Depot(session, entreprise.id)
        sc.enregistrer(depot, SCREENING, TROIS_ANS)
        assert {c.exercice for c in depot.lister(Compte)} == {2022, 2023, 2024}
        entrees = {m.code: (m.valeur, m.statut) for m in depot.lister(MetriqueEntree)}
        assert entrees["OPEX"] == (300_000, "propose")
        assert depot.lister(Moat) == []  # aucun pair, donc aucune note fondée
        assert isinstance(entreprise.id, UUID)


# --- Avec intelligence externe, sur des réponses au format réel


def brute(siren: str, **champs: Any) -> dict[str, Any]:
    base = {
        "siren": siren,
        "nom_complet": f"E{siren}",
        "siege": {"departement": "69"},
        "activite_principale": "46.69B",
        "categorie_entreprise": "ETI",
        "etat_administratif": "A",
        "date_creation": "2022-01-01",
        "dirigeants": [{"siren": "000000099", "qualite": "Président"}],
    }
    return {**base, **champs}


def test_screening_avec_sources_externes(tmp_path: Path) -> None:
    pairs = [f"{i:09d}" for i in range(1, 22)]  # la cible 000000001 en fait partie

    def repondre(requete: httpx.Request) -> httpx.Response:
        p = requete.url.params
        if "decp" in requete.url.path:
            return httpx.Response(200, json={"results": [], "total_count": 0})
        if requete.url.host == "ec.europa.eu":
            return httpx.Response(500)  # une source en panne n'empêche pas le rapport
        if "recherche" in requete.url.host:
            if "q" in p:
                resultats = [brute("000000001")]
            elif p["etat_administratif"] == "C":
                resultats = [brute("000000050", date_fermeture="2024-01-01")]
            else:
                resultats = [brute(s) for s in pairs]
            corps: dict[str, Any] = {
                "results": resultats,
                "total_results": len(resultats),
                "total_pages": 1,
            }
        elif "bodacc" in requete.url.host:
            annonce = {
                "id": "A1",
                "dateparution": "2023-05-05",
                "familleavis": "collective",
                "familleavis_lib": "Procédures collectives",
            }
            lignes = [annonce] if "000000099" in p["where"] else []
            corps = {"results": lignes, "total_count": len(lignes)}
        else:
            assert "000000001" not in p["where"]  # la cible n'est pas son propre pair
            lignes = [
                {
                    "siren": s,
                    "date_cloture_exercice": f"{annee}-12-31",
                    "chiffre_d_affaires": 1000 * (1.02 if annee == 2024 else 1),
                    "marge_brute": 300,
                    "ebe": 10 * int(s),
                    "resultat_net": 1,
                    "credit_clients_jours": 60,
                    "credit_fournisseurs_jours": 60,
                    "rotation_des_stocks_jours": 60,
                    "autonomie_financiere": 30,
                }
                for s in re.findall(r'"(\d{9})"', p["where"])
                for annee in (2024, 2023)
            ]
            corps = {"results": lignes, "total_count": len(lignes)}
        return httpx.Response(200, text=json.dumps(corps))

    client = ClientExterne(
        lire_registre(),
        tmp_path,
        client=httpx.Client(transport=httpx.MockTransport(repondre)),
        attendre=lambda _: None,
    )
    fiche = lire_fiche(client, "000000001")
    s = sc.evaluer(CIBLE, TROIS_ANS, "essai", None, JOUR, "analyste", client=client, fiche=fiche)
    pairs_lus = s.intelligence.pairs
    assert pairs_lus is not None
    assert (pairs_lus.effectif, pairs_lus.exploitables, pairs_lus.elargi) == (20, 20, False)
    assert pairs_lus.croissance_mediane == pytest.approx(0.02)
    assert s.moic is not None
    assert s.moic.hypotheses.croissance["central"] == pytest.approx(0.02)
    rapport = rendre(s)
    assert "20 recensées, 20 aux chiffres publics" in rapport
    assert "| Marchés publics gagnés en 3 ans | 0 |" in rapport
    assert "Procédures collectives : sa mandataire 000000099" in rapport
    assert "| Cessées depuis 5 ans | 1 | calculé | recherche-entreprises | 2025-06-01 |" in rapport
    assert any("groupe (catégorie ETI)" in r for r in s.risques)
    for constat in (*s.intelligence.situation, *s.intelligence.marche_local):
        assert constat.source
        assert constat.jour


# --- Rapport de l'entreprise de test, tel qu'il est dans le dépôt


def test_rapport_de_negoce() -> None:
    dossier = RACINE / "donnees_test/negoce/rapports"
    s = sc.Screening.model_validate_json((dossier / "screening.json").read_text("utf-8"))
    assert rendre(s) == (dossier / "screening.md").read_text("utf-8")
    assert s.moic is not None
    concentration = next(x for x in s.dependance.lignes if x.critere == "concentration")
    assert concentration.degre == pytest.approx(0.46, abs=1e-3)  # 23 % / 50 %
    assert s.dependance.part_par_defaut == pytest.approx(0.6)
