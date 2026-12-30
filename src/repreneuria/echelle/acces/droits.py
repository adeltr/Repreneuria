"""Qui peut appeler quelle page. Une page absente du tableau est refusée à tous."""

from collections.abc import Mapping

from repreneuria.echelle.tables import RoleAcces

# Droits : ce que chaque rôle peut faire
DROITS: Mapping[RoleAcces, frozenset[str]] = {
    "lecteur": frozenset({"consulter"}),
    "valideur": frozenset({"decider"}),
    "analyste": frozenset({"consulter", "revoir", "ajouter", "suspendre", "evaluer"}),
    "proprietaire": frozenset(
        {
            "consulter", "revoir", "ajouter", "suspendre", "evaluer", "decider", "autonomie",
            "administrer",
        }
    ),
}  # fmt: skip
# Un analyste limité à une unité ne fait que revoir ses faits.
DROITS_UNITE = frozenset({"revoir"})

# Pages d'une entreprise : (méthode, modèle de chemin) → droit exigé
PAGES: Mapping[tuple[str, str], str] = {
    ("GET", "/"): "revoir",
    ("POST", "/lot"): "revoir",
    ("GET", "/fait/{type_fait}/{identifiant}"): "revoir",
    ("POST", "/fait/{type_fait}/{identifiant}"): "revoir",
    ("GET", "/ajouter/{type_fait}"): "ajouter",
    ("POST", "/ajouter/{type_fait}"): "ajouter",
    # Extraits d'entretiens : pas pour un lecteur
    ("GET", "/source/{observation_id}"): "ajouter",
    ("GET", "/passage/{passage_id}"): "ajouter",
    ("GET", "/contradictions"): "ajouter",
    ("POST", "/contradictions/{identifiant}"): "ajouter",
    ("GET", "/organisation"): "consulter",
    ("GET", "/role/{identifiant}"): "consulter",
    ("GET", "/sops"): "consulter",
    ("GET", "/sops/{identifiant}"): "consulter",
    ("POST", "/sops/{identifiant}"): "ajouter",
    ("GET", "/controle"): "consulter",
    ("GET", "/journal"): "ajouter",
    ("GET", "/validations"): "decider",
    ("GET", "/validations/{identifiant}"): "decider",
    ("POST", "/validations/{identifiant}"): "decider",
    ("GET", "/agents"): "consulter",
    ("POST", "/agents/pause"): "suspendre",
    ("POST", "/agents/autonomie"): "autonomie",
}
