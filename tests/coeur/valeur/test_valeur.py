"""Les montants attendus sont calculés à la main, dans les commentaires."""

from typing import Any
from uuid import UUID

import pytest

from repreneuria.coeur.valeur.automatisabilite import mode_recommande, note
from repreneuria.coeur.valeur.controle import ComptesIncoherents
from repreneuria.coeur.valeur.cout import DonneesIncompletes, couts_des_taches
from repreneuria.coeur.valeur.donnees import (
    AffectationValeur,
    CompteValeur,
    DonneesValeur,
    PersonneValeur,
    RoleValeur,
    TacheValeur,
)
from repreneuria.coeur.valeur.leviers import (
    CouvertureComplete,
    DelaiDeReponse,
    DoubleCompte,
    EncaissementPlusRapide,
    ErreursEvitees,
    GainFinancier,
    LevierDeclare,
    SousTraitanceEvitee,
    StockAjuste,
)
from repreneuria.coeur.valeur.parametres import Notes, Parametres, parametres_de_depart
from repreneuria.coeur.valeur.valeur import Valorisation, valoriser
from repreneuria.coeur.valeur.vers_leviers import (
    leviers_declares,
    leviers_des_taches,
    montee_en_charge,
)
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif

P = parametres_de_depart()
ROLE, SAISIE, RELANCE, ACHETEE = (UUID(int=i) for i in range(1, 5))


def notes(valeur: float = 1, **autres: float) -> Notes:
    return Notes.model_validate({**dict.fromkeys(Notes.model_fields, valeur), **autres})


def donnees(saisie: dict[str, Any] | None = None, **autres: Any) -> DonneesValeur:
    """Un rôle de 4 personnes à 40 000 € : 60 % de saisie (96 000 €), 40 % de relance."""
    champs = {
        "compte": "641",
        "notes": notes(),
        "frequence_an": 10_000,
        "cout_modele_execution": 0.1,
    }
    base = {
        "roles": (
            RoleValeur(
                id=ROLE, intitule="ADV", effectif=4, cout_charge_moyen_an=40_000, heures_an=1600
            ),
        ),
        "comptes": (
            CompteValeur(numero="641", montant=112_000),
            CompteValeur(numero="645", montant=48_000),
        ),
        "taches": (
            TacheValeur(id=SAISIE, libelle="Saisie", **{**champs, **(saisie or {})}),
            TacheValeur(id=RELANCE, libelle="Relance", compte="641"),
        ),
        "affectations": (
            AffectationValeur(tache_id=SAISIE, role_id=ROLE, effectif_concerne=4, part_temps=0.6),
            AffectationValeur(tache_id=RELANCE, role_id=ROLE, effectif_concerne=4, part_temps=0.4),
        ),
    }
    return DonneesValeur.model_validate({**base, **autres})


CONFIRMEE = {"voie_capture": "embauche_evitee", "capture_confirmee": True}


def test_cout_d_une_tache() -> None:
    cout = couts_des_taches(donnees())[SAISIE]
    assert cout.cout_an == pytest.approx(96_000)  # 0,6 x 4 x 40 000
    assert cout.heures_an == pytest.approx(3840)
    assert cout.cout_horaire == pytest.approx(25)


def test_valeur_nette_en_trois_scenarios() -> None:
    saisie = valoriser(donnees(CONFIRMEE), P).taches[0]
    assert (saisie.note, saisie.mode) == (1, "automatise")
    # 96 000 x (0,60 | 0,725 | 0,85) x 0,70 - 10 000 x 0,10
    assert saisie.montants("bas").valeur_nette == pytest.approx(39_320)
    assert saisie.montants("central").valeur_nette == pytest.approx(47_720)
    assert saisie.montants("haut").valeur_nette == pytest.approx(56_120)


def test_supervision_outils_et_priorite() -> None:
    saisie = {
        **CONFIRMEE,
        "supervision_min_execution": 1.2,
        "cout_outils_an": 720,
        "risque": 0.25,
        "effort_jours": 30,
    }
    valeur = valoriser(donnees(saisie), P).taches[0]
    # supervision : 10 000 x 1,2 / 60 x 25 €/h = 5 000 ; fonctionnement : 1 000 + 5 000 + 720
    assert valeur.montants("central").cout_fonctionnement == pytest.approx(6720)
    assert valeur.montants("central").valeur_nette == pytest.approx(42_000)
    assert valeur.priorite() == pytest.approx(1050)  # 42 000 x 0,75 / 30


