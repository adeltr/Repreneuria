import pytest
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from repreneuria.cli import app
from repreneuria.coeur.bdd import ConfigurationManquante, url_base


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
