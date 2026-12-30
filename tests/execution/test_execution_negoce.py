"""E7 de bout en bout sur `negoce` : les trois SOPs, l'écran, la valeur et le MOIC."""

import re
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.revue.app import creer_app
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.valeur.parametres import SCENARIOS, parametres_de_depart
from repreneuria.design_orga.dossier import Atelier as AtelierDesign
from repreneuria.execution.essai.pieces import GENERATEURS
from repreneuria.execution.essai.simulation import ModeleSimule, connecteurs, vider_la_file
from repreneuria.execution.mesure.service import (
    mesurer_etapes,
    proposer_recalibrage,
    valeur_realisee,
)
from repreneuria.execution.moteur.lanceur import Atelier, deposer, etats, traiter, version_active
from repreneuria.execution.tables import ActionFaite, DemandeValidation, Execution
from repreneuria.execution.validation.pages import brancher
from repreneuria.execution.validation.service import ouvertes
from repreneuria.sops.registre import RegistreSops
from repreneuria.sops.schema import lire_sop
from tests.sops.outils import preparer_negoce

ORIGINE = {"origin": "http://testserver"}
FOURNISSEURS = "payer-les-fournisseurs"


@pytest.fixture(scope="module")
def negoce(moteur: Engine, tmp_path_factory: pytest.TempPathFactory) -> UUID:
    identifiant = preparer_negoce(moteur, tmp_path_factory.mktemp("negoce"))
    with Session(moteur) as session:
        registre = RegistreSops(session, Depot(session, identifiant))
        for v in registre.dernieres():
            registre.valider(v, "essai")
        session.commit()
    return identifiant


def lancer(moteur: Engine, entreprise: UUID, nom: str, nombre: int, graine: int) -> Atelier:
    dossiers = {d.cle: d for d in GENERATEURS[nom](nombre, graine)}
    a = Atelier(moteur, entreprise, connecteurs(dossiers), ModeleSimule(dossiers, 0.03), "simule")
    with Session(moteur) as session:
        assert (
            deposer(session, entreprise, nom, [(c, d.piece) for c, d in dossiers.items()]) == nombre
        )
        session.commit()
        assert traiter(a, nom) == nombre
        vider_la_file(a, session, dossiers, nom)
    return a


@pytest.mark.parametrize("nom", list(GENERATEURS))
def test_les_trois_sops_tournent(moteur: Engine, negoce: UUID, nom: str) -> None:
    lancer(moteur, negoce, nom, 40, 1)
    with Session(moteur) as session:
        assert etats(session, negoce, nom) == {"terminee": 40}
        # Rien ne part au-dehors sans l'accord d'un humain sur ce dossier.
        envois = session.scalars(
            select(ActionFaite.execution_id)
            .join(Execution, Execution.id == ActionFaite.execution_id)
            .where(
                ActionFaite.entreprise_id == negoce,
                Execution.sop == nom,
                ActionFaite.action == "envoyer",
            )
        ).all()
        valides = set(
            session.scalars(
                select(DemandeValidation.execution_id).where(
                    DemandeValidation.entreprise_id == negoce,
                    DemandeValidation.statut.in_(("acceptee", "corrigee")),
                )
            )
        )
        assert set(envois) <= valides


def test_mille_dossiers_sans_perte_ni_doublon(moteur: Engine, negoce: UUID) -> None:
    nombre = 1000
    dossiers = {d.cle: d for d in GENERATEURS[FOURNISSEURS](nombre, 2)}
    lancer(moteur, negoce, FOURNISSEURS, nombre, 2)
    with Session(moteur) as session:
        lignes = session.execute(
            select(Execution.cle_dossier, Execution.etat, func.count(ActionFaite.id))
            .outerjoin(ActionFaite, ActionFaite.execution_id == Execution.id)
            .where(Execution.entreprise_id == negoce, Execution.cle_dossier.in_(dossiers))
            .group_by(Execution.cle_dossier, Execution.etat)
        ).all()
    assert len(lignes) == nombre
    for cle, etat, nb in lignes:
        assert etat == "terminee"
        # Seules les factures conformes sont enregistrées, une fois chacune.
        assert nb == (1 if dossiers[cle].verite["statut"] == "conforme" else 0), cle


