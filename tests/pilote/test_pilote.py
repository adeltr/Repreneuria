"""Toutes les entreprises, personnes et données de ces tests sont inventées."""

import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import openpyxl
import pytest
import yaml
from cryptography.fernet import Fernet
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner, Result

from repreneuria.cli import app
from repreneuria.coeur.bdd import Base
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.organisation.tables import Compte
from repreneuria.donnees.pilote.importation import proposer_colonnes
from repreneuria.donnees.pilote.pseudonymes import ClePiloteInvalide, Pseudonymes
from repreneuria.donnees.pilote.tables import DossierPilote
from repreneuria.donnees.systemes.tables import Document, Enregistrement, ImportSysteme

DEPOT = Path(__file__).parents[2]
CORRESPONDANCE: dict[str, Any] = {
    "accord": {"reference": "Convention 1", "date": "2026-12-01"},
    "validee_par": "analyste",
    "entreprise": {"nom": "Exemple", "secteur": "distribution", "effectif": 120},
    "exports": [
        {
            "fichier": "balance.csv",
            "type": "comptes",
            "colonnes": {
                "exercice": "Année",
                "numero_pcg": "Compte",
                "libelle": "Intitulé",
                "montant": "Solde",
            },
        },
        {
            "fichier": "paie.xlsx",
            "type": "paie",
            "feuille": "Salaires",
            "colonnes": {"role": "Emploi", "cout_charge": "Coût", "heures": "Heures"},
        },
        {
            "fichier": "clients.csv",
            "type": "clients",
            "colonnes": {"code": "Code", "commercial": "Suivi par"},
        },
    ],
}


class Pilote:
    def __init__(self, racine: Path) -> None:
        self.code = f"essai_{uuid4().hex[:8]}"  # un code par test : rien à nettoyer
        self.dossier = racine / "pilotes" / self.code
        self.dossier.mkdir(parents=True)
        self.balance("70 000,00")
        classeur = openpyxl.Workbook()
        classeur.create_sheet("Salaires")
        for ligne in (
            ["Nom", "Emploi", "Coût", "Heures"],
            ["Zélie DUBREUILH", "Achats", 40000, 1600],
            ["Marc Pestrille", "Achats", 30000.5, 800],
            ["Anne Royère", "Comptabilité", 29999.5, 1600],
        ):
            classeur["Salaires"].append(ligne)
        classeur.save(self.dossier / "paie.xlsx")
        (self.dossier / "clients.csv").write_text(
            "Code;Contact;Suivi par\nK1;M. Vaugrenard;Zélie Dubreuilh\n"
            "K2;;DUBREUILH  Zelie\nK3;;Marc Pestrille\nK1;;\n",
            "utf-8",
        )
        self.ecrire()

    def balance(self, salaires: str) -> None:
        contenu = (
            "Année;Compte;Intitulé;Solde\n"
            f"2025;641;Salaires;{salaires}\n2025;645;Charges;30.000,00\n"
            "2024;641;Salaires;1,00\n2025;4551;Compte courant Mme Dubreuilh;500\n"
            "2025;9;Analytique;1\n"
        )
        # Encodage et séparateur habituels d'un logiciel français
        (self.dossier / "balance.csv").write_bytes(contenu.encode("cp1252"))

    def ecrire(self, **champs: Any) -> None:
        contenu = yaml.safe_dump({**CORRESPONDANCE, **champs}, allow_unicode=True)
        (self.dossier / "correspondance.yaml").write_text(contenu, "utf-8")

    def importer(self) -> Result:
        return CliRunner().invoke(app, ["pilote", "importer", self.code, "--auteur", "analyste"])

    def supprimer(self, confirmation: str | None = None) -> Result:
        saisie = f"{self.code if confirmation is None else confirmation}\n"
        return CliRunner().invoke(app, ["pilote", "supprimer", self.code], input=saisie)

    def en_base(self, session: Session) -> DossierPilote | None:
        return session.scalars(
            select(DossierPilote).where(DossierPilote.code == self.code)
        ).one_or_none()


@pytest.fixture
def pilote(tmp_path: Path, url_test: str, monkeypatch: pytest.MonkeyPatch) -> Pilote:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", url_test)
    monkeypatch.setenv("PILOTE_CLE", Fernet.generate_key().decode())
    return Pilote(tmp_path)


