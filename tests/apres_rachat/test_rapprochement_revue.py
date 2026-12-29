"""Rapprochement puis revue humaine, sur une petite entreprise inventée."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.rapprochement import Rapprochement, fusionner_confiances, regrouper
from repreneuria.apres_rachat.revue.app import creer_app
from repreneuria.apres_rachat.revue.service import Revue
from repreneuria.apres_rachat.tables import Contradiction, Observation, Passage
from repreneuria.coeur.organisation.depot import Depot, RegleOntologie
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Compte,
    Entreprise,
    JournalValidation,
    Personne,
    Role,
    Tache,
    TacheOutil,
    Unite,
)
from repreneuria.donnees.systemes.tables import Document

ORIGINE = {"origin": "http://testserver"}
QUESTIONNAIRE = "Emploi;Répondant;Tâche;Part du temps (%)\n" + "".join(
    f"Vendeur;{i};Rédiger les devis;{a}\nVendeur;{i};Relancer les clients;{100 - a}\n"
    for i, a in enumerate((90, 20, 80, 10, 50))
)


def tache(libelle: str, role: str, document: str, **plus: Any) -> dict[str, Any]:
    return {"libelle": libelle, "role": role, "document": document, "outils": [], **plus}


@pytest.fixture
def session(moteur: Engine) -> Iterator[Session]:
    with Session(moteur) as s:
        yield s


@pytest.fixture
def depot(session: Session) -> Depot:
    entreprise = Entreprise(nom="Essai", secteur="distribution")
    session.add(entreprise)
    session.flush()
    d = Depot(session, entreprise.id)
    for intitule, effectif, cout in (
        ("Gérant", 1, 100_000),
        ("Direction commerciale", 1, 80_000),
        ("Direction des achats", 1, 80_000),
        ("Vendeur", 10, 40_000),
        ("Assistant", 1, 30_000),
    ):
        d.ajouter(
            Role(
                intitule=intitule,
                effectif=effectif,
                cout_charge_moyen_an=cout,
                heures_an=1600,
                source="systeme:paie",
                confiance=0.95,
            )
        )
    d.ajouter(
        Compte(
            numero_pcg="641",
            libelle="Salaires",
            montant=690_000,
            exercice=2024,
            source="systeme:balance",
            confiance=1,
        )
    )
    documents = {}
    for nom, texte in (
        ("questionnaire.csv", QUESTIONNAIRE),
        ("entretien", "Je saisis les commandes <script>alert(1)</script>"),
    ):
        documents[nom] = Document(
            entreprise_id=d.entreprise_id, nom=nom, type="x", empreinte="x", texte=texte
        )
        session.add(documents[nom])
    session.flush()
    identifiant = documents["entretien"].id
    session.add(
        Passage(
            entreprise_id=d.entreprise_id,
            document_id=identifiant,
            rang=1,
            repere="lignes 1 à 1",
            texte=documents["entretien"].texte,
        )
    )

    def observer(type_o: str, contenu: dict[str, Any], confiance: float, source: str) -> None:
        session.add(
            Observation(
                entreprise_id=d.entreprise_id,
                type=type_o,
                contenu=contenu,
                source=source,
                citation="Je saisis les commandes",
                confiance=confiance,
            )
        )

    entretien, fiche, plan = f"entretien:{identifiant}#1", "document:f#1", "document:o#1"
    for role, chef in (
        ("Direction commerciale", "Gérant"),
        ("Direction des achats", "Gérant"),
        ("Vendeur", "Direction commerciale"),
        ("Assistant", "Direction commerciale"),
        ("Stagiaire", "Gérant"),
    ):
        observer(
            "rattachement",
            {"role": role, "superieur": chef, "document": "organisation", "annee": 2021},
            0.6,
            plan,
        )
    observer(
        "rattachement",
        {
            "role": "Assistant",
            "superieur": "Direction des achats",
            "service": "Achats",
            "document": "fiches_de_poste",
            "annee": 2023,
        },
        0.5,
        fiche,
    )
    observer("tache", tache("Chiffrer un devis client", "Vendeur", "comites"), 0.5, "document:c#1")
    observer("tache", tache("Classer les bordereaux", "Assistant", "fiches_de_poste"), 0.5, fiche)
    observer("tache", tache("Saisir les commandes", "Assistant", "fiches_de_poste"), 0.5, fiche)
    observer(
        "tache",
        tache("Saisir une commande", "Assistant", "procedures", duree="5 minutes"),
        0.7,
        "document:p#1",
    )
    dite = tache(
        "Saisir les commandes dans l'ERP",
        "Assistant",
        "entretiens",
        frequence="20 fois par jour",
        part_du_temps="la moitié du temps",
        outils=["ERP"],
    )
    observer("tache", dite, 0.7, entretien)
    observer("outil", {"nom": "ERP", "document": "entretiens"}, 0.7, entretien)
    observer(
        "tache",
        tache("Trier le courrier", "Assistant", "entretiens", part_du_temps="un quart"),
        0.7,
        entretien,
    )
    observer(
        "personne",
        {"pseudonyme": "P-1", "role": "Gérant", "document": "entretiens", "entretien": "g"},
        0.7,
        entretien,
    )
    session.flush()
    Rapprochement(session, d, {"commandes": 3000}).lancer()
    session.commit()
    return d


def par_role(depot: Depot, intitule: str) -> dict[str, Tache]:
    role = next(r for r in depot.lister(Role) if r.intitule == intitule)
    return {t.libelle: t for t in depot.lister(Tache) if t.role_id == role.id}


def test_fusion_des_confiances() -> None:
    assert fusionner_confiances({"entretiens": 0.7}) == 0.7
    assert fusionner_confiances({"entretiens": 0.7, "procedures": 0.7}) == 0.91
    assert fusionner_confiances({"a": 0.9, "b": 0.9, "c": 0.9}) == 0.95


def test_les_doublons_fusionnent(depot: Depot) -> None:
    taches = par_role(depot, "Assistant")
    assert set(taches) == {"Saisir une commande", "Classer les bordereaux", "Trier le courrier"}
    saisie = taches["Saisir une commande"]
    # Procédure 0,7, fiche 0,5, entretien 0,7 : 0,955, plafonné
    assert saisie.confiance == 0.95
    assert saisie.statut == "propose"
    appuis = [o for o in depot.lister(Observation) if o.fait_id == saisie.id]
    assert len(appuis) == 3
    assert len(depot.lister(TacheOutil)) == 1
    assert taches["Classer les bordereaux"].confiance == 0.25


def test_deux_taches_d_une_meme_source_restent_distinctes() -> None:
    def dite(libelle: str, source: str) -> Observation:
        contenu = tache(libelle, "Chef", "entretiens")
        return Observation(type="tache", contenu=contenu, source=source, confiance=0.7)

    lues = [
        dite("Encadrer les équipes du dépôt", "entretien:a#1"),
        dite("Planifier les équipes du dépôt", "entretien:a#1"),
        dite("Planifier les équipes des dépôts", "entretien:b#1"),
    ]
    groupes = {g.libelle: len(g.observations) for g in regrouper(lues)}
    assert groupes == {"Encadrer les équipes du dépôt": 1, "Planifier les équipes du dépôt": 2}


def test_un_compte_rendu_ne_cree_pas_de_tache(depot: Depot) -> None:
    assert set(par_role(depot, "Vendeur")) == {"Rédiger les devis", "Relancer les clients"}


def test_temps_du_role(depot: Depot) -> None:
    taches = {t.id: t.libelle for t in depot.lister(Tache)}
    parts = {taches[a.tache_id]: a for a in depot.lister(Affectation)}
    # Entretien : une moitié et un quart, ramenés à 100 %
    assert parts["Saisir une commande"].part_temps == pytest.approx(2 / 3)
    assert parts["Saisir une commande"].source.startswith("entretien:")
    assert parts["Rédiger les devis"].part_temps == pytest.approx(0.5)
    assert parts["Rédiger les devis"].source.startswith("questionnaire:")
    assert parts["Rédiger les devis"].effectif_concerne == 10


def test_contradictions_cote_a_cote(depot: Depot) -> None:
    par_type: dict[str, list[Contradiction]] = {}
    for c in depot.lister(Contradiction):
        par_type.setdefault(c.type, []).append(c)
    (rattachement,) = par_type["rattachement"]
    assert {v["valeur"] for v in rattachement.versions} == {
        "Direction commerciale (2021)",
        "Direction des achats (2023)",
    }
    assistant = next(r for r in depot.lister(Role) if r.intitule == "Assistant")
    chef = depot.obtenir(Role, assistant.superieur_id or UUID(int=0))
    assert chef.intitule == "Direction des achats"  # la version la plus récente
    # 20 par jour font 4 500 par an, pour 3 000 commandes dans le système
    assert len(par_type["volume"]) == 1
    # 5 minutes prévues ; 2/3 de 1 600 heures pour 4 500 fois en font 14
    assert par_type["duree"][0].versions[1]["valeur"].startswith("14 minutes")
    assert "Vendeur" in par_type["dispersion"][0].objet
    assert "Stagiaire" in par_type["role_inconnu"][0].objet
    assert "Classer les bordereaux" in str(par_type["fiche_de_poste"][0].versions)


def test_direction_decrite_individuellement(depot: Depot) -> None:
    (personne,) = depot.lister(Personne)
    assert (personne.pseudonyme, personne.cout_charge_an) == ("P-1", 100_000)
    assert not personne.est_personne_cle


def test_file_triee_par_impact(session: Session, depot: Depot) -> None:
    file = Revue(session, depot).file("role")
    assert [e.titre for e in file][:2] == ["Vendeur", "Gérant"]
    assert file[0].impact == 400_000


@pytest.fixture
def web(moteur: Engine, depot: Depot) -> Iterator[TestClient]:
    with TestClient(creer_app(moteur, depot.entreprise_id), follow_redirects=False) as client:
        yield client


def test_valider_corriger_rejeter(session: Session, depot: Depot, web: TestClient) -> None:
    taches = par_role(depot, "Assistant")
    saisie, courrier = taches["Saisir une commande"], taches["Trier le courrier"]
    bordereaux = taches["Classer les bordereaux"]

    def envoyer(t: Tache, **champs: str) -> int:
        donnees = {"auteur": "Relecteur", **champs}
        return web.post(f"/fait/tache/{t.id}", data=donnees, headers=ORIGINE).status_code

    assert envoyer(saisie, action="valider") == 303
    assert envoyer(bordereaux, action="rejeter") == 303
    corrige = {"libelle": "Ouvrir le courrier", "frequence_an": "1 250,5", "part_temps": "40"}
    assert envoyer(courrier, action="corriger", **corrige) == 303
    session.expire_all()
    assert (saisie.statut, bordereaux.statut, courrier.statut) == ("valide", "rejete", "valide")
    assert (courrier.libelle, courrier.frequence_an) == ("Ouvrir le courrier", 1250.5)
    assert courrier.source == "saisie"
    temps = {a.tache_id: a for a in depot.lister(Affectation)}
    assert temps[courrier.id].part_temps == 0.4
    assert temps[saisie.id].statut == "valide"  # le temps suit sa tâche
    journal = depot.lister(JournalValidation)
    assert {j.auteur for j in journal} == {"Relecteur"}
    assert any("Trier le courrier" in (j.detail or "") for j in journal)


def test_la_revue_exige_un_auteur_et_des_valeurs_justes(
    session: Session, depot: Depot, web: TestClient
) -> None:
    t = par_role(depot, "Assistant")["Trier le courrier"]
    for champs in (
        {"action": "valider", "auteur": " "},
        {"action": "corriger", "auteur": "R", "libelle": ""},
        {"action": "corriger", "auteur": "R", "frequence_an": "souvent"},
        {"action": "corriger", "auteur": "R", "frequence_an": "-5"},
        {"action": "corriger", "auteur": "R", "part_temps": "140"},
    ):
        assert web.post(f"/fait/tache/{t.id}", data=champs, headers=ORIGINE).status_code == 400
    session.expire_all()
    assert t.statut == "propose"
    assert depot.lister(JournalValidation) == []


def test_un_autre_site_ne_peut_rien_valider(depot: Depot, web: TestClient) -> None:
    t = par_role(depot, "Assistant")["Trier le courrier"]
    donnees = {"action": "valider", "auteur": "X"}
    for entetes in ({}, {"origin": "https://ailleurs.exemple"}):
        reponse = web.post(f"/fait/tache/{t.id}", data=donnees, headers=entetes)
        assert reponse.status_code == 403
    assert web.get("/", headers={"host": "ailleurs.exemple"}).status_code == 400


def test_pages_et_source_citee(depot: Depot, web: TestClient) -> None:
    for chemin in (
        "/",
        "/contradictions",
        "/organisation",
        "/controle",
        "/journal",
        "/ajouter/role",
    ):
        assert web.get(chemin).status_code == 200, chemin
    t = par_role(depot, "Assistant")["Saisir une commande"]
    fiche = web.get(f"/fait/tache/{t.id}").text
    assert "Je saisis les commandes" in fiche
    o = next(
        o
        for o in depot.lister(Observation)
        if o.fait_id == t.id and o.source.startswith("entretien")
    )
    page = web.get(f"/source/{o.id}").text
    assert "<mark>Je saisis les commandes</mark>" in page
    assert "<script>" not in page  # le texte d'un document n'est jamais exécuté
    assert web.get(f"/fait/tache/{UUID(int=1)}").status_code == 404


def test_lot_montre_puis_valide_sans_les_contredits(
    session: Session, depot: Depot, web: TestClient
) -> None:
    donnees = {"confiance": "90", "impact": "1000000", "type": "role", "auteur": "R"}
    apercu = web.post("/lot", data={**donnees, "etape": "apercu"}, headers=ORIGINE)
    assert "Valider ces 3 faits" in apercu.text
    session.expire_all()
    assert not depot.lister(Role, ["valide"])
    assert (
        web.post("/lot", data={**donnees, "etape": "valider"}, headers=ORIGINE).status_code == 303
    )
    session.expire_all()
    valides = {r.intitule for r in depot.lister(Role, ["valide"])}
    # L'assistant et le vendeur sont contredits : ils se relisent un par un.
    assert valides == {"Gérant", "Direction commerciale", "Direction des achats"}


def test_ajouter_et_trancher(session: Session, depot: Depot, web: TestClient) -> None:
    role = next(r for r in depot.lister(Role) if r.intitule == "Gérant")
    donnees = {"auteur": "R", "libelle": "Arbitrer", "role_id": str(role.id), "part_temps": "100"}
    assert web.post("/ajouter/tache", data=donnees, headers=ORIGINE).status_code == 303
    assert (
        web.post(
            "/ajouter/unite", data={"auteur": "R", "nom": "Atelier"}, headers=ORIGINE
        ).status_code
        == 303
    )
    c = depot.lister(Contradiction)[0]
    decision = {"auteur": "R", "decision": "Vu"}
    assert web.post(f"/contradictions/{c.id}", data=decision, headers=ORIGINE).status_code == 303
    session.expire_all()
    ajoutee = par_role(depot, "Gérant")["Arbitrer"]
    assert (ajoutee.statut, ajoutee.source) == ("valide", "saisie")
    temps = next(a for a in depot.lister(Affectation) if a.tache_id == ajoutee.id)
    assert temps.personne_id is not None  # le gérant est décrit individuellement
    assert "Atelier" in {u.nom for u in depot.lister(Unite, ["valide"])}
    assert (c.statut, c.decision) == ("tranchee", "Vu")


def test_decision_sans_texte_refusee(session: Session, depot: Depot) -> None:
    with pytest.raises(RegleOntologie):
        Revue(session, depot).trancher(depot.lister(Contradiction)[0], " ", "R")


def test_un_nombre_arrondi_a_l_ecran_n_est_pas_une_correction(
    session: Session, depot: Depot, web: TestClient
) -> None:
    t = par_role(depot, "Assistant")["Saisir une commande"]
    duree = t.duree_min
    donnees = {"auteur": "R", "action": "corriger", "duree_min": "14,2", "part_temps": "66,7"}
    assert web.post(f"/fait/tache/{t.id}", data=donnees, headers=ORIGINE).status_code == 303
    session.expire_all()
    assert (t.statut, t.duree_min) == ("valide", duree)
    assert t.source != "saisie"
    temps = next(a for a in depot.lister(Affectation) if a.tache_id == t.id)
    assert temps.part_temps == pytest.approx(2 / 3)
