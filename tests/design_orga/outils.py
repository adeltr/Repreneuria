"""Petite organisation écrite à la main : chaque mesure s'y vérifie de tête."""

from uuid import UUID, uuid5

from repreneuria.design_orga.scoring import LigneTache
from repreneuria.design_orga.vue import CapaciteVue, Phrase, ProcessusVu, RoleVu, TacheVue, Vue

ESPACE = UUID(int=42)


def ref(nom: str) -> UUID:
    return uuid5(ESPACE, nom)


def role(nom: str, effectif: float, chef: str | None, unite: str, cout: float = 40_000) -> RoleVu:
    return RoleVu(
        id=ref(nom),
        intitule=nom,
        effectif=effectif,
        cout_unitaire=cout,
        unite=unite,
        superieur_id=ref(chef) if chef else None,
    )


def tache(
    libelle: str, qui: str, processus: str, part: float, *outils: str, frequence: float = 200
) -> TacheVue:
    return TacheVue(
        id=ref(libelle),
        libelle=libelle,
        role_id=ref(qui),
        processus_id=ref(processus),
        part=part,
        frequence_an=frequence,
        outils=outils,
        origine="entretien",
        confiance=0.7,
    )


ROLES = (
    role("Gérant", 1, None, "Direction", 100_000),
    role("Chef des ventes", 1, "Gérant", "Commerce"),
    role("Vendeur", 6, "Chef des ventes", "Commerce"),
    role("Chef du dépôt nord", 1, "Gérant", "Dépôt nord"),
    role("Préparateur", 20, "Chef du dépôt nord", "Dépôt nord"),
    role("Comptable", 2, "Gérant", "Finance"),
)
TACHES = (
    tache("Valider les remises", "Gérant", "Vendre", 0.4, "Tableur", frequence=700),
    tache("Suivre les gros clients", "Gérant", "Vendre", 0.6, "Messagerie"),
    tache("Animer l'équipe", "Chef des ventes", "Vendre", 1, "CRM"),
    tache("Saisir les commandes", "Vendeur", "Vendre", 0.5, "CRM", "ERP"),
    tache("Rédiger les devis", "Vendeur", "Vendre", 0.5, "CRM"),
    tache("Encadrer le dépôt", "Chef du dépôt nord", "Livrer", 1, "ERP"),
    tache("Préparer les colis", "Préparateur", "Livrer", 1, "ERP"),
    tache("Relancer les impayés", "Comptable", "Encaisser", 1, "Tableur", "Messagerie"),
)
PROCESSUS = (
    ProcessusVu(id=ref("Vendre"), nom="Vendre", capacite_id=ref("Garder les clients")),
    ProcessusVu(
        id=ref("Livrer"), nom="Livrer", est_ecrit=True, capacite_id=ref("Livrer à l'heure")
    ),
    ProcessusVu(id=ref("Encaisser"), nom="Encaisser", capacite_id=ref("Encaisser à temps")),
)


def vue(**champs: object) -> Vue:
    base: dict[str, object] = {
        "roles": ROLES,
        "taches": TACHES,
        "processus": PROCESSUS,
        "capacites": (
            CapaciteVue(id=ref("Garder les clients"), nom="Garder les clients"),
            CapaciteVue(id=ref("Livrer à l'heure"), nom="Livrer à l'heure"),
            CapaciteVue(id=ref("Encaisser à temps"), nom="Encaisser à temps"),
        ),
        "outils": {"CRM": True, "ERP": False, "Tableur": False, "Messagerie": True},
        "outils_avec_donnees": ("ERP",),
        "indicateurs": {
            "Part des trois premiers clients": 0.5,
            "Retard moyen de règlement": 15,
        },
        "phrases": (
            Phrase(texte="Le chef du dépôt nord demande un adjoint.", source="comite.md"),
            Phrase(texte="Les devis acceptés sont retapés dans l'ERP.", source="courriel.md"),
        ),
    }
    return Vue.model_validate({**base, **champs})


def ligne(
    libelle: str, qui: str, processus: str, mode: str, etp: float, **plus: object
) -> LigneTache:
    base: dict[str, object] = {
        "id": ref(libelle),
        "libelle": libelle,
        "role": qui,
        "processus": processus,
        "cout": 1000,
        "note": 0.5,
        "mode": mode,
        "type_agent": None if mode == "humain" else "redacteur",
        "service": "devis",
        "voie": "confort",
        "confirmee": False,
        "etp_liberes": etp,
        "valeur": {"bas": 0, "central": 0, "haut": 0},
        "priorite": 0,
    }
    return LigneTache.model_validate({**base, **plus})
