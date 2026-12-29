"""Durées dites, plan d'entretiens, agent, questionnaire."""

import pytest

from repreneuria.apres_rachat import questionnaire as q
from repreneuria.apres_rachat.entretiens.agent import Guide, mener, transcrire
from repreneuria.apres_rachat.entretiens.plan import RoleAEntendre, proposer_plan
from repreneuria.apres_rachat.temps import Frequence, frequence_annuelle, minutes, part_du_temps


@pytest.mark.parametrize(
    ("dit", "part"),
    [
        ("un bon tiers de la semaine", 0.35),
        ("à peu près la moitié du temps", 0.5),
        ("deux jours par semaine", 0.4),
        ("7 heures par semaine", 0.2),
        ("environ 15 % de mon temps", 0.15),
        ("une demi-journée par semaine", 0.1),
        ("ça dépend", None),
        ("250 %", None),
    ],
)
def test_part_du_temps(dit: str, part: float | None) -> None:
    assert part_du_temps(dit) == (None if part is None else pytest.approx(part))


@pytest.mark.parametrize(
    ("dit", "attendu"),
    [
        ("9 fois par jour environ", Frequence(par_an=2025, portee="personne")),
        ("une cinquantaine par jour à nous tous", Frequence(par_an=11250, portee="equipe")),
        ("à peu près tous les jours", Frequence(par_an=225, portee="personne")),
        ("chaque semaine", Frequence(par_an=45, portee="personne")),
        ("deux fois par mois", Frequence(par_an=24, portee="personne")),
        ("de temps en temps", None),
    ],
)
def test_frequence(dit: str, attendu: Frequence | None) -> None:
    assert frequence_annuelle(dit) == attendu


def test_minutes() -> None:
    assert minutes("8 minutes par commande") == 8
    assert minutes("1 h 30") == 90
    assert minutes("une demi-heure") == 30
    assert minutes("vite") is None


def test_plan_couvre_la_direction_et_chaque_role() -> None:
    roles = [RoleAEntendre(intitule=f"D{i}", effectif=1, est_direction=True) for i in range(7)]
    roles += [RoleAEntendre(intitule=f"R{i}", effectif=4 * (i + 1)) for i in range(20)]
    plan = proposer_plan(roles)
    assert [x.role for x in plan] == [r.intitule for r in roles]
    assert all(x.entretiens >= 1 for x in plan)
    assert 20 <= sum(x.entretiens for x in plan) <= 40
    petit = proposer_plan([RoleAEntendre(intitule=f"R{i}", effectif=30) for i in range(7)])
    assert sum(x.entretiens for x in petit) == 21


def test_agent_relance_une_reponse_vague() -> None:
    guide = Guide(role="Acheteur", taches_connues=("Consulter les fournisseurs",), outils=("ERP",))
    reponses = {
        "Quel est votre rôle": "Acheteur",
        "Que faites-vous": "Je négocie les prix",
        "Combien de fois": "deux fois par semaine",
        "Quelle part": "la moitié du temps",
        "Avec quel outil": "au téléphone",
        "Et ensuite": "C'est tout.",
        "Faites-vous aussi": "Non",
        "Qu'est-ce qui": "Les fichiers",
        "Y a-t-il": "Non",
    }
    echanges = mener(guide, lambda x: next(r for d, r in reponses.items() if x.startswith(d)))
    assert [e.question.split(" ?")[0].split(",")[0] for e in echanges][1:5] == [
        "Que faites-vous au quotidien",
        "Combien de fois",
        "Quelle part de votre temps cela prend-il",
        "Avec quel outil (ERP",
    ]
    assert any("Consulter les fournisseurs" in e.question for e in echanges)
    assert transcrire("Acheteur", echanges).startswith("# Entretien — Acheteur\n\n**Q :** Quel")


def reponses(role: str, nombre: int) -> str:
    lignes = [";".join(q.ENTETES)]
    for i in range(nombre):
        lignes += [f"{role};personne {i};Vendre;{60 + i}", f"{role};personne {i};Relancer;{40 - i}"]
    return "\n".join(lignes) + "\n"


def test_questionnaire_muet_sous_cinq_repondants() -> None:
    (quatre,) = q.agreger(reponses("Vendeur", 4))
    assert quatre.repondants == 4
    assert quatre.parts == ()
    assert quatre.dispersion is None
    assert quatre.taches == ("Vendre", "Relancer")
    (cinq,) = q.agreger(reponses("Vendeur", 5))
    assert [p.moyenne for p in cinq.parts] == pytest.approx([0.62, 0.38])


def test_questionnaire_ecarte_et_anonymise() -> None:
    texte = reponses("Vendeur", 5) + "Vendeur;fautif;Vendre;20\n"
    (r,) = q.agreger(texte)
    assert (r.repondants, r.reponses_ecartees) == (5, 1)
    assert "personne" not in q.anonymiser(texte)
    assert q.agreger(q.anonymiser(texte)) == [r]
    with pytest.raises(q.QuestionnaireInvalide):
        q.agreger("a;b\n1;2\n")
    assert q.modele_vierge("Vendeur", ["Vendre"]).splitlines()[-1] == f"Vendeur;;{q.AUTRE};"
