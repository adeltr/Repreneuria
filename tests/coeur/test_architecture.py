"""Règles 1 et 2 de CLAUDE.md : cœur sans stack d'exécution, moteur pur."""

import ast
import json
import subprocess
import sys
from pathlib import Path

COEUR = Path(__file__).parents[2] / "src/repreneuria/coeur"


def imports(dossier: Path) -> set[str]:
    trouves: set[str] = set()
    for fichier in dossier.rglob("*.py"):
        for noeud in ast.walk(ast.parse(fichier.read_text("utf-8"))):
            if isinstance(noeud, ast.Import):
                trouves |= {a.name for a in noeud.names}
            elif isinstance(noeud, ast.ImportFrom):
                trouves.add(noeud.module or "")
    return trouves


def test_coeur_sans_stack_d_execution() -> None:
    interdits = ("langgraph", "langchain", "pydantic_ai", "azure", "msal", "microsoft", "msgraph")
    assert not [i for i in imports(COEUR) if i.split(".")[0] in interdits]
    for couche in ("execution", "adaptateurs", "donnees", "sops"):
        assert not [i for i in imports(COEUR) if i.startswith(f"repreneuria.{couche}")]


def test_moteur_pur() -> None:
    permis = {"ast", "math", "operator", "re", "collections.abc"}
    prefixes = ("repreneuria.coeur.moteur", "repreneuria.coeur.domaine")
    assert not {
        i for i in imports(COEUR / "moteur") if i not in permis and not i.startswith(prefixes)
    }


def test_moteur_ne_charge_ni_vocabulaire_ni_copilote_ni_base() -> None:
    code = "import json,sys,repreneuria.coeur.moteur.scenario;print(json.dumps(list(sys.modules)))"
    sortie = subprocess.run([sys.executable, "-c", code], capture_output=True, check=True)
    charges = json.loads(sortie.stdout)
    for module in ("vocabulaire", "copilote", "bdd", "organisation", "gabarits"):
        assert f"repreneuria.coeur.{module}" not in charges
    assert "sqlalchemy" not in charges
