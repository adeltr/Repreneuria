"""E4 de bout en bout sur `negoce`, avec les réponses enregistrées d'un vrai modèle.

Les réponses viennent de Qwen3-4B (Apache 2.0), un petit modèle qui tourne sans carte
graphique. Le test vérifie la chaîne et les seuils de la fiche E4, pas un modèle précis.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.evaluation import Evaluation, evaluer
from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere
from repreneuria.apres_rachat.remplissage import Bilan, DejaRemplie, remplir
from repreneuria.apres_rachat.revue.service import Revue
from repreneuria.apres_rachat.systemes import mesures_de_dependance
from repreneuria.apres_rachat.tables import Contradiction
from repreneuria.apres_rachat.textes import normaliser
from repreneuria.cli_ontologie import rendre_evaluation
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    ENTITES,
    Affectation,
    Indicateur,
    Personne,
    Role,
    Tache,
)
from repreneuria.donnees.synthetique.generation import charger_entreprise_de_test

NEGOCE = Path(__file__).parents[2] / "donnees_test/negoce"
Rempli = tuple[UUID, Bilan, TransportFactice]


@pytest.fixture(scope="module")
def verite() -> dict[str, Any]:
    contenu: dict[str, Any] = json.loads((NEGOCE / "verite.json").read_text("utf-8"))
    return contenu


@pytest.fixture(scope="module")
def rempli(moteur: Engine) -> Rempli:
    reponses = json.loads((NEGOCE / "reponses_modele.json").read_text("utf-8"))
    transport = TransportFactice(reponses)
    with Session(moteur) as session:
        identifiant, _, _ = charger_entreprise_de_test(session, NEGOCE)
        client = ClientModele(transport, "factice", lambda _: None)
        bilan = remplir(session, Depot(session, identifiant), client, AnnuaireEphemere())
    return identifiant, bilan, transport


@pytest.fixture
def session(moteur: Engine) -> Iterator[Session]:
    with Session(moteur) as s:  # rien n'est enregistré : chaque test repart du même état
        yield s


@pytest.fixture
def depot(session: Session, rempli: Rempli) -> Depot:
    return Depot(session, rempli[0])


@pytest.fixture
def evaluation(depot: Depot, verite: dict[str, Any]) -> Evaluation:
    return evaluer(depot, verite)


def test_les_quatre_sources_proposent_des_faits(depot: Depot) -> None:
    faits = [f for table in ENTITES for f in depot.lister(table)]
    assert {f.source.split(":")[0] for f in faits} == {
        "document",
        "entretien",
        "questionnaire",
        "systeme",
    }
    assert {f.statut for f in faits} == {"propose"}


def test_aucun_nom_n_est_envoye_au_modele(rempli: Rempli, verite: dict[str, Any]) -> None:
    envoye = normaliser(" ".join(m["content"] for appel in rempli[2].recus for m in appel))
    assert len(rempli[2].recus) > 60
    for nom in verite["noms_fictifs"].values():
        for mot in normaliser(nom).split():
            assert f" {mot} " not in f" {envoye} ".replace(",", " ").replace(".", " "), mot


def test_seuils_de_la_fiche(evaluation: Evaluation) -> None:
    rappels = {n.objet: n.rappel for n in evaluation.notes}
    assert rappels["Rôles"] >= 0.80
    assert rappels["Outils"] >= 0.80
    assert rappels["Tâches"] >= 0.70
    # Sans le questionnaire, qui cite les tâches mot pour mot
    lues = {n.objet: n.rappel for n in evaluation.extraction}
    assert lues["Tâches lues dans les deux"] >= 0.70


def test_le_rapport_du_depot_est_a_jour(evaluation: Evaluation) -> None:
    """Sinon : `repreneuria ontologie remplir negoce`, puis `evaluer negoce`."""
    rapport = (NEGOCE / "rapports/ontologie.md").read_text("utf-8")
    # Les listes qui suivent n'ont pas d'ordre garanti
    assert (
        rapport.split("## Manquants")[0] == rendre_evaluation(evaluation).split("## Manquants")[0]
    )


def test_contradictions_volontaires(depot: Depot) -> None:
    ouvertes = depot.lister(Contradiction)

    def objets(type_c: str) -> str:
        return " ; ".join(c.objet for c in ouvertes if c.type == type_c)

    assert "Saisir les commandes" in objets("duree")  # C1
    assert "Gestionnaire de stock" in objets("rattachement")  # C2
    assert "Chiffrer et rédiger les devis" in objets("volume")  # C3
    assert "Commercial itinérant" in objets("fiche_de_poste")  # C4
    assert objets("dispersion") == (  # C5, et elle seule
        "Le rôle « Commercial itinérant » recouvre des réalités différentes"
    )


def test_aucun_resultat_sous_cinq_repondants(depot: Depot) -> None:
    roles = {r.id: r for r in depot.lister(Role)}
    issues = [a for a in depot.lister(Affectation) if a.source.startswith("questionnaire:")]
    assert issues
    # 80 % des salariés répondent : il en faut au moins six pour cinq réponses
    assert all(a.role_id and roles[a.role_id].effectif >= 6 for a in issues)


def test_indicateurs_relies_au_gabarit(depot: Depot, verite: dict[str, Any]) -> None:
    par_code = {i.code_metrique: i.valeur for i in depot.lister(Indicateur) if i.code_metrique}
    assert {"DSO", "QUOTE_WIN_RATE", "STOCK_TURN", "REPEAT_ORDER_SHARE"} <= set(par_code)
    mesures = verite["mesures"]
    assert par_code["DSO"] == pytest.approx(mesures["delai_moyen_reglement_jours"], rel=0.01)
    assert par_code["QUOTE_WIN_RATE"] == pytest.approx(
        mesures["taux_transformation_devis"], rel=0.01
    )


def test_la_dependance_est_mesuree(session: Session, depot: Depot) -> None:
    mesures = mesures_de_dependance(session, depot)
    assert mesures.part_trois_premiers_clients == pytest.approx(0.23, abs=0.001)
    assert mesures.part_suivie_par_une_personne is not None
    assert mesures.part_taches_a_personne_unique is not None


def test_remplir_deux_fois_est_refuse(session: Session, depot: Depot) -> None:
    client = ClientModele(TransportFactice({}), "factice", lambda _: None)
    with pytest.raises(DejaRemplie):
        remplir(session, depot, client, AnnuaireEphemere())


def test_apres_revue_complete_le_controle_passe(
    session: Session, depot: Depot, verite: dict[str, Any]
) -> None:
    """Un relecteur qui connaît l'entreprise passe toute la file, par les actions de la page."""
    revue = Revue(session, depot)
    assert revue.controle(inclure_proposes=False)  # rien n'est validé : le contrôle échoue
    noms = {r["cle"]: r["intitule"] for r in verite["role"]}
    parts = {a["tache"]: a["part_temps"] for a in verite["affectation"]}
    vraies = {(noms[t["role"]], t["libelle"]): parts[t["cle"]] for t in verite["tache"]}
    roles = {r.id: r for r in depot.lister(Role)}

    for type_fait in ("compte", "role", "personne", "unite", "processus", "outil"):
        for e in revue.file(type_fait):
            revue.valider(e.fait, "relecteur")
    vues = set()
    for tache in depot.lister(Tache):
        role = roles[tache.role_id].intitule if tache.role_id else ""
        cle = (role, tache.libelle)
        if cle not in vraies or cle in vues:
            revue.rejeter(tache, "relecteur")
            continue
        vues.add(cle)
        revue.valider(tache, "relecteur")
        revue.corriger_temps(tache, vraies[cle], "relecteur")
    compte = next(t.compte_id for t in depot.lister(Tache) if t.compte_id)
    for role, libelle in set(vraies) - vues:
        role_id = next(i for i, r in roles.items() if r.intitule == role)
        ajoutee = Tache(libelle=libelle, role_id=role_id, compte_id=compte)
        revue.ajouter(ajoutee, "relecteur")
        revue.corriger_temps(ajoutee, vraies[role, libelle], "relecteur")
    for c in revue.contradictions():
        revue.trancher(c, "Vu avec le responsable", "relecteur")

    assert revue.controle(inclure_proposes=False) == []
    assert revue.file("tache") == []
    session.rollback()


def test_la_direction_est_pseudonymisee(depot: Depot) -> None:
    personnes = depot.lister(Personne)
    assert 7 <= len(personnes) <= 12
    assert any(p.est_personne_cle for p in personnes)
