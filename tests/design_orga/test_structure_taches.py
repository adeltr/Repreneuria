"""Options, rôles, droits de décision et règles propres aux agents."""

import pytest

from repreneuria.coeur.valeur.automatisabilite import note
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.design_orga import structure as struc
from repreneuria.design_orga.diagnostic import diagnostiquer
from repreneuria.design_orga.libelles import agent_pour, service_pour
from repreneuria.design_orga.parametres import parametres_design
from repreneuria.design_orga.scoring import sops_candidates
from repreneuria.design_orga.taches import AttributsDits, _ou_prudent, notes_depuis, voie_proposee
from tests.design_orga.outils import ligne, vue

P = parametres_design()
DOMAINES = {
    "Garder les clients": "Vendre et fidéliser",
    "Livrer à l'heure": "Produire ou délivrer le service",
    "Encaisser à temps": "Gérer les finances",
}
LIGNES = [
    ligne("Valider les remises", "Gérant", "Vendre", "humain", 0),
    ligne("Rédiger les devis", "Vendeur", "Vendre", "augmente", 1.0),
    ligne("Saisir les commandes", "Vendeur", "Vendre", "automatise", 2.0),
    ligne("Relancer les impayés", "Comptable", "Encaisser", "augmente", 0.5),
]


def test_notes_tirees_des_categories() -> None:
    p = parametres_de_depart()
    saisie = notes_depuis("structurees", "explicites", "information", "forte", "oui")
    assert note(saisie, p) == pytest.approx(1)
    port = notes_depuis("structurees", "explicites", "physique", "forte", "oui")
    assert note(port, p) == p.plafond_tache_physique
    visite = notes_depuis("non_structurees", "jugement", "relation", "nulle", "non")
    assert note(visite, p) == pytest.approx(0.10)


def test_voie_de_capture_proposee() -> None:
    assert voie_proposee("information", "devis", 8, 0.6) == "reaffectation_vente"
    assert voie_proposee("information", "achats", 9, 0.4) == "depart_non_remplace"
    assert voie_proposee("information", "achats", 3, 0.4) == "embauche_evitee"
    # Une personne seule : quelques heures gagnées ne suppriment aucun poste
    assert voie_proposee("information", "achats", 1, 0.9) == "confort"
    assert voie_proposee("physique", "achats", 26, 0.9) == "confort"


def test_options_notees_et_comparables() -> None:
    options = struc.construire_options(vue(), DOMAINES, ["Garder les clients"], P)
    assert [o.nom for o in options] == ["Par fonction", "Par parcours client", "Par site"]
    for o in options:
        # Tout le monde a une place, sauf le dirigeant
        assert sum(u.effectif for u in o.unites) == 30
        assert set(o.notes) == set(struc.CRITERES)
        assert all(1 <= n <= 5 for n in o.notes.values())
    sites = {u.nom: u for u in options[2].unites}
    assert set(sites["Dépôt nord"].roles) == {"Chef du dépôt nord", "Préparateur"}


def test_criteres_tires_du_diagnostic() -> None:
    criteres = struc.choisir_criteres(diagnostiquer(vue(), P, 3_650_000))
    assert criteres[0] == "etendue"  # premier constat : l'équipe du dépôt
    assert 4 <= len(criteres) <= 6


def test_roles_cibles() -> None:
    roles = {r.intitule: r for r in struc.roles_cibles(vue(), LIGNES, P)}
    vendeur = roles["Vendeur"]
    # 6 - 3 libérés + 15 % de supervision
    assert vendeur.charge_apres == pytest.approx(3.45)
    assert vendeur.a_redefinir
    assert vendeur.escalade == "Chef des ventes"
    assert not roles["Comptable"].a_redefinir


def test_le_dirigeant_delegue_ses_decisions_frequentes() -> None:
    (d,) = struc.decisions(vue(), LIGNES, P)
    assert d.libelle == "Valider les remises"
    assert (d.lettres["D"], d.lettres["A"]) == ("Chef des ventes", "Gérant")
    assert "700 fois par an" in d.note


def controler(lignes: list, differenciants: list[str] | None = None) -> list[str]:  # type: ignore[type-arg]
    v = vue()
    roles, choix = struc.roles_cibles(v, lignes, P), struc.decisions(v, lignes, P)
    return struc.controler(roles, choix, lignes, differenciants or [], v, P)


def test_regles_propres_aux_agents() -> None:
    assert controler(LIGNES) == ["Vendeur : la charge baisse de 42 %, rôle à redéfinir"]
    with pytest.raises(struc.DesignInvalide, match="différenciante"):
        controler(LIGNES, ["Vendre"])
    agent = struc.DecisionCible(libelle="Payer", lettres={"D": "Agent analyste"}, note="")
    with pytest.raises(struc.DesignInvalide, match="décideur humain"):
        struc.controler([], [agent], [], [], vue(), P)


def test_trop_de_sops_a_valider() -> None:
    lignes = [ligne(f"T{i}", "Chef des ventes", f"P{i}", "augmente", 0.01) for i in range(6)]
    assert any("6 SOPs à valider" in x for x in controler(lignes))


def test_sop_candidate_par_processus() -> None:
    confirmee = ligne(
        "Lettrer",
        "Comptable",
        "Encaisser",
        "automatise",
        1.0,
        confirmee=True,
        valeur={"bas": 10, "central": 20, "haut": 30},
    )
    premiere, seconde = sops_candidates([*LIGNES, confirmee])
    assert (premiere.processus, premiere.valeur["central"], premiere.a_confirmer) == (
        "Encaisser",
        20,
        1,
    )
    assert seconde.taches == ("Rédiger les devis", "Saisir les commandes")  # sans la tâche humaine
    assert seconde.valeur["central"] == 0


def test_categorie_hors_liste_remplacee_par_la_plus_prudente() -> None:
    dits = AttributsDits(
        numero=1,
        entrees="information",  # le modèle confond deux champs
        regles="explicites",
        nature="information",
        tolerance_erreur="forte",
        donnees_disponibles="oui",
        type_agent="magicien",
        service="achats",
        justification="x",
    )
    valeurs, refusees = _ou_prudent(dits)
    assert refusees == ["entrees", "type_agent"]
    assert (valeurs["entrees"], valeurs["type_agent"]) == ("non_structurees", None)
    assert (valeurs["regles"], valeurs["service"]) == ("explicites", "achats")


def test_agent_et_service_par_regles() -> None:
    assert agent_pour("Lettrer les règlements", "verificateur") == "rapprocheur"
    assert agent_pour("Relancer les impayés", None) == "coordinateur"
    assert agent_pour("Méditer", "analyste") == "analyste"  # aucune règle : avis du modèle
    assert service_pour("Payer les fournisseurs", "achats") == "comptabilite_fournisseurs"
    assert service_pour("Répondre aux demandes de prix", None) == "devis"
    assert service_pour("Approvisionner", None) == "achats"


def test_relais_pour_une_equipe_trop_large() -> None:
    (relais,) = struc.relais_a_nommer(vue(), P)
    assert relais.startswith("Chef du dépôt nord : 20 personnes. Nommer 2 chefs d'équipe")
    assert "10 personnes chacun" in relais
