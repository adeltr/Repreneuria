"""Deux clients, toutes les pages : aucune ne livre à A ce qui est à B."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.tables import Contradiction, Observation, Passage
from repreneuria.coeur.organisation.tables import (
    Entreprise,
    JournalValidation,
    Processus,
    Role,
    Tache,
    Unite,
)
from repreneuria.donnees.pilote.tables import DossierPilote
from repreneuria.donnees.systemes.tables import Document
from repreneuria.echelle.acces.droits import DROITS, PAGES
from repreneuria.echelle.tables import JournalAcces, Rapport
from repreneuria.execution.tables import DemandeValidation, Execution, Memoire
from repreneuria.sops.tables import SopVersion
from tests.echelle.outils import (
    FauxService,
    connecter,
    navigateur,
    organisation,
    reglages,
)
from tests.execution.outils import sop

SAISIE: dict[str, Any] = {"source": "saisie", "confiance": 1}


@dataclass
class Client:
    marque: str
    organisation: UUID
    entreprise: UUID
    ids: dict[str, UUID] = field(default_factory=dict)


def peupler(s: Session, marque: str) -> Client:
    """Une entreprise dont chaque texte porte la marque de son propriétaire."""
    o = organisation(s, marque)
    e = Entreprise(nom=f"PME {marque}", secteur="distribution", organisation_id=o)
    s.add(e)
    s.flush()
    c = Client(marque, o, e.id)

    def poser(nom: str, ligne: Any) -> UUID:
        ligne.entreprise_id = e.id
        s.add(ligne)
        s.flush()
        c.ids[nom] = ligne.id
        return c.ids[nom]

    unite = poser("unite", Unite(nom=f"Unité {marque}", statut="valide", **SAISIE))
    role = poser(
        "role",
        Role(intitule=f"Comptable {marque}", effectif=1, unite_id=unite, statut="valide", **SAISIE),
    )
    processus = poser("processus", Processus(nom=f"Payer {marque}", **SAISIE))
    poser(
        "tache",
        Tache(libelle=f"Saisir {marque}", role_id=role, processus_id=processus, **SAISIE),
    )
    document = poser(
        "document", Document(nom=marque, type="procedures", empreinte=marque, texte=marque)
    )
    poser("passage", Passage(document_id=document, rang=1, repere=marque, texte=f"Texte {marque}"))
    poser(
        "observation",
        Observation(
            source=f"document:{document}#1", type="tache", contenu={}, citation=marque, confiance=1
        ),
    )
    poser(
        "contradiction",
        Contradiction(
            type="duree",
            entite="Tache",
            fait_id=c.ids["tache"],
            objet=f"Durée {marque}",
            versions=[{"source": "saisie", "valeur": marque}],
        ),
    )
    poser(
        "journal",
        JournalValidation(entite="Tache", fait_id=c.ids["tache"], action="valider", auteur=marque),
    )
    contenu = (Path(__file__).parents[1] / "execution/assemblages/redaction.yaml").read_text()
    poser(
        "sop",
        SopVersion(
            nom="relancer-client",
            version=1,
            statut="validee",
            auteur=marque,
            contenu=contenu.replace("Rédiger la relance", f"Rédiger {marque}"),
        ),
    )
    execution = poser(
        "execution",
        Execution(
            sop="relancer-client",
            version=1,
            cle_dossier=marque,
            piece={"document": marque},
            etat="en_attente",
        ),
    )
    for nom, qui in (("demande", "role:comptable"), ("autre_demande", "role:dirigeant")):
        poser(
            nom,
            DemandeValidation(
                execution_id=execution,
                sop="relancer-client",
                etape=f"verifier-{nom}",
                genre="validation",
                role=qui,
                motifs=[f"Motif {marque}"],
                proposition={"message": marque},
                contexte={"client": marque},
                champs={"message": "str"},
                echeance=datetime.now(UTC) + timedelta(days=1),
            ),
        )
    poser("memoire", Memoire(agent="relanceur", champ="m", propose=marque, corrige=marque))
    poser("rapport", Rapport(titre=marque, contenu=f"# {marque} <script>x</script>", auteur=marque))
    return c


@dataclass
class Banc:
    page: TestClient
    faux: FauxService
    r: Any
    a: Client
    b: Client

    def entrer(self, role: str, client: Client | None = None, **autres: Any) -> TestClient:
        """Une personne neuve, invitée avec ce rôle sur l'entreprise de A, et connectée."""
        client = client or self.a
        courriel = f"{role}-{uuid4()}@exemple.fr"
        if role == "valideur":
            autres.setdefault("role_metier", "role:comptable")
        self.r.comptes.inviter(
            client.organisation, courriel, f"Nom {role}", role, client.entreprise, **autres
        )
        page = navigateur(self.r)
        assert connecter(page, self.faux, courriel).status_code == 303
        fait = page.post("/entreprises/choisir", data={"entreprise": str(client.entreprise)})
        assert fait.status_code == 303
        return page


