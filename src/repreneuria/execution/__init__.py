"""Exécution des SOPs par des agents, sous contrôle humain (E7)."""

import os

# LangGraph dépend de LangSmith, qui peut envoyer chaque étape à un service tiers. Les dossiers
# d'une entreprise ne sortent jamais d'ici : le traçage externe est coupé, quoi que dise
# l'environnement.
for _variable in (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGSMITH_OTEL_ENABLED",
):
    os.environ[_variable] = "false"
