"""Lecture, masquage, découpage et contrôle de ce que rend le modèle. Noms inventés."""

import json
from email.message import EmailMessage
from pathlib import Path

import docx
import openpyxl
import pytest

from repreneuria.apres_rachat.ingestion import extraction as ex
from repreneuria.apres_rachat.ingestion.formats import DocumentIllisible, lire_document
from repreneuria.apres_rachat.ingestion.masque import AnnuaireEphemere, Masque
from repreneuria.apres_rachat.ingestion.passages import decouper
from repreneuria.apres_rachat.textes import plus_proche, ressemblance
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice

CONTEXTE = ex.Contexte(
    roles=("Acheteur", "Direction des achats", "Direction financière"), outils=("ERP", "CRM")
)


def masque(*textes: str) -> Masque:
    m = Masque(AnnuaireEphemere())
    for t in textes:
        m.apprendre(t)
    return m


def test_formats(tmp_path: Path) -> None:
    word = docx.Document()
    word.add_heading("Procédure", 1)
    word.add_paragraph("Saisir la commande")
    table = word.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Étape", "Durée"
    word.save(str(tmp_path / "a.docx"))
    classeur = openpyxl.Workbook()
    assert classeur.active is not None
    classeur.active.append(["Tâche", 12])
    classeur.save(tmp_path / "b.xlsx")
    courriel = EmailMessage()
    courriel["From"], courriel["Subject"] = "Paul Essai <paul@exemple.fr>", "Tarifs"
    courriel.set_content("Bonjour, le tarif est faux.")
    (tmp_path / "c.eml").write_bytes(courriel.as_bytes())
    (tmp_path / "d.csv").write_text("Rôle;Effectif\nAcheteur;4\n", "utf-8")
    (tmp_path / "e.txt").write_bytes("Relancer les impayés".encode("cp1252"))

    assert "# Procédure" in lire_document(tmp_path / "a.docx")
    assert "Étape | Durée" in lire_document(tmp_path / "a.docx")
    assert "Tâche | 12" in lire_document(tmp_path / "b.xlsx")
    assert "Objet : Tarifs" in lire_document(tmp_path / "c.eml")
    assert "Acheteur | 4" in lire_document(tmp_path / "d.csv")
    assert lire_document(tmp_path / "e.txt") == "Relancer les impayés"


def test_un_document_illisible_est_signale(tmp_path: Path) -> None:
    (tmp_path / "vide.txt").write_text("  \n")
    (tmp_path / "faux.pdf").write_bytes(b"pas un pdf")
    (tmp_path / "x.exe").write_bytes(b"x")
    for nom in ("vide.txt", "faux.pdf", "x.exe"):
        with pytest.raises(DocumentIllisible, match=nom):
            lire_document(tmp_path / nom)


@pytest.mark.parametrize(
    "texte",
    [
        "Je suis Solène Marquant, directrice.",
        "MARQUANT Solène est absente.",
        "Demander à Mme Marquant.",
        "De : Solène Marquant (direction)",
        "Le dossier de Jean-Baptiste Marquant-Leroy est complet.",
        "Bonjour Solène Marquant, merci.",
    ],
)
def test_nom_masque_dans_toutes_ses_formes(texte: str) -> None:
    rendu = masque(texte).masquer(texte)
    assert "arquant" not in rendu.casefold()
    assert "Solène" not in rendu
    assert "P-1" in rendu


def test_meme_personne_meme_pseudonyme() -> None:
    m = masque("Je suis Solène Marquant, directrice.", "De : Karim Saintonay (tarifs)")
    assert m.masquer("Karim et Mme Marquant, puis d'Solène") == "P-2 et Mme P-1, puis d'P-1"


def test_prenom_ambigu_reste_masque() -> None:
    m = masque("Paul Durieux et Paul Vauquelin sont là.")
    assert m.masquer("Paul arrive.") == "[personne] arrive."


def test_coordonnees_masquees() -> None:
    texte = "jean@exemple.fr, 06 12 34 56 78, FR76 3000 6000 0112 3456 7890 189"
    assert masque().masquer(texte) == "[courriel], [téléphone], [compte bancaire]"


def test_l_organisation_n_est_pas_masquee() -> None:
    texte = "La Direction Commerciale et le Service Client utilisent l'ERP au Dépôt Nord."
    assert masque(texte).masquer(texte) == texte


def test_decoupage_citable() -> None:
    texte = "# Titre\n" + "\n".join(f"ligne {i} " + "x" * 90 for i in range(40)) + "\fpage deux"
    passages = decouper(texte, 1000)
    assert all(len(p.texte) <= 1100 for p in passages)
    assert passages[0].repere.startswith("page 1, lignes 1 à ")
    assert passages[1].texte.startswith("# Titre\n")  # chaque suite rappelle de quoi on parle
    assert passages[-1].repere == "page 2, lignes 1 à 1"
    lues = "\n".join(p.texte for p in passages)
    assert all(f"ligne {i} " in lues for i in range(40))
    assert all(len(p.texte) <= 1000 for p in decouper("mot " * 900, 1000))