def test_sans_confirmation_la_valeur_est_nulle() -> None:
    valorisation = valoriser(donnees({"voie_capture": "embauche_evitee"}), P)
    assert [valorisation.total(s) for s in ("bas", "central", "haut")] == [0, 0, 0]
    (levier,) = leviers_des_taches(valorisation, "central", 5, P)
    assert levier.statut == "hypothese"
    assert leviers_des_taches(valoriser(donnees(), P), "central", 5, P) == []


@pytest.mark.parametrize(
    ("valeurs", "attendue", "mode"),
    [
        (notes(1), 1, "automatise"),
        (notes(0.5), 0.5, "augmente"),
        (notes(0, part_physique=1), 0.1, "humain"),
        (notes(1, part_physique=0), 0.2, "humain"),
        (notes(0, structure_entrees=1, tolerance_erreur=1), 0.2, "humain"),
        (notes(1, tolerance_erreur=0, part_relation=0), 0.7, "augmente"),  # 0,70 pile
        (notes(0, regles=1, part_relation=1, part_physique=0.01), 0.351, "augmente"),
    ],
)
def test_note_et_mode(valeurs: Notes, attendue: float, mode: str) -> None:
    assert note(valeurs, P) == pytest.approx(attendue)
    assert mode_recommande(note(valeurs, P), False, P) == mode


def test_une_capacite_differenciante_n_est_jamais_automatisee() -> None:
    assert mode_recommande(1, True, P) == "augmente"
    valeur = valoriser(donnees({**CONFIRMEE, "est_differenciante": True}), P).taches[0]
    assert valeur.mode == "augmente"
    assert valeur.montants("central").gain_brut == pytest.approx(20_160)  # 96 000 x 0,3 x 0,7


def test_ecart_de_comptes_refuse_et_nomme() -> None:
    comptes = [CompteValeur(numero="641", montant=112_000)]
    with pytest.raises(ComptesIncoherents, match="641\\+645 : attendu 112\u202f000,00"):
        valoriser(donnees(comptes=comptes), P)
    # 160 000 constatés : 2 % d'écart admis, pas davantage
    valoriser(donnees(comptes=[CompteValeur(numero="641", montant=163_000)]), P)
    with pytest.raises(ComptesIncoherents):
        valoriser(donnees(comptes=[CompteValeur(numero="641", montant=163_400)]), P)


def test_temps_incomplet_ou_tache_sans_compte() -> None:
    with pytest.raises(ComptesIncoherents, match="Temps du rôle ADV"):
        valoriser(donnees(affectations=donnees().affectations[:1]), P)
    with pytest.raises(ComptesIncoherents, match="sans compte"):
        valoriser(donnees({"compte": None}), P)


def test_personne_cle_comptee_dans_son_role() -> None:
    personne = PersonneValeur(
        id=ACHETEE, role_id=ROLE, pseudonyme="P-1", cout_charge_an=40_000, heures_an=1600
    )
    affectations = (
        *(a.model_copy(update={"effectif_concerne": 3}) for a in donnees().affectations),
        AffectationValeur(tache_id=RELANCE, personne_id=ACHETEE, part_temps=1),
    )
    valorisation = valoriser(donnees(personnes=[personne], affectations=affectations), P)
    assert [t.cout_an for t in valorisation.taches] == pytest.approx([72_000, 88_000])


def tache_achetee(**champs: Any) -> DonneesValeur:
    base = donnees()
    achetee = TacheValeur(
        id=ACHETEE,
        libelle="Paie externalisée",
        compte="622",
        cout_externe_an=10_000,
        notes=notes(),
        frequence_an=100,
        cout_modele_execution=0,
        voie_capture="sous_traitance_evitee",
        capture_confirmee=True,
        **champs,
    )
    return base.model_copy(
        update={
            "taches": (*base.taches, achetee),
            "comptes": (*base.comptes, CompteValeur(numero="622", montant=10_000)),
        }
    )


