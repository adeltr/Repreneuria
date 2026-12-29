import json
from datetime import date

import pytest

from repreneuria.avant_rachat import dependance as dep
from repreneuria.avant_rachat import moats
from repreneuria.avant_rachat.finance import analyser
from repreneuria.avant_rachat.intelligence import Pairs, Position
from repreneuria.avant_rachat.parametres import parametres_screening
from repreneuria.avant_rachat.potentiel import ReferentielMetiers, estimer, referentiel_metiers
from repreneuria.coeur.modeles.client import ClientModele, TransportFactice
from repreneuria.coeur.valeur.parametres import parametres_de_depart
from repreneuria.donnees.reel.ratios import Distribution
from tests.avant_rachat.outils import TROIS_ANS

P = parametres_screening()
FINANCE = analyser(TROIS_ANS, "essai", date(2025, 6, 1), 24)


def pairs(quartile_marge: int, quartile_ebe: int) -> Pairs:
    def position(nom: str, cible: float, quartile: int) -> Position:
        d = Distribution(
            indicateur=nom, effectif=40, premier_quartile=0.05, mediane=0.08, troisieme_quartile=0.3
        )
        return Position(distribution=d, cible=cible, quartile=quartile)

    return Pairs(
        code_naf="46.69B",
        effectif=50,
        exploitables=40,
        elargi=False,
        croissance_mediane=0.01,
        positions=(
            position("Taux de marge brute", 0.4, quartile_marge),
            position("Taux d'EBE", 0.1, quartile_ebe),
        ),
    )


def notes(*arguments: object, **champs: object) -> dict[str, moats.NoteMoat]:
    return {n.type: n for n in moats.noter(FINANCE, *arguments, **champs)}  # type: ignore[arg-type]


def test_echelle_selon_la_place_parmi_les_pairs() -> None:
    assert [notes(pairs(2, q))["echelle"].note for q in (1, 2, 3, 4)] == [0, 0, 1, 2]
    assert (
        "10,0 %, pour une médiane de 8,0 % sur 40 pairs" in notes(pairs(2, 4))["echelle"].faits[0]
    )


def test_sans_donnee_pas_de_note() -> None:
    n = notes(None)
    assert {x.note for x in n.values()} == {None}
    assert {x.etat for x in n.values()} == {"a_confirmer"}
    sujets = [q.sujet for q in moats.questions(list(n.values()))]
    assert sujets.count("MOAT de données") == 6


def test_une_note_sans_fait_est_interdite() -> None:
    with pytest.raises(ValueError, match="sans fait"):
        moats.NoteMoat(type="marque", note=1, faits=(), etat="estime")


def test_moat_de_donnees() -> None:
    champs = dict.fromkeys(("exclusivite", "profondeur", "structure", "fraicheur"), 3)
    grille = {**champs, "utilite_ia": 3, "droits": 3, "faits": ("11 ans de ventes",)}
    assert moats.GrilleDonnees.model_validate(grille).note() == 3
    # Abondantes mais inexploitables : aucune protection
    sans_droit = moats.GrilleDonnees.model_validate({**grille, "droits": 1})
    assert sans_droit.note() == 0
    assert notes(None, grille=sans_droit)["donnees"].note == 0


def test_indices_releves_par_le_modele_et_verifies() -> None:
    reponse = {
        "indices": [
            {"type": "emplacement", "document": "x", "extrait": "Distribution exclusive\nici"},
            {"type": "marque", "document": "x", "extrait": "extrait inventé"},
        ]
    }
    client = ClientModele(
        TransportFactice({"moats": [json.dumps(reponse)]}), "factice", lambda _: None
    )
    indices = moats.relever_indices(client, {"accord.md": "Clause : distribution  exclusive ici."})
    assert indices == []  # la casse diffère : ce n'est pas mot pour mot
    client = ClientModele(
        TransportFactice({"moats": [json.dumps(reponse)]}), "factice", lambda _: None
    )
    indices = moats.relever_indices(client, {"accord.md": "Clause. Distribution  exclusive ici."})
    assert [(i.type, i.document) for i in indices] == [("emplacement", "accord.md")]
    note = notes(None, indices)["emplacement"]
    assert (note.note, note.etat) == (1, "estime")