@pytest.fixture
def banc(moteur: Engine, tmp_path: Path) -> Banc:
    faux = FauxService()
    r = reglages(moteur, faux, (tmp_path,))
    with Session(moteur) as s:
        a, b = peupler(s, f"AAA{uuid4().hex[:8]}"), peupler(s, f"BBB{uuid4().hex[:8]}")
        s.commit()
    return Banc(navigateur(r), faux, r, a, b)


IDENTIFIANTS = {
    "/fait/{type_fait}/{identifiant}": ["tache", "role", "unite", "processus"],
    "/source/{observation_id}": ["observation"],
    "/passage/{passage_id}": ["passage"],
    "/contradictions/{identifiant}": ["contradiction"],
    "/role/{identifiant}": ["role"],
    "/sops/{identifiant}": ["sop"],
    "/validations/{identifiant}": ["demande"],
    "/ajouter/{type_fait}": ["tache"],
}


def adresses(chemin: str, client: Client) -> Iterator[str]:
    if "{" not in chemin:
        yield chemin
        return
    for nom in IDENTIFIANTS[chemin]:
        cle = str(client.ids[nom])
        yield re.sub(r"\{\w+\}", lambda m, n=nom, i=cle: n if "type" in m[0] else i, chemin)


def pages_internes(banc: Banc) -> set[tuple[str, str]]:
    interne = banc.page.app.state.application(banc.a.entreprise)  # type: ignore[attr-defined]
    return {(m, r.path) for r in interne.routes for m in getattr(r, "methods", ()) if m != "HEAD"}


def test_chaque_page_a_un_droit(banc: Banc) -> None:
    """Une page neuve sans ligne dans `PAGES` serait refusée à tous : le test le dit avant."""
    assert pages_internes(banc) == set(PAGES)


@pytest.mark.parametrize("role", ["proprietaire", "analyste", "valideur", "lecteur"])
def test_a_ne_voit_jamais_b(banc: Banc, role: str) -> None:
    page, a, b = banc.entrer(role), banc.a, banc.b
    vus = 0
    formulaire = {
        "auteur": "x", "action": "valider", "champ.message": "x", "decision": "x",
        "confiance": "0", "impact": "99999999", "etape": "valider", "motif": "x",
        "sop": "relancer-client", "niveau": "2",
    }  # fmt: skip
    for methode, chemin in sorted(PAGES):
        for adresse in adresses(chemin, b):
            donnees = formulaire if methode == "POST" else None
            if chemin == "/agents/pause":
                continue  # sans identifiant : n'agit que sur l'entreprise de la session
            r = page.request(methode, adresse, data=donnees)
            assert b.marque not in r.text, (methode, adresse)
            if "{identifiant}" in chemin or "_id}" in chemin:
                assert r.status_code in (400, 403, 404), (methode, adresse, r.status_code)
            vus += r.status_code == 200 and a.marque in r.text
    # Le test prouve quelque chose : la même personne voit bien ses propres pages.
    assert vus >= (1 if role == "valideur" else 3)
    externes = [("GET", "/entreprises"), ("GET", "/rapports"), ("GET", "/utilisateurs")]
    for methode, adresse in externes:
        assert b.marque not in page.request(methode, adresse).text
    for adresse in ("/entreprises/choisir", "/entreprises/supprimer"):
        r = page.post(
            adresse, data={"entreprise": str(b.entreprise), "confirmation": f"PME {b.marque}"}
        )
        assert r.status_code in (403, 404)


def test_les_donnees_de_b_sont_intactes(banc: Banc, moteur: Engine) -> None:
    test_a_ne_voit_jamais_b(banc, "proprietaire")
    with Session(moteur) as s:
        assert s.get(Tache, banc.b.ids["tache"]).statut == "propose"  # type: ignore[union-attr]
        assert s.get(DemandeValidation, banc.b.ids["demande"]).statut == "ouverte"  # type: ignore[union-attr]
        assert s.get(Contradiction, banc.b.ids["contradiction"]).statut == "ouverte"  # type: ignore[union-attr]
        assert s.get(Entreprise, banc.b.entreprise) is not None


@pytest.mark.parametrize("role", list(DROITS))
def test_droits_de_chaque_role(banc: Banc, role: str) -> None:
    page = banc.entrer(role)
    for (methode, chemin), droit in sorted(PAGES.items()):
        adresse = next(adresses(chemin, banc.a))
        r = page.request(methode, adresse, data={} if methode == "POST" else None)
        assert (r.status_code == 403) == (droit not in DROITS[role]), (adresse, r.status_code)  # type: ignore[index]


def test_ni_screening_ni_administration_sans_role_d_organisation(banc: Banc) -> None:
    for role in ("valideur", "lecteur", "analyste"):
        page = banc.entrer(role)
        assert page.post("/screening", data={"siren": "552100554"}).status_code == 403
        assert page.get("/utilisateurs").status_code == 403
        essai = {"nom": "X", "courriel": "x@exemple.fr", "role": "proprietaire"}
        assert page.post("/utilisateurs", data=essai).status_code == 403


