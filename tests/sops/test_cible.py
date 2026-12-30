"""Processus actuel et SOP cible, sur l'organisation écrite à la main d'E5."""

import json

import pytest

from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga.scoring import LigneTache
from repreneuria.sops.actuel import placer, reconstituer
from repreneuria.sops.bibliotheque import bibliotheque, fiche, parametres_sop
from repreneuria.sops.cible import ETAPE_MODELE, SopEcrite, ecrire_sop, precision_acceptable
from repreneuria.sops.schema import AUTONOMIE_MAXIMALE
from repreneuria.sops.validation import controler
from tests.design_orga.outils import PROCESSUS, ligne, tache, vue

P = parametres_sop()
TACHES = (
    tache("Ouvrir le courrier", "Vendeur", "Vendre", 0.1, "Messagerie", frequence=10_000),
    tache("Saisir les commandes", "Vendeur", "Vendre", 0.3, "CRM", "ERP", frequence=10_000),
    tache("Contrôler les prix", "Vendeur", "Vendre", 0.2, "ERP", frequence=10_000),
    tache("Débloquer les litiges", "Chef des ventes", "Vendre", 0.4, frequence=500),
    tache(
        "Confirmer les délais aux clients", "Vendeur", "Vendre", 0.4, "Messagerie", frequence=8000
    ),
    tache("Animer l'équipe", "Chef des ventes", "Vendre", 0.6, "CRM", frequence=50),
)
CONFIRMEE = {"confirmee": True, "valeur": {"bas": 1, "central": 2, "haut": 3}}
LIGNES = [
    ligne("Ouvrir le courrier", "Vendeur", "Vendre", "augmente", 0.1, type_agent="classeur"),
    ligne(
        "Saisir les commandes", "Vendeur", "Vendre", "automatise", 1, type_agent="extracteur",
        **CONFIRMEE,
    ),
    ligne("Contrôler les prix", "Vendeur", "Vendre", "automatise", 1, type_agent="rapprocheur"),
    ligne(
        "Débloquer les litiges", "Chef des ventes", "Vendre", "augmente", 0.1,
        type_agent="classeur",
    ),
    ligne(
        "Confirmer les délais aux clients", "Vendeur", "Vendre", "automatise", 1,
        type_agent="coordinateur",
    ),
    ligne("Animer l'équipe", "Chef des ventes", "Vendre", "humain", 0),
]  # fmt: skip
VUE = vue(taches=TACHES)


def ecrire(lignes: list[LigneTache] = LIGNES, client: ClientModele | None = None) -> SopEcrite:
    actuel = reconstituer("Vendre", lignes, VUE, P)
    return ecrire_sop(actuel, lignes, VUE, "Essai", client, P, parametres_de_depart())


def test_place_d_une_tache_dans_le_flux() -> None:
    assert placer(9000, 10_000, P) == "flux"
    assert placer(500, 10_000, P) == "exception"
    assert placer(50, 10_000, P) == "autre_rythme"
    assert placer(None, 10_000, P) == "flux"


def test_processus_actuel() -> None:
    actuel = reconstituer("Vendre", LIGNES, VUE, P)
    assert [e.id for e in actuel.etapes][:3] == [
        "ouvrir-le-courrier",
        "saisir-les-commandes",
        "controler-les-prix",
    ]
    assert {e.type for e in actuel.etapes} == {"humain"}
    saisie = actuel.etapes[1]
    assert saisie.remarques == ("Ressaisie possible entre CRM et ERP",)
    assert actuel.executions_an == 10_000
    assert "Aucune procédure écrite" in actuel.questions[0]
    assert any("Avec quel outil" in q and "litiges" in q for q in actuel.questions)
    livrer = reconstituer("Livrer", [], VUE, P)
    assert PROCESSUS[1].est_ecrit
    assert livrer.procedure_ecrite


