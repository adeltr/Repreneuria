import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from repreneuria.cli import app
from repreneuria.coeur.bdd import Base, ConfigurationManquante, url_base
from repreneuria.coeur.modeles import tables as tables_modeles  # noqa: F401
from repreneuria.coeur.organisation import tables  # noqa: F401


def test_base_joignable_et_migree(moteur: Engine) -> None:
    with moteur.connect() as connexion:
        version = connexion.execute(text("SHOW server_version_num")).scalar_one()
        revision = connexion.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert int(version) // 10000 == 16
    assert revision


def test_commande_migrer(url_test: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", url_test)
    resultat = CliRunner().invoke(app, ["bdd", "migrer"])
    assert resultat.exit_code == 0, resultat.output


def test_url_absente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigurationManquante, match="DATABASE_URL"):
        url_base()
    assert CliRunner().invoke(app, ["bdd", "migrer"]).exit_code == 1


def test_migrations_a_jour_avec_les_tables(moteur: Engine) -> None:
    with moteur.connect() as connexion:
        assert compare_metadata(MigrationContext.configure(connexion), Base.metadata) == []