def test_un_valideur_ne_voit_que_son_poste(banc: Banc) -> None:
    page = banc.entrer("valideur")
    liste = page.get("/validations?role=role:dirigeant").text
    assert str(banc.a.ids["demande"]) in liste
    assert str(banc.a.ids["autre_demande"]) not in liste
    assert page.get(f"/validations/{banc.a.ids['autre_demande']}").status_code == 404
    refus = {"action": "refuser", "motif": "x"}
    assert page.post(f"/validations/{banc.a.ids['autre_demande']}", data=refus).status_code == 404


def test_analyste_limite_a_une_unite(banc: Banc, moteur: Engine) -> None:
    with Session(moteur) as s:
        autre = Unite(entreprise_id=banc.a.entreprise, nom="Ailleurs", **SAISIE)
        s.add(autre)
        s.commit()
        ailleurs = autre.id
    adresse = f"/fait/tache/{banc.a.ids['tache']}"
    dedans = banc.entrer("analyste", unite_id=banc.a.ids["unite"])
    dehors = banc.entrer("analyste", unite_id=ailleurs)
    assert dedans.get(adresse).status_code == 200
    assert dehors.get(adresse).status_code == 404
    assert dehors.post(adresse, data={"action": "valider"}).status_code == 404
    assert "Saisir" not in dehors.get(f"/?unite={banc.a.ids['unite']}").text
    assert dedans.get("/organisation").status_code == 403


def test_le_journal_porte_le_vrai_nom(banc: Banc, moteur: Engine) -> None:
    page = banc.entrer("analyste")
    fait = page.post(
        f"/fait/tache/{banc.a.ids['tache']}", data={"action": "valider", "auteur": "Usurpé"}
    )
    assert fait.status_code == 303
    with Session(moteur) as s:
        auteurs = set(
            s.scalars(
                select(JournalValidation.auteur).where(
                    JournalValidation.fait_id == banc.a.ids["tache"]
                )
            )
        )
        assert auteurs - {banc.a.marque} == {"Nom analyste"}
        acces = s.scalars(
            select(JournalAcces).where(JournalAcces.organisation_id == banc.a.organisation)
        ).all()
        assert any(x.methode == "POST" and x.statut == 303 for x in acces)


def test_un_rapport_n_execute_rien(banc: Banc) -> None:
    texte = banc.entrer("lecteur").get("/rapports").text
    assert banc.a.marque in texte
    assert "<script>" not in texte


def test_acces_retire_aussitot(banc: Banc) -> None:
    courriel = f"chef-{uuid4()}@exemple.fr"
    banc.r.comptes.inviter(banc.a.organisation, courriel, "Chef", "proprietaire")
    chef = navigateur(banc.r)
    connecter(chef, banc.faux, courriel)
    lecteur = banc.entrer("lecteur")
    assert lecteur.get("/organisation").status_code == 200
    texte = chef.get("/utilisateurs").text
    assert banc.b.marque not in texte
    for identifiant in re.findall(r"/utilisateurs/([0-9a-f-]+)/retirer", texte):
        assert chef.post(f"/utilisateurs/{identifiant}/retirer", data={}).status_code == 303
    assert lecteur.get("/organisation").headers["location"] == "/connexion"


def test_suppression_sans_reste(banc: Banc, moteur: Engine, tmp_path: Path) -> None:
    with Session(moteur) as s:
        code = f"pilote_{uuid4().hex[:6]}"
        s.add(
            DossierPilote(
                entreprise_id=banc.a.entreprise,
                code=code,
                accord_reference="A-1",
                accord_date=date(2026, 1, 1),
                correspondance_validee_par="Ana",
            )
        )
        s.commit()
    (tmp_path / code).mkdir()
    (tmp_path / code / "paie.csv").write_text("secret")
    (tmp_path / "autre").mkdir()
    courriel = f"chef-{uuid4()}@exemple.fr"
    banc.r.comptes.inviter(banc.a.organisation, courriel, "Chef", "proprietaire")
    chef = navigateur(banc.r)
    connecter(chef, banc.faux, courriel)
    cible = {"entreprise": str(banc.a.entreprise)}
    assert (
        chef.post("/entreprises/supprimer", data={**cible, "confirmation": "oui"}).status_code
        == 400
    )
    fait = chef.post(
        "/entreprises/supprimer", data={**cible, "confirmation": f"PME {banc.a.marque}"}
    )
    assert fait.status_code == 303
    assert sorted(x.name for x in tmp_path.iterdir()) == ["autre"]
    with moteur.connect() as c:
        tables = [
            t for t in inspect(moteur).get_table_names()
            if any(x["name"] == "entreprise_id" for x in inspect(moteur).get_columns(t))
        ]  # fmt: skip
        assert len(tables) > 30
        for t in tables:
            reste = c.execute(
                text(f"SELECT count(*) FROM {t} WHERE entreprise_id = :e"),
                {"e": banc.a.entreprise},
            ).scalar()
            assert reste == 0, t


def test_la_sop_d_exemple_se_lit() -> None:
    assert sop("redaction").sop == "relancer-client"