def test_dependance_par_defaut() -> None:
    d = dep.evaluer(dep.MesuresDependance(), 1_000_000, 200_000, P)
    assert d.score == pytest.approx(70)
    assert d.part_par_defaut == 1
    # 1 000 000 x 0,15 x 0,70 x 0,30
    assert d.perte["central"] == pytest.approx(31_500)
    assert d.perte["bas"] > d.perte["central"] > d.perte["haut"]
    assert len(dep.questions(d)) == 6
    # Jamais plus de 40 % de l'EBITDA
    assert dep.evaluer(dep.MesuresDependance(), 1_000_000, 50_000, P).perte["bas"] == 20_000


def test_dependance_mesuree() -> None:
    mesures = dep.MesuresDependance(
        part_trois_premiers_clients=0.25,
        part_suivie_par_une_personne=0.2,
        part_recurrente=0.8,
        part_processus_ecrits=0.4,
        part_taches_a_personne_unique=0.3,
        part_fonctions_avec_second=1,
    )
    d = dep.evaluer(mesures, 1_000_000, 200_000, P)
    # 25 x 0,25/0,50 + 25 x 0,2 + 15 x 0,2 + 15 x 0,6 + 10 x 0,3 + 10 x 0
    assert d.score == pytest.approx(32.5)
    assert (d.part_par_defaut, dep.questions(d)) == (0, [])


def test_mesure_des_ventes() -> None:
    factures = [("A", date(2024, m, 1), 50.0) for m in range(1, 13)]
    factures += [("B", date(2024, 1, 1), 200.0), ("C", date(2024, 2, 1), 100.0)]
    factures += [("D", date(2024, 3, 1), 100.0)]
    m = dep.mesurer_ventes(factures)
    assert m.part_trois_premiers_clients == pytest.approx(0.9)
    assert m.part_recurrente == pytest.approx(0.6)
    assert dep.mesurer_ventes([]) == dep.MesuresDependance()


def test_potentiel_calcule_a_la_main() -> None:
    ref = ReferentielMetiers.model_validate(
        {
            "statut": "propose",
            "profils": {"facile": [1, 1, 1, 1, 1, 1], "physique": [1, 1, 1, 1, 1, 0]},
            "metiers": {
                "compta": {"nom": "Compta", "taches": {"facile": [1, 2]}},
                "depot": {"nom": "Dépôt", "taches": {"facile": [3], "physique": [4]}},
            },
            "secteurs": {"generic": {"compta": 0.25, "depot": 0.75}},
        }
    )
    ia = estimer(1_000_000, "inconnu", parametres_de_depart(), P, ref)
    # Comptabilité : 250 000 x 1 x 0,725 x 0,20. Dépôt : métier physique, rien.
    assert ia.gain_brut["central"] == pytest.approx(36_250)
    assert ia.gain_net["central"] == pytest.approx(25_375)  # 30 % de coûts
    assert [m.mode for m in ia.metiers] == ["automatise", "humain"]


def test_referentiel_livre() -> None:
    ref = referentiel_metiers()
    assert sum(len(t) for m in ref.metiers.values() for t in m.taches.values()) == 182
    ia = estimer(1, "distribution", parametres_de_depart(), P)
    modes = {m.metier: m.mode for m in ia.metiers}
    assert modes["Préparation de commandes"] == modes["Livraison"] == "humain"
    assert not ia.notes_relues
    # Les fonctions support s'automatisent plus que la production : l'ordre doit tenir
    generique = estimer(1, "generic", parametres_de_depart(), P)
    assert ia.gain_net["central"] > generique.gain_net["central"]