def test_tache_achetee() -> None:
    assert valoriser(tache_achetee(), P).total("central") == pytest.approx(6525)
    with pytest.raises(DonneesIncompletes, match="superviser"):
        valoriser(tache_achetee(supervision_min_execution=1), P)


def test_montee_en_charge() -> None:
    assert [montee_en_charge(d, P) for d in (0.5, 1, 2, 3, 7)] == [0, 0.3, 0.7, 1, 1]


def test_conversion_en_levier() -> None:
    (levier,) = leviers_des_taches(
        valoriser(donnees({**CONFIRMEE, "processus": "Commandes"}), P), "central", 2, P
    )
    assert (levier.statut, levier.categorie, levier.code_metrique) == ("valide", "COST_OPS", "OPEX")
    assert levier.delta_attendu == pytest.approx(-47_720 * 0.7)
    for morceau in ("Saisie : 96000 €", "0.725", "embauche_evitee", "70%"):
        assert morceau in levier.base_confiance
    vocabulaire_actif("distribution").controler_levier(levier)


def test_du_temps_rendu_a_la_vente_reste_une_hypothese() -> None:
    saisie = {"voie_capture": "reaffectation_vente", "capture_confirmee": True}
    (levier,) = leviers_des_taches(valoriser(donnees(saisie), P), "central", 5, P)
    assert levier.statut == "hypothese"


def declares(taches: frozenset[UUID] = frozenset({SAISIE})) -> list[LevierDeclare]:
    commun: dict[str, Any] = {
        "libelle": "x",
        "taches": taches,
        "origine_chiffres": "Balance 2025",
        "confirme": True,
    }
    return [
        SousTraitanceEvitee(cle="a", montant_achete_an=50_000, part_reprise=0.4, **commun),
        ErreursEvitees(
            cle="b", avoirs_an=30_000, cout_reprises_an=10_000, part_evitee=0.25, **commun
        ),
        GainFinancier(cle="c", penalites_evitees_an=2000, escomptes_obtenus_an=3000, **commun),
        EncaissementPlusRapide(cle="d", jours_gagnes=8, **commun),
        StockAjuste(cle="e", part_reduite=0.1, **commun),
        DelaiDeReponse(
            cle="f",
            devis_an=5000,
            hausse_taux_transformation=0.02,
            panier_moyen=800,
            taux_marge_brute=0.25,
            **commun,
        ),
        CouvertureComplete(
            cle="g",
            dossiers_non_relances_an=1000,
            taux_de_succes_relance=0.05,
            valeur_moyenne=600,
            taux_marge_brute=0.25,
            **commun,
        ),
    ]


def test_leviers_autres_que_le_temps() -> None:
    leviers = leviers_declares(declares(), valoriser(donnees(), P), 5, P)
    assert [(x.code_metrique, round(x.delta_attendu, 6), x.statut) for x in leviers] == [
        ("OPEX", -20_000, "valide"),
        ("OPEX", -10_000, "valide"),
        ("FCF_ANNUAL", 5000, "valide"),
        ("DSO", -8, "valide"),
        ("DIO", -0.1, "valide"),
        ("REVENUE", 20_000, "hypothese"),
        ("REVENUE", 7500, "hypothese"),
    ]
    for levier in leviers:
        vocabulaire_actif("distribution").controler_levier(levier)


def test_refus_du_double_compte() -> None:
    sous_traitance = declares()[0]
    vide: Valorisation = valoriser(donnees(), P)
    copie = sous_traitance.model_copy(update={"cle": "z"})
    with pytest.raises(DoubleCompte):
        leviers_declares([sous_traitance, copie], vide, 5, P)
    ailleurs = copie.model_copy(update={"taches": frozenset({RELANCE})})
    assert len(leviers_declares([sous_traitance, ailleurs], vide, 5, P)) == 2
    with pytest.raises(DoubleCompte, match="voie de capture"):
        meme = sous_traitance.model_copy(update={"taches": frozenset({ACHETEE})})
        leviers_declares([meme], valoriser(tache_achetee(), P), 5, P)


def test_parametres_incoherents() -> None:
    brut = P.model_dump()
    brut["poids_automatisabilite"]["regles"] = 0.5
    with pytest.raises(ValueError, match="poids"):
        Parametres.model_validate(brut)
