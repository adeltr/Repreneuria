"""Valeur réalisée et autonomie : le système propose de monter, et descend seul."""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from repreneuria.execution.essai.simulation import tirage
from repreneuria.execution.mesure.service import (
    AUTEUR,
    changer_niveau,
    mesurer_etapes,
    reviser_autonomie,
    signaler_erreur_grave,
)
from repreneuria.execution.moteur.lanceur import deposer, niveaux, traiter
from repreneuria.execution.tables import Execution
from repreneuria.execution.validation.service import decider, ouvertes
from repreneuria.sops.schema import Sop
from tests.execution.outils import Modele, atelier, installer, sop

VALIDATION = {"par": "role:comptable", "delai_max": "24h"}


def tri(autonomie: int) -> Sop:
    brut: Mapping[str, Any] = sop("tri").model_dump(mode="json", exclude_none=True)
    etapes = [dict(e) for e in brut["etapes"]]
    etapes[0] |= {"autonomie": autonomie, "validation": VALIDATION}
    etapes[0].pop("justification_autonomie", None)
    return sop("tri", etapes=etapes)


def simuler(moteur: Engine, s: Sop, acceptation: float, nombre: int = 60) -> UUID:
    """`nombre` exécutions relues par un valideur qui en corrige la part voulue."""
    e = installer(moteur, s)
    fautes = round(nombre * (1 - acceptation))
    a = atelier(moteur, e, Modele(classeur={"categorie": "simple"}))
    with Session(moteur) as session:
        cles = sorted((f"d{i}" for i in range(nombre)), key=tirage)
        deposer(session, e, s.sop, [(c, {"texte": c}) for c in cles])
        session.commit()
        traiter(a)
        for i, d in enumerate(ouvertes(session, e)):
            faute = i < fautes
            correction = {"categorie": "litige"} if faute else None
            decider(a, session, d.id, "Ana", "corriger" if faute else "accepter", correction)
        session.commit()
    return e


def test_97_pour_cent_propose_une_montee(moteur: Engine) -> None:
    s = tri(1)
    e = simuler(moteur, s, 0.97)
    maintenant = atelier(moteur, e).maintenant()
    with Session(moteur) as session:
        (p,) = reviser_autonomie(session, e, s, niveaux(session, e, s.sop), maintenant)
        assert (p.de, p.vers) == (1, 2)
        assert niveaux(session, e, s.sop) == {}  # proposée, pas appliquée
        with pytest.raises(PermissionError, match="humain"):
            changer_niveau(session, e, s, p.etape, p.vers, p.motif, AUTEUR)
        changer_niveau(session, e, s, p.etape, p.vers, p.motif, "Ana")
        assert niveaux(session, e, s.sop) == {"trier": 2}


def test_75_pour_cent_descend_une_seule_fois(moteur: Engine) -> None:
    s = tri(1)
    e = simuler(moteur, s, 0.75)
    maintenant = atelier(moteur, e).maintenant()
    with Session(moteur) as session:
        for _ in range(2):  # rouvrir la page ne redescend pas
            assert reviser_autonomie(session, e, s, niveaux(session, e, s.sop), maintenant) == []
            assert niveaux(session, e, s.sop) == {"trier": 0}


def test_peu_de_decisions_ne_change_rien(moteur: Engine) -> None:
    s = tri(1)
    e = simuler(moteur, s, 0.5, nombre=10)
    with Session(moteur) as session:
        reviser_autonomie(session, e, s, {}, atelier(moteur, e).maintenant())
        assert niveaux(session, e, s.sop) == {}


def test_le_niveau_2_ne_relit_qu_un_echantillon(moteur: Engine) -> None:
    s = tri(2)
    e = simuler(moteur, s, 1.0, nombre=100)
    with Session(moteur) as session:
        m = mesurer_etapes(session, e, s)[0]
        assert m.executions == 100
        assert 10 <= m.decisions <= 32
        etats = session.scalars(select(Execution.etat).where(Execution.entreprise_id == e)).all()
        assert set(etats) == {"terminee"}


def test_une_erreur_grave_descend_aussitot(moteur: Engine) -> None:
    s = tri(2)
    e = installer(moteur, s)
    with Session(moteur) as session:
        for attendu in (1, 0, 0):
            niveau = signaler_erreur_grave(session, e, s, "trier", "Litige non vu", "Ana")
            assert niveau == attendu
            session.commit()  # l'ordre des changements est celui des transactions
            assert niveaux(session, e, s.sop)["trier"] == attendu


def test_l_exterieur_ne_depasse_jamais_le_niveau_1(moteur: Engine) -> None:
    s = sop("redaction")
    e = installer(moteur, s)
    with Session(moteur) as session, pytest.raises(ValueError, match="de 0 à 1"):
        changer_niveau(session, e, s, "verifier", 2, "essai", "Ana")
