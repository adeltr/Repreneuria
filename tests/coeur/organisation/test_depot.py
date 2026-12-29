from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.chargement import FichierInvalide, charger
from repreneuria.coeur.organisation.depot import Depot, FaitIntrouvable, RegleOntologie
from repreneuria.coeur.organisation.tables import (
    ENTITES,
    Affectation,
    Entreprise,
    JournalValidation,
    Outil,
    Personne,
    Processus,
    Role,
    Tache,
)


@pytest.fixture
def session(moteur: Engine) -> Iterator[Session]:
    """Chaque test est annulé à la fin."""
    with moteur.connect() as connexion:
        transaction = connexion.begin()
        with Session(connexion, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()


def nouveau_depot(session: Session, nom: str) -> Depot:
    entreprise = Entreprise(nom=nom, secteur="distribution")
    session.add(entreprise)
    session.flush()
    return Depot(session, entreprise.id)


@pytest.fixture
def a(session: Session) -> Depot:
    return nouveau_depot(session, "A")


@pytest.fixture
def b(session: Session) -> Depot:
    return nouveau_depot(session, "B")


def test_aucune_ligne_d_une_autre_entreprise(a: Depot, b: Depot) -> None:
    role = a.ajouter(Role(intitule="Achats", effectif=3, source="saisie"))
    assert [r.id for r in a.lister(Role)] == [role.id]
    for table in ENTITES:
        assert b.lister(table) == []
    with pytest.raises(FaitIntrouvable):
        b.obtenir(Role, role.id)
    for action in (b.valider, b.rejeter):
        with pytest.raises(FaitIntrouvable):
            action(role, "analyste")
    with pytest.raises(FaitIntrouvable):
        b.modifier(role, "analyste", effectif=4)
    with pytest.raises(RegleOntologie):
        b.ajouter(role)


def test_la_base_refuse_un_lien_entre_entreprises(a: Depot, b: Depot) -> None:
    role = a.ajouter(Role(intitule="Achats", effectif=3, source="saisie"))
    with pytest.raises(DatabaseError, match="fk_tache_role_id"):
        b.ajouter(Tache(libelle="Commander", role_id=role.id, source="saisie"))


def test_un_fait_de_modele_nait_propose(a: Depot) -> None:
    outil = a.ajouter(Outil(nom="ERP", source="modele:local", confiance=0.7))
    assert outil.statut == "propose"
    with pytest.raises(RegleOntologie, match="propose"):
        a.ajouter(Outil(nom="CRM", source="modele:local", confiance=0.7, statut="valide"))
    with pytest.raises(RegleOntologie, match="humain"):
        a.ajouter(Tache(libelle="T", source="document:1", confiance=1, capture_confirmee=True))


def test_validation_journalisee(a: Depot) -> None:
    outil = a.ajouter(Outil(nom="ERP", source="document:d1", confiance=0.7))
    a.valider(outil, "analyste")
    a.rejeter(outil, "analyste")
    assert a.lister(Outil, ["valide"]) == []
    assert a.lister(Outil, ["rejete"]) == [outil]
    journal = a.lister(JournalValidation)
    assert [(j.action, j.auteur, j.fait_id) for j in journal] == [
        ("valide", "analyste", outil.id),
        ("rejete", "analyste", outil.id),
    ]
    with pytest.raises(RegleOntologie, match="auteur"):
        a.valider(outil, " ")


def test_modifier_devient_une_saisie(a: Depot) -> None:
    outil = a.ajouter(Outil(nom="EPR", source="document:d1", confiance=0.4))
    a.modifier(outil, "analyste", nom="ERP")
    assert (outil.nom, outil.source, outil.confiance, outil.statut) == (
        "ERP",
        "saisie",
        1,
        "valide",
    )
    assert "EPR" in (a.lister(JournalValidation)[0].detail or "")
    for champs in ({"statut": "propose"}, {"entreprise_id": None}, {"bidon": 1}):
        with pytest.raises(RegleOntologie):
            a.modifier(outil, "analyste", **champs)


def test_confirmer_une_voie_de_capture(a: Depot) -> None:
    tache = a.ajouter(Tache(libelle="Saisir", source="saisie"))
    assert (tache.voie_capture, tache.capture_confirmee) == ("confort", False)
    a.confirmer_capture(tache, "embauche_evitee", "analyste")
    assert tache.capture_confirmee
    assert a.lister(JournalValidation)[0].detail == "embauche_evitee"


@pytest.mark.parametrize("source", ["", "internet", "document:", "modele", "saisie:x"])
def test_source_inconnue(a: Depot, source: str) -> None:
    with pytest.raises(RegleOntologie, match="Source"):
        a.ajouter(Outil(nom="ERP", source=source, confiance=1))


def test_un_nom_reel_est_refuse_par_la_base(a: Depot) -> None:
    role = a.ajouter(Role(intitule="Direction", effectif=1, source="saisie"))
    with pytest.raises(DatabaseError, match="pseudonyme_format"):
        a.ajouter(Personne(pseudonyme="Jean Dupont", role_id=role.id, source="saisie"))


def test_affectation_par_role_ou_par_personne(a: Depot) -> None:
    tache = a.ajouter(Tache(libelle="Saisir", source="saisie"))
    with pytest.raises(DatabaseError, match="role_ou_personne"):
        a.ajouter(Affectation(tache_id=tache.id, part_temps=0.5, source="saisie"))


def test_chargement_resout_les_cles(session: Session) -> None:
    identifiant = charger(
        session,
        {
            "entreprise": {"nom": "E", "secteur": "distribution"},
            "processus": [{"cle": "ventes", "nom": "Vendre"}],
            "tache": [
                {"libelle": "Devis", "processus": "ventes"},
                {"libelle": "Relance", "source": "entretien:7", "confiance": 0.5},
            ],
        },
    )
    depot = Depot(session, identifiant)
    devis, relance = depot.lister(Tache)
    assert devis.processus_id == depot.lister(Processus)[0].id
    assert (devis.statut, relance.statut) == ("valide", "propose")


@pytest.mark.parametrize(
    ("section", "message"),
    [
        ({"bidon": []}, "bidon"),
        ({"tache": [{"libelle": "T", "processus": "absent"}]}, "absent"),
        ({"tache": [{"libelle": "T", "couleur": "bleu"}]}, "couleur"),
        ({"outil": [{"cle": "x", "nom": "A"}, {"cle": "x", "nom": "B"}]}, "double"),
    ],
)
def test_fichier_invalide(session: Session, section: dict[str, object], message: str) -> None:
    with pytest.raises(FichierInvalide, match=message):
        charger(session, {"entreprise": {"nom": "E", "secteur": "saas"}, **section})


def test_supprimer_une_entreprise_efface_ses_faits(a: Depot, session: Session) -> None:
    role = a.ajouter(Role(intitule="Achats", effectif=3, source="saisie"))
    a.ajouter(Tache(libelle="Commander", role_id=role.id, source="saisie"))
    a.valider(role, "analyste")
    session.execute(delete(Entreprise).where(Entreprise.id == a.entreprise_id))
    assert all(a.lister(table) == [] for table in (Role, Tache, JournalValidation))