def test_import(pilote: Pilote, moteur: Engine) -> None:
    resultat = pilote.importer()
    assert resultat.exit_code == 0, resultat.output
    assert "ligne 6 rejetée — numero_pcg : hors du plan" in resultat.output
    assert "ligne 5 rejetée — code : en double" in resultat.output
    assert "À vérifier" not in resultat.output  # paie 100 000 = 641 + 645
    with Session(moteur) as session:
        dossier = pilote.en_base(session)
        assert dossier is not None
        ici = dossier.entreprise_id

        def lignes(type_export: str) -> list[dict[str, Any]]:
            requete = select(Enregistrement.donnees).where(
                Enregistrement.entreprise_id == ici, Enregistrement.type == type_export
            )
            return list(session.scalars(requete.order_by(Enregistrement.rang)))

        assert lignes("paie") == [
            {"role": "Achats", "effectif": 2, "cout_charge": 70000.5, "heures": 2400},
            {"role": "Comptabilité", "effectif": 1, "cout_charge": 29999.5, "heures": 1600},
        ]
        # Même personne malgré la casse, l'accent et l'ordre des mots
        assert [c["commercial"] for c in lignes("clients")] == ["P-1", "P-1", "P-2"]
        comptes = session.scalars(select(Compte).where(Compte.entreprise_id == ici)).all()
        assert len(comptes) == 4
        assert {c.statut for c in comptes} == {"propose"}
        traces = session.scalars(
            select(ImportSysteme).where(ImportSysteme.entreprise_id == ici)
        ).all()
        assert {(t.fichier, t.lignes_lues, t.lignes_importees) for t in traces} == {
            ("balance.csv", 5, 4),
            ("paie.xlsx", 3, 3),
            ("clients.csv", 4, 3),
        }


def test_aucun_nom_en_base_ni_en_clair(pilote: Pilote, moteur: Engine) -> None:
    sortie = pilote.importer().output
    with moteur.connect() as connexion:
        base = "\n".join(
            str(ligne)
            for t in Base.metadata.sorted_tables
            for ligne in connexion.execute(select(t))
        )
    chiffre = (pilote.dossier / "noms.chiffre").read_bytes().decode()
    for nom in ("dubreuilh", "pestrille", "royère", "vaugrenard"):
        for texte in (sortie, base, chiffre):
            assert nom not in texte.lower()


def test_ecart_avec_la_balance_signale(pilote: Pilote) -> None:
    pilote.balance("150 000,00")
    assert "Paie 2025 face aux comptes 641+645" in pilote.importer().output


@pytest.mark.parametrize(
    ("champs", "message"),
    [
        ({"accord": None}, "accord"),
        ({"validee_par": " "}, "validee_par"),
        ({"entreprise": {"nom": "X", "secteur": "chimie"}}, "chimie"),
        ({"exports": [{**CORRESPONDANCE["exports"][0], "fichier": "../b.csv"}]}, "dossier"),
        ({"exports": [{**CORRESPONDANCE["exports"][1], "feuille": "Autre"}]}, "Autre"),
        ({"exports": [{**CORRESPONDANCE["exports"][0], "fichier": "absent.csv"}]}, "absent"),
    ],
)
def test_import_refuse_sans_rien_laisser(
    pilote: Pilote, moteur: Engine, champs: dict[str, Any], message: str
) -> None:
    pilote.ecrire(**champs)
    resultat = pilote.importer()
    assert resultat.exit_code == 1
    assert message in resultat.output
    with Session(moteur) as session:
        assert pilote.en_base(session) is None


def test_import_deux_fois_refuse(pilote: Pilote) -> None:
    pilote.importer()
    assert "déjà importé" in pilote.importer().output


def test_mauvaise_cle(pilote: Pilote, monkeypatch: pytest.MonkeyPatch) -> None:
    pilote.importer()
    monkeypatch.setenv("PILOTE_CLE", Fernet.generate_key().decode())
    with pytest.raises(ClePiloteInvalide, match="ne correspond pas"):
        Pseudonymes(pilote.dossier)


def test_supprimer_demande_le_code_exact(pilote: Pilote, moteur: Engine) -> None:
    pilote.importer()
    for refus in ("oui", "y", ""):
        assert pilote.supprimer(refus).exit_code == 1
    assert pilote.dossier.exists()
    with Session(moteur) as session:
        assert pilote.en_base(session) is not None