def test_valeur_realisee_et_moic(moteur: Engine, negoce: UUID, tmp_path: Path) -> None:
    lancer(moteur, negoce, FOURNISSEURS, 60, 3)
    p = parametres_de_depart()
    with Session(moteur) as session:
        depot = Depot(session, negoce)
        sop = lire_sop(version_active(session, negoce, FOURNISSEURS).contenu)
        v = valeur_realisee(session, depot, sop, p)
        assert 0 < v.minutes_humaines < v.minutes_de_reference
        assert v.valeur_eur > 0
        r = proposer_recalibrage(mesurer_etapes(session, negoce, sop), v, p)
        assert 0 < r["part_liberee_mesuree"] < 1
        design = AtelierDesign(session, depot, tmp_path)
        prevu = design.moic_realise({})
        egal = design.moic_realise({sop.processus: v.prevue_an_eur})
        nul = design.moic_realise({sop.processus: 0.0})
        for s in SCENARIOS:
            assert nul.apres[s] < prevu.apres[s]
        assert egal.apres["central"] == pytest.approx(prevu.apres["central"], abs=0.005)


def test_parcours_dans_la_page_web(moteur: Engine, negoce: UUID) -> None:
    nom = "traiter-les-commandes"
    dossiers = {d.cle: d for d in GENERATEURS[nom](3, 9)}
    a = Atelier(moteur, negoce, connecteurs(dossiers), ModeleSimule(dossiers, 0), "simule")
    with Session(moteur) as session:
        deposer(session, negoce, nom, [(c, d.piece) for c, d in dossiers.items()])
        session.commit()
    traiter(a, nom)
    app = creer_app(moteur, negoce)
    brancher(app, a, simule=True)
    page = TestClient(app, headers=ORIGINE)
    for _ in range(40):  # chaque accord peut ouvrir la demande suivante
        with Session(moteur) as session:
            demandes = ouvertes(session, negoce)
        if not demandes:
            break
        d = demandes[0]
        assert str(d.id) in page.get("/validations").text
        ecran = page.get(f"/validations/{d.id}")
        assert ecran.status_code == 200
        ouvert = re.search(r'name="ouvert" value="([^"]+)"', ecran.text)
        assert ouvert
        for champ, valeur in {**d.contexte, **d.proposition}.items():
            if d.champs.get(champ) == "float" and valeur:
                assert f'value="{valeur:g}"'.replace(".", ",") in ecran.text or (
                    f'value="{valeur}"'.replace(".", ",") in ecran.text
                )
        donnees = {"auteur": "Ana", "action": "accepter", "ouvert": ouvert[1]}
        if d.genre == "humain":
            donnees |= {
                f"champ.{c}": t.split(" | ")[0] if "|" in t else "vu" for c, t in d.champs.items()
            }
        fait = page.post(f"/validations/{d.id}", data=donnees)
        assert "Décision enregistrée" in fait.text, fait.text[:3000]
    with Session(moteur) as session:
        assert etats(session, negoce, nom).keys() == {"terminee"}
        derniere = session.scalars(
            select(DemandeValidation).where(DemandeValidation.auteur == "Ana")
        ).first()
        assert derniere is not None
        assert derniere.minutes is not None
    tableau = page.get("/agents").text
    assert "Essai simulé" in tableau
    assert "Prévu" in tableau
    assert "Réalisé" in tableau
    assert "Potentiel non compté" in tableau
    arret = page.post("/agents/pause", data={"auteur": "Ana", "motif": "x", "action": "arreter"})
    assert "Relancer les agents" in arret.text
    page.post("/agents/pause", data={"auteur": "Ana", "action": "reprendre"})
