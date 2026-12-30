"""Les huit types d'agents : jeux d'évaluation et garde-fous."""

from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml

from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.externe.registre import lire_registre
from repreneuria.execution.agents.base import Travail, filtrer, nombres
from repreneuria.execution.agents.bibliotheque import CLASSES, Veilleur, VerificateurDeTiers
from repreneuria.execution.essai.jeux import Cas, client_simule, ecarts, jouer, lire_jeu
from repreneuria.sops.schema import AUTONOMIE_MAXIMALE, Etape

JEUX = Path(__file__).parents[2] / "donnees_test/agents"
CAS = [(f.stem, c) for f in sorted(JEUX.glob("*.yaml")) for c in lire_jeu(f).cas]


def test_chaque_type_a_une_classe_et_un_jeu() -> None:
    assert set(CLASSES) == set(AUTONOMIE_MAXIMALE)
    # Le veilleur s'évalue plus bas : il lui faut une source, pas un modèle.
    assert {f.stem for f in JEUX.glob("*.yaml")} | {"veilleur"} == set(CLASSES)


@pytest.mark.parametrize(("genre", "cas"), CAS, ids=[f"{g}: {c.nom}" for g, c in CAS])
def test_jeu_d_evaluation(genre: str, cas: Cas) -> None:
    jeu = lire_jeu(JEUX / f"{genre}.yaml")
    assert ecarts(cas, jouer(genre, jeu, cas, client_simule(genre, cas))) == []


def test_ecritures_d_un_meme_nombre() -> None:
    assert nombres("1 250,50 €") == nombres("1250.5") == {"1250.5"}
    assert nombres("120,00") == {"120"}


@pytest.mark.parametrize("ecrite", ["2024-08-21", "21/08/2024", "21.08.2024", "21 août 2024"])
def test_la_date_se_recopie_telle_quelle(ecrite: str) -> None:
    jeu = lire_jeu(JEUX / "extracteur.yaml")
    reponse = {"numero": "F-1", "tiers": "Gants Pro", "date_piece": ecrite, "montant": "1 250,50 €"}
    cas = Cas(
        nom="date",
        donnees={"document": f"Gants Pro, F-1, {ecrite}, 1 250,50 €"},
        reponse=reponse,
        attendu={"date_piece": "2024-08-21", "montant": 1250.5},
    )
    assert ecarts(cas, jouer("extracteur", jeu, cas, client_simule("extracteur", cas))) == []


def test_donnees_interdites_retirees() -> None:
    gardees = filtrer(
        {"salaire_brut": 2000, "iban": "FR76", "texte": "Payer FR76 3000 6000 0112 3456 7890 189"},
        ("salaires", "coordonnees-bancaires"),
    )
    assert gardees == {"texte": "Payer [masqué]"}


def externe(dossier: Path, reponse: dict[str, Any], hote: str | None = None) -> ClientExterne:
    registre = lire_registre()
    if hote:
        bruts = [
            s.model_copy(update={"statut": "candidate"}).model_dump(mode="json")
            for s in registre.values()
        ]
        registre = lire_registre(yaml.safe_dump(bruts))
    return ClientExterne(
        registre,
        dossier,
        client=httpx.Client(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=reponse))
        ),
        attendre=lambda _: None,
    )


def travail(**donnees: Any) -> Travail:
    etape = Etape(
        id="veiller",
        type="agent",
        agent="veilleur",
        type_agent="veilleur",
        consigne="Surveiller",
        sortie={"alerte": "str", "source": "str"},
        autonomie=1,
    )
    return Travail(etape=etape, fiche=None, donnees=donnees)  # type: ignore[arg-type]


def test_un_veilleur_n_appelle_que_le_registre(tmp_path: Path) -> None:
    agent = Veilleur(None, externe(tmp_path, {}, hote="bloque"))
    with pytest.raises(Exception, match="admise"):
        agent.executer(travail(siren="552100554"))


def test_un_veilleur_sans_alerte(tmp_path: Path) -> None:
    agent = Veilleur(None, externe(tmp_path, {"total_count": 0, "results": []}))
    r = agent.executer(travail(siren="552100554"))
    assert r.sortie == {"alerte": "", "source": ""}
    assert r.signalements == []


def test_verificateur_de_tiers_refuse_un_siren_faux(tmp_path: Path) -> None:
    r = VerificateurDeTiers(externe(tmp_path, {"results": []})).executer(travail(siren="12"))
    assert r.sortie["conforme"] is False
