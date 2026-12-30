"""Mini-langage des conditions et contrôles du format : chacun a son cas d'échec."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from repreneuria.sops.conditions import ConditionInvalide, evaluer, lire
from repreneuria.sops.registre import SopInvalide, lire_strict
from repreneuria.sops.schema import FicheAgent, Sop, ecrire_yaml, lire_sop
from repreneuria.sops.validation import ReferencesSop, controler

EXEMPLE = Path(__file__).parent / "exemple.yaml"
REFS = ReferencesSop(
    roles=frozenset({"comptable", "dirigeant"}),
    outils=frozenset({"gestion-commerciale", "messagerie"}),
    taches={"relancer-les-impayes": True},
)


def modifiee(changer: Callable[[dict[str, Any]], None]) -> Sop:
    contenu = yaml.safe_load(EXEMPLE.read_text("utf-8"))
    changer(contenu)
    return Sop.model_validate(contenu)


def test_l_exemple_de_la_fiche_est_accepte() -> None:
    assert controler(lire_sop(EXEMPLE), REFS) == []


def etape(i: int, **champs: Any) -> Callable[[dict[str, Any]], None]:
    return lambda s: s["etapes"][i].update(champs)


def sans(i: int, champ: str) -> Callable[[dict[str, Any]], None]:
    return lambda s: s["etapes"][i].pop(champ)


@pytest.mark.parametrize(
    ("changer", "message"),
    [
        (lambda s: s.pop("responsable"), "Aucun responsable"),
        (lambda s: s.pop("escalades"), "Aucune escalade"),
        (lambda s: s["outils_autorises"].remove("messagerie"), "n'est pas dans `outils_autor"),
        (lambda s: s["outils_autorises"].remove("gestion-commerciale"), "Entrée « factures_ech"),
        (etape(1, id="trier"), "en double"),
        (sans(0, "sortie"), "déclarer une `sortie` typée"),
        (sans(0, "type_agent"), "déclarer un `type_agent`"),
        (sans(0, "consigne"), "préciser `agent` et `consigne`"),
        (sans(0, "autonomie"), "fixer `autonomie`"),
        (etape(0, sortie={"categorie": "texte"}), "type « texte » inconnu"),
        (etape(0, sortie={"categorie": "litige | simple"}), "répondre « incertain »"),
        (etape(0, autonomie=3), "se justifie par une mesure"),
        (etape(1, autonomie=3), "le maximum d'un redacteur est 2"),
        (etape(1, autonomie=2), "démarre au niveau 1 au plus"),
        (sans(1, "validation"), "demande ensuite un vérificateur"),
        (sans(1, "validation"), "touche l'extérieur"),
        (sans(2, "condition"), "touche l'extérieur"),
        (etape(2, condition="validation.acceptee"), "l'accord donné à une autre étape"),
        (etape(2, action="payer", condition="montant > 10"), "« payer » touche l'extérieur"),
        (sans(2, "action"), "préciser `outil` et `action`"),
        (etape(1, condition="couleur == 'rouge'"), "« couleur » n'est produit par aucune"),
        (etape(1, condition="categorie == 'urgent'"), "ne vaut jamais « urgent »"),
        (etape(1, condition="categorie = 'x'"), "Signe inattendu"),
        (
            lambda s: s["etapes"].insert(0, {"id": "voir", "type": "humain"}),
            "dire qui la fait",
        ),
        (lambda s: s["etapes"].insert(0, {"id": "voir", "type": "regle"}), "demande une `cond"),
        (lambda s: s.update(responsable="role:inconnu"), "Rôle inconnu"),
        (lambda s: s["outils_autorises"].append("fax"), "Outil inconnu"),
        (lambda s: s["valeur_prevue"].update(taches=["tache:x"]), "Tâche inconnue"),
    ],
)
def test_chaque_controle_a_son_echec(
    changer: Callable[[dict[str, Any]], None], message: str
) -> None:
    problemes = controler(modifiee(changer), REFS)
    assert any(message in p for p in problemes), problemes


def test_capacite_differenciante_sans_niveau_3() -> None:
    def changer(s: dict[str, Any]) -> None:
        s["differenciante"] = True
        s["etapes"][0].update(autonomie=3, justification_autonomie="97 % acceptés sur 60")

    problemes = controler(modifiee(changer), REFS)
    assert problemes == ["Étape « trier » : capacité différenciante, aucun agent au niveau 3"]


def test_tache_sans_capture_confirmee() -> None:
    refs = REFS.model_copy(update={"taches": {"relancer-les-impayes": False}})
    (probleme,) = controler(lire_sop(EXEMPLE), refs)
    assert "sans voie de capture confirmée" in probleme


def test_fiche_absente_ou_du_mauvais_type() -> None:
    fiche = FicheAgent(
        agent="classeur-relance",
        type="analyste",
        service="recouvrement",
        mission="x",
        fiche_source="aucune",
        peut=("x",),
        ne_peut_pas=("x",),
        escalade=("x",),
        autonomie_max=1,
    )
    problemes = controler(lire_sop(EXEMPLE), REFS, {"classeur-relance": fiche})
    assert any("est un analyste, pas un classeur" in p for p in problemes)
    assert any("la fiche en permet 1" in p for p in problemes)
    assert any("aucune fiche pour l'agent « relanceur »" in p for p in problemes)


def test_aller_retour_yaml() -> None:
    sop = lire_sop(EXEMPLE)
    assert lire_sop(ecrire_yaml(sop)) == sop


def test_erreur_de_forme_lisible() -> None:
    with pytest.raises(SopInvalide, match=r"etapes\.0\.type"):
        lire_strict(EXEMPLE.read_text("utf-8").replace("type: agent", "type: robot", 1))
    with pytest.raises(SopInvalide, match="illisible"):
        lire_strict("- une\n- liste")


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("montant > 5000", True),
        ("montant <= 5000", False),
        ("litige", False),
        ("litige == faux et montant >= 6000", True),
        ("nom == 'Durand' ou litige", True),
        ("nom != 'Durand' et montant > 1 ou validation.acceptee", True),
    ],
)
def test_conditions(texte: str, attendu: bool) -> None:
    donnees = {
        "montant": 6000,
        "litige": False,
        "nom": "Durand",
        "validation": {"acceptee": True},
    }
    assert evaluer(lire(texte), donnees) is attendu


@pytest.mark.parametrize(
    "texte",
    [
        "",
        "montant >",
        "montant > 5000 montant",
        "5000 < montant",
        "__import__('os').system('ls')",
        "montant.__class__ == 'x'",
        'nom == "Durand"',
        "litige > vrai",
        "a == 'x' et",
        "montant > 12abc",
        "a" * 400,
    ],
)
def test_condition_refusee(texte: str) -> None:
    with pytest.raises(ConditionInvalide):
        lire(texte)


def test_un_champ_absent_n_est_pas_faux() -> None:
    with pytest.raises(ConditionInvalide, match="Champ absent"):
        evaluer(lire("montant > 10"), {})
    with pytest.raises(ConditionInvalide, match="comparé"):
        evaluer(lire("montant > 10"), {"montant": "12"})