def test_ressemblance() -> None:
    assert ressemblance("Saisir les commandes", "saisir une commande dans l'ERP") >= 0.6
    assert ressemblance("Relancer les devis", "Relancer les impayés") < 0.6
    assert plus_proche("Chef dépôt", ["Chef du dépôt nord", "Chef du dépôt sud"], 0.7) is None


def client(etape: str, reponse: dict[str, object]) -> ClientModele:
    return ClientModele(
        TransportFactice({etape: [json.dumps(reponse, ensure_ascii=False)]}), "f", lambda _: None
    )


FICHE = (
    "# Fiche de poste — Acheteur\nService : Achats. Rattachement : Direction des achats.\n"
    "- Consulter les fournisseurs, 3 fois par jour, dans l'ERP"
)


def test_ce_que_le_modele_invente_est_rejete() -> None:
    reponse = {
        "taches": [
            {
                "tache": "consulter les fournisseurs",
                "role": "acheteur",
                "outils": ["ERP", "SAP"],
                "frequence": "3 fois par jour",
                "part_du_temps": "la moitié du temps",
            },
            {"tache": "Négocier avec les banques", "role": "Acheteur"},
        ],
        "rattachements": [
            {"role": "Acheteur", "superieur": "Direction des achats", "service": "Achats"},
            {"role": "Acheteur", "superieur": "Direction financière"},
        ],
        "constats": [{"sujet": "difficulte", "citation": "les fournisseurs répondent très mal"}],
    }
    trouvailles, rejets = ex.extraire_document(client(ex.ETAPE_DOCUMENT, reponse), FICHE, CONTEXTE)
    taches = [t.contenu for t in trouvailles if t.type == "tache"]
    assert taches == [
        {
            "libelle": "Consulter les fournisseurs",
            "role": "Acheteur",
            "outils": ["ERP"],
            "frequence": "3 fois par jour",
            "part_du_temps": None,
            "duree": None,
        }
    ]
    superieurs = [t.contenu["superieur"] for t in trouvailles if t.type == "rattachement"]
    assert superieurs == ["Direction des achats"]  # dit par le modèle et par l'étiquette
    assert not [t for t in trouvailles if t.type == "constat"]
    # SAP, la moitié du temps, les banques, la direction financière, la citation
    assert rejets == 5


def test_organigramme_lu_sans_modele() -> None:
    texte = "# Organigramme\n- DG (1)\n  - Achats (2)\n    - Acheteur (4)\n  - Finance (3)\n"
    lus = [
        (t.contenu["role"], t.contenu["superieur"], t.contenu["effectif"])
        for t in ex.lire_arborescence(texte)
    ]
    assert lus == [
        ("DG", None, 1),
        ("Achats", "DG", 2),
        ("Acheteur", "Achats", 4),
        ("Finance", "DG", 3),
    ]
    assert ex.lire_arborescence("- une\n- simple\n- liste\n- plate") == []


def test_annee_du_document() -> None:
    assert ex.annee_du_document("# Organigramme — mis à jour en 2021-09") == 2021
    assert ex.annee_du_document("Version 1, 2017. Outils : ERP") == 2017
    assert ex.annee_du_document("# Comité — 18 mars 2024\n1. Ventes 2023") == 2024
    assert ex.annee_du_document("Le chiffre de 2024 baisse") is None


def test_un_mot_avant_le_nom_ne_cree_pas_une_autre_personne() -> None:
    m = masque("Hier Solène Marquant a appelé.", "Je suis Solène Marquant.")
    assert m.masquer("Hier Solène Marquant, MARQUANT Solène") == "Hier P-1, P-1"


def test_duree_ecrite_que_le_modele_a_manquee() -> None:
    texte = "3. **Saisir la commande** — Acheteur. Durée prévue : 8 minutes par commande."
    dites = {"tache": "Saisir la commande", "role": "Acheteur", "duree": "18 ans"}
    reponse = {"taches": [dites], "rattachements": [], "constats": []}
    trouvailles, _ = ex.extraire_document(client(ex.ETAPE_DOCUMENT, reponse), texte, CONTEXTE)
    assert trouvailles[0].contenu["duree"] == "8 minutes par commande"


def test_rattachement_etiquete_que_le_modele_a_manque() -> None:
    reponse: dict[str, object] = {"taches": [], "rattachements": [], "constats": []}
    trouvailles, _ = ex.extraire_document(client(ex.ETAPE_DOCUMENT, reponse), FICHE, CONTEXTE)
    assert [t.contenu for t in trouvailles] == [
        {"role": "Acheteur", "superieur": "Direction des achats", "service": "Achats"}
    ]
