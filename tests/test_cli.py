from typer.testing import CliRunner

from repreneuria import __version__
from repreneuria.cli import app


def test_version() -> None:
    resultat = CliRunner().invoke(app, ["--version"])
    assert resultat.exit_code == 0
    assert resultat.output.strip() == f"repreneuria {__version__}"