def test_supprimer_ne_laisse_rien(pilote: Pilote, moteur: Engine) -> None:
    voisin = pilote.dossier.parent / "voisin"
    voisin.mkdir()
    pilote.importer()
    with Session(moteur) as session:
        dossier = pilote.en_base(session)
        assert dossier is not None
        ici = dossier.entreprise_id
    resultat = pilote.supprimer()
    assert resultat.exit_code == 0, resultat.output
    assert not pilote.dossier.exists()
    assert voisin.exists()
    with moteur.connect() as connexion:
        for table in Base.metadata.sorted_tables:
            if "entreprise_id" in table.c:
                requete = select(func.count()).where(table.c.entreprise_id == ici)
                assert connexion.scalar(requete) == 0, table.name
        entreprises = Base.metadata.tables["entreprise"]
        requete = select(func.count()).where(entreprises.c.id == ici)
        assert connexion.scalar(requete) == 0
    assert "inconnu" in pilote.supprimer().output


@pytest.mark.parametrize("code", ["..", "../ailleurs", "/tmp", "Essai", "."])
def test_supprimer_refuse_un_chemin(pilote: Pilote, code: str) -> None:
    pilote.code = code
    assert pilote.supprimer().exit_code == 1
    assert pilote.dossier.exists()


def test_supprimer_refuse_un_lien(pilote: Pilote) -> None:
    lien = pilote.dossier.parent / "lien"
    lien.symlink_to(pilote.dossier)
    pilote.code = "lien"
    assert "est un lien" in pilote.supprimer().output
    assert pilote.dossier.exists()


def test_correspondance_proposee(pilote: Pilote) -> None:
    reponse = '{"colonnes": {"code": "Code", "segment": "Inventé", "bidon": "Contact"}}'
    transport = TransportFactice({"correspondance": [reponse]})
    client = ClientModele(transport, "factice", lambda _: None)
    racine = pilote.dossier.parent
    colonnes = proposer_colonnes(client, racine, pilote.code, "clients.csv", "clients")
    assert colonnes == {"code": "Code"}
    envoye = str(transport.recus)
    assert "Suivi par" in envoye
    assert "Vaugrenard" not in envoye  # les en-têtes partent, pas les lignes


def test_git_ne_suit_aucun_fichier_de_pilote() -> None:
    def git(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *arguments], cwd=DEPOT, capture_output=True, text=True)

    assert git("check-ignore", "pilotes/essai/paie.csv").returncode == 0
    assert git("ls-files", "pilotes").stdout == ""


def test_documents_ranges_noms_masques(pilote: Pilote, moteur: Engine) -> None:
    """Aucun nom n'atteint la base, ni par le texte, ni par le nom du fichier."""
    assert pilote.importer().exit_code == 0
    dossier = pilote.dossier / "documents"
    (dossier / "entretiens").mkdir(parents=True)
    (dossier / "fiches_de_poste").mkdir()
    (dossier / "entretiens/Mathilde_Orvanne.txt").write_text(
        "# Entretien — Comptable\n\n**R :** Je suis Mathilde Orvanne, comptable.", "utf-8"
    )
    (dossier / "fiches_de_poste/comptable.txt").write_text("Voir avec Mathilde.", "utf-8")
    (dossier / "scan.tiff").write_bytes(b"x")
    (pilote.dossier / "questionnaire.csv").write_text(
        "Emploi;Répondant;Tâche;Part du temps (%)\nComptable;Mathilde Orvanne;Saisir;100\n", "utf-8"
    )
    commande = ["pilote", "documents", pilote.code]
    resultat = CliRunner().invoke(app, commande)
    assert resultat.exit_code == 0, resultat.output
    assert "2 documents rangés" in resultat.output
    assert "scan.tiff" in resultat.output
    with Session(moteur) as session:
        identifiant = session.scalars(
            select(DossierPilote.entreprise_id).where(DossierPilote.code == pilote.code)
        ).one()
        documents = session.scalars(
            select(Document).where(Document.entreprise_id == identifiant)
        ).all()
    assert len(documents) == 3
    tout = " ".join(f"{d.nom} {d.texte}" for d in documents).casefold()
    assert "mathilde" not in tout
    assert "orvanne" not in tout
    assert {d.type for d in documents} == {"entretiens", "fiches_de_poste", "questionnaire"}
    # Une seconde fois : rien n'est doublé.
    encore = CliRunner().invoke(app, commande)
    assert encore.exit_code == 0
    assert "0 documents rangés" in encore.output
    assert pilote.supprimer().exit_code == 0
