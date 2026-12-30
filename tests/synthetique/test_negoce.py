"""Cohérence de l'entreprise de test, telle qu'elle est dans le dépôt."""

import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.chargement import charger
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Compte, Role, Tache
from repreneuria.coeur.organisation.valorisation import donnees_de_valeur
from repreneuria.coeur.valeur.controle import controler
from repreneuria.coeur.valeur.cout import couts_des_taches
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.donnees.synthetique.generation import (
    SECTIONS_HORS_ONTOLOGIE,
    charger_entreprise_de_test,
    fabriquer,
)
from repreneuria.donnees.synthetique.profil import lire_profil
from repreneuria.donnees.systemes.correspondance import lire_correspondance
from repreneuria.donnees.systemes.lecture import lire_export
from repreneuria.donnees.systemes.tables import Document, Enregistrement

NEGOCE = Path(__file__).parents[2] / "donnees_test/negoce"
PROFIL = lire_profil(NEGOCE / "profil.yaml")
VERITE: dict[str, Any] = json.loads((NEGOCE / "verite.json").read_text("utf-8"))
MESURES = VERITE["mesures"]


@pytest.fixture(scope="module")
def exports() -> dict[str, list[dict[str, Any]]]:
    correspondance = lire_correspondance(NEGOCE / "exports/correspondance.yaml")
    lectures = [lire_export(NEGOCE / "exports", e) for e in correspondance.exports]
    assert not [r for x in lectures for r in x.rejets]
    return {x.export.type: list(x.lignes) for x in lectures}


def test_les_fichiers_du_depot_sont_ceux_du_generateur() -> None:
    """Reproductible, et personne n'a modifié à la main un fichier généré."""
    for nom, contenu in fabriquer(NEGOCE).items():
        assert (NEGOCE / nom).read_text("utf-8") == contenu, nom


def test_rien_d_oublie_ni_de_trop_gros() -> None:
    fichiers = {str(p.relative_to(NEGOCE)) for p in NEGOCE.rglob("*") if p.is_file()}
    a_la_main = {f for f in fichiers if f.startswith("documents/ecrits/")}
    a_la_main |= {"SOURCE.md", "profil.yaml", "defauts.md"}
    a_la_main |= {"exports/balance.csv", "exports/correspondance.yaml"}
    # Produits par `screening`, contrôlés dans tests/avant_rachat.
    a_la_main |= {"rapports/screening.json", "rapports/screening.md"}
    # Réponses d'un vrai modèle et notes d'E4, contrôlées dans tests/apres_rachat.
    a_la_main |= {"reponses_modele.json", "rapports/ontologie.md"}
    # E5 : notes de MOAT de l'analyste, réponses du modèle et dossier de design.
    a_la_main |= {"moats.yaml", "reponses_design.json"} & fichiers
    a_la_main |= {f for f in fichiers if f.startswith(("rapports/design/", "sops/"))}
    assert fichiers == a_la_main | set(fabriquer(NEGOCE))
    assert max(p.stat().st_size for p in NEGOCE.rglob("*") if p.is_file()) < 5_000_000
    assert 40 <= sum(f.startswith("documents/") for f in fichiers) <= 60


def test_la_verite_se_rapproche_des_comptes(moteur: Engine) -> None:
    ontologie = {k: v for k, v in VERITE.items() if k not in SECTIONS_HORS_ONTOLOGIE}
    with Session(moteur) as session:
        depot = Depot(session, charger(session, ontologie))
        assert len(depot.lister(Role)) == 32
        assert len(depot.lister(Tache)) == 89
        donnees = donnees_de_valeur(depot)
        controler(donnees, couts_des_taches(donnees), parametres_de_depart())


def test_exports_rapproches_des_comptes(exports: dict[str, list[dict[str, Any]]]) -> None:
    comptes = {c["numero_pcg"]: c["montant"] for c in exports["comptes"] if c["exercice"] == 2024}
    ventes = comptes["707"] + comptes["706"]
    for type_export in ("factures", "commandes"):
        assert sum(x["montant"] for x in exports[type_export]) == pytest.approx(ventes, abs=0.01)
    assert sum(x["valeur"] for x in exports["stocks"]) == pytest.approx(comptes["37"], abs=0.01)
    masse = sum(x["cout_charge"] for x in exports["paie"])
    assert masse == pytest.approx(comptes["641"] + comptes["645"], abs=1)
    assert sum(x["effectif"] for x in exports["paie"]) == 122


