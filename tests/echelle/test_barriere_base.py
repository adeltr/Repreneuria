"""La seconde barrière : PostgreSQL refuse, même si le code applicatif se trompe."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from repreneuria.coeur.bdd import moteur_acces, moteur_entreprise
from repreneuria.coeur.organisation.tables import Entreprise, Role
from repreneuria.echelle.limites import LimiteAtteinte, verifier
from repreneuria.execution.tables import Execution
from tests.echelle.outils import organisation

SAISIE: dict[str, Any] = {"source": "saisie", "confiance": 1}


@pytest.fixture
def deux(moteur: Engine) -> tuple[UUID, UUID, UUID]:
    """L'organisation de A, puis les entreprises A et B, rivales."""
    with Session(moteur) as s:
        orgas = [organisation(s, n) for n in ("Fonds A", "Fonds B")]
        ids = []
        for o in orgas:
            e = Entreprise(nom=f"PME {uuid4()}", secteur="distribution", organisation_id=o)
            s.add(e)
            s.flush()
            s.add(
                Role(
                    entreprise_id=e.id,
                    intitule="Comptable",
                    effectif=1,
                    source="saisie",
                    confiance=1,
                )
            )
            ids.append(e.id)
        s.commit()
        return orgas[0], ids[0], ids[1]


def test_aucune_table_oubliee(moteur: Engine) -> None:
    """Une table ajoutée avec `entreprise_id` doit poser sa règle dans sa migration."""
    with moteur.connect() as c:
        protegees = {
            t
            for (t,) in c.execute(
                text(
                    "SELECT c.relname FROM pg_class c JOIN pg_policy p ON p.polrelid = c.oid "
                    "WHERE c.relrowsecurity"
                )
            )
        }
    vue = inspect(moteur)
    toutes = set(vue.get_table_names()) - {"alembic_version", "tache_reference"}
    assert toutes == protegees


@pytest.mark.parametrize("role", ["repreneuria_entreprise", "repreneuria_acces"])
def test_requete_directe_sans_contexte(
    moteur: Engine, deux: tuple[UUID, UUID, UUID], role: str
) -> None:
    with moteur.connect() as c:
        c.execute(text(f"SET LOCAL ROLE {role}"))
        assert c.execute(text("SELECT count(*) FROM entreprise")).scalar() == 0


def test_requete_sans_filtre_ne_voit_que_son_entreprise(
    moteur: Engine, deux: tuple[UUID, UUID, UUID]
) -> None:
    _, a, b = deux
    with Session(moteur_entreprise(moteur, a)) as s:
        assert {r.entreprise_id for r in s.scalars(select(Role))} == {a}
        assert s.scalars(select(Entreprise.id)).all() == [a]
        assert s.execute(text("UPDATE role SET intitule = 'x'")).rowcount == 1  # type: ignore[attr-defined]
        s.commit()  # le contexte vaut pour chaque transaction, pas seulement la première
        assert {r.entreprise_id for r in s.scalars(select(Role))} == {a}
        s.add(Role(entreprise_id=b, intitule="Intrus", effectif=1, **SAISIE))
        with pytest.raises(DBAPIError, match="row-level security"):
            s.flush()


def test_le_contexte_ne_reste_pas_sur_la_connexion(
    moteur: Engine, deux: tuple[UUID, UUID, UUID]
) -> None:
    with Session(moteur_entreprise(moteur, deux[1])) as s:
        s.scalars(select(Role)).all()
    with moteur.connect() as c:
        assert c.execute(text("SELECT current_user = session_user")).scalar()
        assert not c.execute(
            text("SELECT current_setting('repreneuria.entreprise_id', true)")
        ).scalar()


def test_les_deux_roles_ne_se_melangent_pas(moteur: Engine, deux: tuple[UUID, UUID, UUID]) -> None:
    orga, a, _ = deux
    with Session(moteur_entreprise(moteur, a)) as s:
        for table in ("utilisateur", "session_web", "membre", "journal_acces", "organisation"):
            with pytest.raises(DBAPIError, match="permission denied"), s.begin_nested():
                s.execute(text(f"SELECT * FROM {table}"))
    with Session(moteur_acces(moteur, orga)) as s:
        assert s.scalars(select(Entreprise.id)).all() == [a]
        with pytest.raises(DBAPIError, match="permission denied"):
            s.scalars(select(Role)).all()


def test_limites_d_une_organisation(moteur: Engine) -> None:
    from datetime import UTC, datetime

    with Session(moteur) as s:
        o = organisation(s, "Limité", executions_mois_max=2, budget_modeles_mois_eur=1.0)
        ids = []
        for _ in range(2):
            e = Entreprise(nom=str(uuid4()), secteur="saas", organisation_id=o)
            s.add(e)
            s.flush()
            ids.append(e.id)
        s.commit()

        def consommer(cout: float) -> None:
            # Dans la seconde entreprise : la limite vaut pour toute l'organisation.
            s.add(
                Execution(
                    entreprise_id=ids[1],
                    sop="x",
                    version=1,
                    cle_dossier=str(uuid4()),
                    piece={},
                    etat="terminee",
                    cout_eur=cout,
                    debut=datetime.now(UTC),
                )
            )
            s.commit()

        def controler() -> None:
            with Session(moteur_entreprise(moteur, ids[0])) as x:
                verifier(x)

        consommer(0.1)
        controler()
        consommer(0.1)
        with pytest.raises(LimiteAtteinte, match="2 exécutions"):
            controler()
        s.execute(text("UPDATE organisation SET executions_mois_max = NULL"))
        s.commit()
        controler()
        consommer(1)
        with pytest.raises(LimiteAtteinte, match="Budget"):
            controler()
