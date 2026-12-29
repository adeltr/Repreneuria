"""Diagnostic, classe et maturité des capacités, sur une organisation écrite à la main."""

import json

import pytest

from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.vocabulaire.contrat import CapaciteType
from repreneuria.coeur.vocabulaire.registre import EXTENSIONS
from repreneuria.design_orga import capacites as cap
from repreneuria.design_orga import diagnostic as diag
from repreneuria.design_orga.parametres import parametres_design
from tests.design_orga.outils import PROCESSUS, ref, role, vue

P = parametres_design()


def test_structure_mesuree() -> None:
    v = vue()
    assert diag.niveaux(v) == 3
    chef = v.role(ref("Chef du dépôt nord"))
    assert chef is not None
    assert v.subordonnes(chef) == 20
    # Deux chefs se partagent l'équipe
    deux = tuple(r.model_copy(update={"effectif": 2}) if r.id == chef.id else r for r in v.roles)
    assert vue(roles=deux).subordonnes(deux[3]) == 10


def test_une_boucle_hierarchique_ne_bloque_pas() -> None:
    a, b = role("A", 1, "B", "x"), role("B", 1, "A", "x")
    assert diag.niveaux(vue(roles=(a, b), taches=())) == 0


def test_personne_unique_et_ressaisies() -> None:
    v = vue()
    assert {t.libelle for t in diag.taches_a_personne_unique(v)} == {
        "Valider les remises",
        "Suivre les gros clients",
        "Animer l'équipe",
        "Encadrer le dépôt",
    }
    assert [t.libelle for t in diag.ressaisies(v)] == ["Saisir les commandes"]


def test_doublons_entre_sites() -> None:
    roles = (*vue().roles, role("Chef du dépôt sud", 1, "Gérant", "Dépôt sud"))
    assert diag.doublons_entre_sites(vue(roles=roles)) == [
        ("Chef du dépôt nord", "Chef du dépôt sud")
    ]


def test_constats_et_enjeux() -> None:
    d = diag.diagnostiquer(vue(), P, chiffre_affaires=3_650_000)
    constats = {c.titre: c for c in d.constats}
    encadrement = constats["Des équipes trop larges pour un seul encadrant"]
    assert encadrement.enjeu == 800_000  # 20 préparateurs à 40 000
    assert [c.source for c in encadrement.citations] == ["comite.md"]
    # 15 jours de 10 000 euros de ventes
    assert constats[
        "Les clients paient en retard et les relances n'ont pas de règle"
    ].enjeu == pytest.approx(150_000)
    remises = constats["Des décisions courantes remontent au dirigeant"]
    assert remises.faits == ("Valider les remises : 700 fois par an",)
    assert remises.enjeu == 40_000  # 40 % de 100 000
    assert [c.enjeu for c in d.constats] == sorted((c.enjeu for c in d.constats), reverse=True)
    assert len(d.constats) <= 7
    assert all(1 <= n <= 5 for n in d.notes.values())
    # 50 % sur trois clients : plus du double du repère
    assert d.notes["Stratégie"] == 3


def test_entreprise_saine_sans_constat() -> None:
    roles = (role("Gérant", 2, None, "Direction"), role("Vendeur", 6, "Gérant", "Commerce"))
    ecrits = tuple(p.model_copy(update={"est_ecrit": True}) for p in PROCESSUS)
    saine = vue(roles=roles, taches=(), processus=ecrits, indicateurs={}, phrases=())
    assert diag.diagnostiquer(saine, P, 1).constats == ()


@pytest.mark.parametrize(
    "nom", ["Le service achats", "ERP", "Gérer l'ERP", "Direction commerciale"]
)
def test_un_service_ou_un_outil_n_est_pas_une_capacite(nom: str) -> None:
    with pytest.raises(cap.LibelleInvalide):
        cap.controler_libelle(nom)


def test_les_capacites_types_sont_bien_nommees() -> None:
    for secteur in EXTENSIONS:
        for t in cap.types_de_capacites(secteur):
            assert cap.controler_libelle(t.nom)
            assert t.domaine in cap.DOMAINES


def test_classe_fondee_sur_un_moat() -> None:
    t = CapaciteType("Garder les clients", "Vendre et fidéliser", ("donnees", "marque"))
    assert cap.classer(t, {}, 2)[0] == "necessaire"
    assert cap.classer(t, {"marque": (1, "peu")}, 2)[0] == "necessaire"
    classe, raison, moat = cap.classer(t, {"marque": (2, "avis"), "donnees": (3, "prix")}, 2)
    assert (classe, moat) == ("differenciante", "donnees")
    assert "prix" in raison
    assert cap.classer(cap.COMMUNES[0], {"donnees": (3, "x")}, 2)[0] == "support"


def test_maturite_la_plus_basse() -> None:
    maturite, faits = cap.mesurer_maturite(vue(), PROCESSUS[1:2])  # Livrer
    # Un titulaire unique sur deux tâches, tout est écrit, ERP seul, données, une unité
    assert maturite.model_dump() == {
        "personnes": 3,
        "processus": 3,
        "technologie": 3,
        "donnees": 3,
        "gouvernance": 3,
    }
    vendre, _ = cap.mesurer_maturite(vue(), PROCESSUS[:1])
    assert (vendre.personnes, vendre.processus, vendre.technologie) == (2, 1, 2)
    assert faits["personnes"] == "1 tâches sur 2 à un seul titulaire"


def test_le_modele_ne_sort_pas_de_la_liste() -> None:
    reponse = {
        "processus": [
            {"numero": 1, "capacite": "garder les clients"},
            {"numero": 2, "capacite": "Dominer le marché"},
            {"numero": 9, "capacite": "Garder les clients"},
        ]
    }
    client = ClientModele(
        TransportFactice({cap.ETAPE: [json.dumps(reponse)]}), "factice", lambda _: None
    )
    types = [CapaciteType("Garder les clients", "Vendre et fidéliser")]
    assert cap.rattacher(client, PROCESSUS, types) == {ref("Vendre"): "Garder les clients"}