def test_les_mesures_se_retrouvent_dans_les_exports(
    exports: dict[str, list[dict[str, Any]]],
) -> None:
    par_client: dict[str, float] = defaultdict(float)
    for f in exports["factures"]:
        par_client[f["client"]] += f["montant"]
    total = sum(par_client.values())
    premiers = Counter(par_client).most_common(3)
    assert {c for c, _ in premiers} == {"C0001", "C0002", "C0003"}
    assert sum(m for _, m in premiers) / total == pytest.approx(0.23, abs=1e-4)
    assert MESURES["part_trois_premiers_clients"] == pytest.approx(0.23, abs=1e-4)

    reglees = [f for f in exports["factures"] if "reglee_le" in f]
    assert len(reglees) / len(exports["factures"]) > 0.95
    retard = statistics.mean((f["reglee_le"] - f["echeance"]).days for f in reglees)
    assert retard > 20  # défaut D6

    devis = exports["devis"]
    attente = statistics.mean((d["date"] - d["demande_le"]).days for d in devis)
    assert attente == pytest.approx(MESURES["delai_moyen_reponse_devis_jours"], abs=1e-3)
    gagnes = sum(d["etat"] == "accepté" for d in devis) / len(devis)
    assert gagnes == pytest.approx(MESURES["taux_transformation_devis"], abs=1e-3)


def test_volumes_des_taches_et_des_exports(exports: dict[str, list[dict[str, Any]]]) -> None:
    frequences = {t["libelle"]: t["frequence_an"] for t in VERITE["tache"]}
    assert frequences["Saisir les commandes dans l'ERP"] == len(exports["commandes"])
    assert frequences["Chiffrer et rédiger les devis"] == len(exports["devis"])


def test_defauts_annonces_presents() -> None:
    subordonnes = Counter[str]()
    for role in PROFIL.roles.values():
        if role.superieur:
            subordonnes[role.superieur] += role.effectif
    assert subordonnes["chef_depot_sud"] == 36  # D3
    ecrits = [p[2] for p in PROFIL.processus.values()]
    assert (sum(ecrits), len(ecrits)) == (7, 21)  # D4
    durees = {t["libelle"]: t["duree_min"] for t in VERITE["tache"]}
    assert durees["Saisir les commandes dans l'ERP"] == pytest.approx(19.2)  # C1
    procedures = "".join(p.read_text("utf-8") for p in NEGOCE.rglob("procedures/*.md"))
    assert "8 minutes par commande" in procedures
    reels = {c: r.superieur for c, r in PROFIL.roles.items()}
    assert all(reels[c] != ancien for c, ancien in PROFIL.ancien_organigramme.items())  # C2


def test_questionnaire() -> None:
    with (NEGOCE / "questionnaire.csv").open(encoding="utf-8") as fichier:
        lignes = list(csv.DictReader(fichier, delimiter=";"))
    totaux = Counter[tuple[str, str]]()
    visites = defaultdict(list)
    for x in lignes:
        part = int(x["Part du temps (%)"])
        totaux[x["Emploi"], x["Répondant"]] += part
        visites[x["Tâche"]].append(part)
    assert set(totaux.values()) == {100}

    def dispersion(tache: str) -> float:
        return statistics.stdev(visites[tache]) / statistics.mean(visites[tache])

    # C5 : les commerciaux répondent de façon bien plus dispersée que les préparateurs
    assert dispersion("Prospecter de nouveaux clients") > 3 * dispersion("Contrôler les colis")


def test_noms_fictifs_a_pseudonymiser() -> None:
    assert len(VERITE["noms_fictifs"]) == len(list((NEGOCE / "entretiens").glob("*.md"))) == 30
    for cle, nom in VERITE["noms_fictifs"].items():
        assert nom in (NEGOCE / f"entretiens/{cle}.md").read_text("utf-8")


def test_chargement_sans_la_verite(moteur: Engine) -> None:
    with Session(moteur) as session:
        identifiant, _, documents = charger_entreprise_de_test(session, NEGOCE)
        depot = Depot(session, identifiant)
        assert depot.lister(Role) == depot.lister(Tache) == []
        comptes = depot.lister(Compte)
        assert {c.exercice for c in comptes} == {2022, 2023, 2024}
        assert {(c.statut, c.source) for c in comptes} == {("propose", "systeme:balance")}
        textes = depot.lister(Document)
        assert len(textes) == documents >= 70
        assert not [d.nom for d in textes if "verite" in d.nom or "defauts" in d.nom]
        requete = (
            select(Enregistrement.type, func.count())
            .where(Enregistrement.entreprise_id == identifiant)
            .group_by(Enregistrement.type)
        )
        nombres = {t: n for t, n in session.execute(requete)}
        assert (nombres["commandes"], nombres["devis"], nombres["paie"]) == (18_000, 9_000, 32)
        premiere = session.scalars(
            select(Enregistrement).where(
                Enregistrement.entreprise_id == identifiant,
                Enregistrement.type == "commandes",
                Enregistrement.rang == 1,
            )
        ).one()
        assert premiere.donnees["numero"] == "CD000001"
