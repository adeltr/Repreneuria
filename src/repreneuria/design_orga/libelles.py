"""Noms affichés des codes, et choix de l'agent et du service par des règles.

Un petit modèle se trompe souvent ici, alors que le verbe de la tâche et le nom du processus
suffisent presque toujours. Son avis ne sert que si aucune règle ne s'applique.
"""

import re
from collections.abc import Mapping

from repreneuria.apres_rachat.textes import normaliser

VOIES: Mapping[str, str] = {
    "sous_traitance_evitee": "sous-traitance évitée",
    "embauche_evitee": "embauche évitée",
    "depart_non_remplace": "départ non remplacé",
    "reaffectation_vente": "temps rendu à la vente",
    "confort": "confort, sans gain compté",
}
AGENTS: Mapping[str, str] = {
    "extracteur": "extracteur",
    "classeur": "classeur",
    "rapprocheur": "rapprocheur",
    "redacteur": "rédacteur",
    "analyste": "analyste",
    "veilleur": "veilleur",
    "coordinateur": "coordinateur",
    "verificateur": "vérificateur",
}
SERVICES: Mapping[str, str] = {
    "prospection": "Prospection et suivi des clients",
    "devis": "Devis et offres",
    "administration_des_ventes": "Administration des ventes",
    "comptes_clients": "Suivi des comptes clients",
    "achats": "Achats et approvisionnement",
    "service_client": "Service client",
    "comptabilite_fournisseurs": "Comptabilité fournisseurs",
    "recouvrement": "Facturation et recouvrement",
    "tresorerie_et_pilotage": "Trésorerie et pilotage",
    "ressources_humaines": "Ressources humaines",
    "conformite": "Conformité",
    "direction": "Direction",
}
_AGENT_PAR_VERBE: tuple[tuple[str, str], ...] = (
    (
        r"^(saisir|transmettre|pointer|enregistrer|extraire|faire signer|etablir|passer)",
        "extracteur",
    ),
    (r"^(rapprocher|lettrer|controler|corriger|verifier|valider)", "rapprocheur"),
    (r"^(orienter|ouvrir et distribuer|classer|trier|gerer les dossiers|debloquer)", "classeur"),
    (r"^(rediger|chiffrer et rediger|repondre|preparer|emettre)", "redacteur"),
    (
        r"^(relancer|confirmer|organiser|planifier|repartir|instruire|traiter|depanner)",
        "coordinateur",
    ),
    (
        r"^(calculer|prevoir|produire|analyser|consolider|compiler|suivre|superviser|arbitrer|"
        r"choisir|consulter|signaler|tenir|mettre a jour|administrer)",
        "analyste",
    ),
)
# Dans cet ordre : « Payer les fournisseurs » avant « fournisseurs ».
_SERVICE_PAR_PROCESSUS: tuple[tuple[str, str], ...] = (
    (r"demandes? de prix|devis|offres?\b", "devis"),
    (r"payer les fournisseurs|factures? fournisseurs", "comptabilite_fournisseurs"),
    (r"encaiss|relanc|recouvr|factur", "recouvrement"),
    (r"reclamation|retours?\b|service client|apres-vente", "service_client"),
    (r"prospect|fidelis|suivre les clients", "prospection"),
    (r"acheter|achats?\b|approvision|recep|stock", "achats"),
    (r"commandes?\b|tarifs?|catalogue|livrer|livraison", "administration_des_ventes"),
    (r"paie|absences|recrut|former|formation", "ressources_humaines"),
    (r"tresorerie|cloture|cloturer|piloter", "tresorerie_et_pilotage"),
)


def _selon(regles: tuple[tuple[str, str], ...], texte: str, defaut: str | None) -> str | None:
    propre = normaliser(texte)
    return next((x for motif, x in regles if re.search(motif, propre)), defaut)


def agent_pour(tache: str, avis_du_modele: str | None) -> str | None:
    return _selon(_AGENT_PAR_VERBE, tache, avis_du_modele)


def service_pour(processus: str, avis_du_modele: str | None) -> str | None:
    return _selon(_SERVICE_PAR_PROCESSUS, processus, avis_du_modele)
