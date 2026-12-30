"""Limites mensuelles d'une organisation, pour qu'un client n'épuise pas la capacité commune."""

from sqlalchemy import text
from sqlalchemy.orm import Session


class LimiteAtteinte(RuntimeError):
    """Les dossiers restent en file et repartent le mois suivant, ou quand la limite est relevée."""


def verifier(session: Session) -> None:
    """À passer comme `garde` d'un atelier ouvert avec `moteur_entreprise`."""
    ligne = session.execute(text("SELECT * FROM consommation_du_mois()")).one_or_none()
    if ligne is None:
        return
    if ligne.executions_max is not None and ligne.executions >= ligne.executions_max:
        raise LimiteAtteinte(f"Limite du mois atteinte : {ligne.executions_max} exécutions")
    if ligne.budget_eur is not None and ligne.cout_eur >= ligne.budget_eur:
        raise LimiteAtteinte(f"Budget de modèles du mois atteint : {ligne.budget_eur:.2f} €")