def test_enchainement_cible() -> None:
    sop = ecrire().sop
    assert controler(sop) == []
    assert [(e.id, e.type) for e in sop.etapes] == [
        ("ouvrir-le-courrier", "agent"),
        ("saisir-les-commandes", "agent"),
        ("controler-les-prix", "agent"),
        ("debloquer-les-litiges", "humain"),
        ("enregistrer", "outil"),
        ("confirmer-les-delais-aux-clients", "agent"),
        ("controler-confirmer-les-delais-aux-clients", "agent"),
        ("envoyer-confirmer-les-delais-aux-clients", "outil"),
    ]
    etapes = {e.id: e for e in sop.etapes}
    # Un écart revient à un humain, qui décide si le dossier continue.
    assert etapes["debloquer-les-litiges"].condition == "statut == 'ecart'"
    assert etapes["enregistrer"].condition == ("statut == 'conforme' ou decision == 'poursuivre'")
    assert etapes["envoyer-confirmer-les-delais-aux-clients"].condition == (
        "validation.acceptee et statut == 'conforme' ou "
        "validation.acceptee et decision == 'poursuivre'"
    )
    assert sop.assemblage == "chaine-de-traitement"
    assert sop.valeur_prevue.taches == ("tache:saisir-les-commandes",)
    assert sop.valeur_prevue.gain_net_an_eur == {"bas": 1, "central": 2, "haut": 3}


def test_autonomie_de_depart() -> None:
    etapes = {e.id: e for e in ecrire().sop.etapes}
    assert etapes["ouvrir-le-courrier"].autonomie == 1  # tâche assistée
    assert etapes["saisir-les-commandes"].autonomie == 2  # automatisée, reste dans l'entreprise
    assert etapes["confirmer-les-delais-aux-clients"].autonomie == 1  # touche un client
    assert etapes["confirmer-les-delais-aux-clients"].exterieur
    assert all((e.autonomie or 0) <= 2 for e in etapes.values())


def test_volumes_chiffres() -> None:
    v = ecrire().sop.volumes
    assert v is not None
    # Tri et confirmation validés à chaque fois ; saisie et contrôle sur un cinquième
    assert v.validation_an_h == round((10_000 + 8_000 + 2 * 2_000) / 60)
    assert v.temps_libere_an_h == round(3.1 * 1600)


def test_les_appels_restent_humains() -> None:
    lignes = [*LIGNES]
    taches = (tache("Orienter les appels", "Vendeur", "Vendre", 0.1, "CRM", frequence=10_000),)
    lignes[0] = ligne(
        "Orienter les appels", "Vendeur", "Vendre", "augmente", 0.1, type_agent="classeur"
    )
    v = vue(taches=(*taches, *TACHES[1:]))
    ecrite = ecrire_sop(
        reconstituer("Vendre", lignes, v, P), lignes, v, "Essai", None, P, parametres_de_depart()
    )
    premiere = ecrite.sop.etapes[0]
    assert (premiere.type, premiere.sortie) == (
        "humain",
        {"categorie": "a-traiter | autre | incertain"},
    )
    assert any("la voix n'est pas prise en charge" in a for a in ecrite.alertes)
    assert controler(ecrite.sop) == []


@pytest.mark.parametrize(
    ("texte", "admise"),
    [
        ("Vérifie que la commande porte bien une référence du client.", True),
        ("Accorde 10 % de remise sur la commande d'un client fidèle.", False),
        ("Regarde les champs date_piece et montant de la commande.", False),
        ("Chante une chanson douce pour endormir les voisins.", False),
        ("Saisis la commande.", False),
        ("commande " * 40, False),
    ],
)
def test_precision_du_modele_controlee(texte: str, admise: bool) -> None:
    assert precision_acceptable(texte, "Saisir les commandes") is admise


def test_le_modele_ajoute_sans_remplacer() -> None:
    bonne = "Vérifie que la commande porte bien une référence du client."
    reponses = [json.dumps({"precision": c}) for c in ("Trie 3 lettres du courrier.", bonne)]
    reponses += [json.dumps({"precision": "x"})] * 2
    client = ClientModele(TransportFactice({ETAPE_MODELE: reponses}), "factice", lambda _: None)
    ecrite = ecrire(client=client)
    etapes = {e.id: e for e in ecrite.sop.etapes}
    base = bibliotheque().types["extracteur"].consigne
    assert etapes["saisir-les-commandes"].consigne == f"Saisir les commandes. {base} {bonne}"
    assert etapes["ouvrir-le-courrier"].consigne == (
        f"Ouvrir le courrier. {bibliotheque().types['classeur'].consigne}"
    )
    assert ecrite.precisions_refusees == 3


def test_bibliotheque_complete() -> None:
    b = bibliotheque()
    assert set(b.types) == set(AUTONOMIE_MAXIMALE)
    f = fiche("extracteur", "comptabilite-fournisseurs")
    assert "payer ou programmer un paiement" in f.ne_peut_pas
    assert f.fiche_source == "agency-agents/specialized/accounts-payable-agent.md"
    assert fiche("analyste", "direction").fiche_source == "aucune"
