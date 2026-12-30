"""Passage de l'ontologie aux entrées pures du modèle de valeur et du moteur."""

from uuid import UUID

from pydantic import TypeAdapter

from repreneuria.coeur.domaine.modeles import Metrique
from repreneuria.coeur.gabarits.registre import gabarit_du_secteur
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import (
    Affectation,
    Capacite,
    Compte,
    Fait,
    MetriqueEntree,
    Personne,
    Processus,
    Role,
    Tache,
)
from repreneuria.coeur.valeur.donnees import (
    AffectationValeur,
    CompteValeur,
    DonneesValeur,
    PersonneValeur,
    RoleValeur,
    TacheValeur,
)
from repreneuria.coeur.valeur.parametres import Marche, Notes


def _capacites_differenciantes(depot: Depot) -> set[UUID]:
    """Par prudence, un classement seulement proposé protège déjà la capacité."""
    capacites = {c.id: c for c in depot.lister(Capacite, ["propose", "valide"])}

    def differenciante(capacite: Capacite | None, vues: frozenset[UUID] = frozenset()) -> bool:
        if capacite is None or capacite.id in vues:
            return False
        if capacite.classe == "differenciante":
            return True
        parent = capacites.get(capacite.parent_id) if capacite.parent_id else None
        return differenciante(parent, vues | {capacite.id})

    return {c.id for c in capacites.values() if differenciante(c)}


def donnees_de_valeur(depot: Depot, inclure_proposes: bool = False) -> DonneesValeur:
    utilises: list[Fait] = []

    def lire[T: Fait](table: type[T]) -> list[T]:
        lignes = depot.lister(table, ["valide", "propose"] if inclure_proposes else ["valide"])
        utilises.extend(lignes)
        return lignes

    comptes = lire(Compte)
    exercice = max((c.exercice for c in comptes), default=None)
    numeros = {c.id: c.numero_pcg for c in comptes}
    processus = {p.id: p for p in lire(Processus)}
    differenciantes = _capacites_differenciantes(depot)
    roles, personnes, taches = lire(Role), lire(Personne), lire(Tache)

    def tache(t: Tache) -> TacheValeur:
        p = processus.get(t.processus_id) if t.processus_id else None
        return TacheValeur(
            id=t.id,
            libelle=t.libelle,
            compte=numeros.get(t.compte_id) if t.compte_id else None,
            processus=p.nom if p else None,
            est_differenciante=p is not None and p.capacite_id in differenciantes,
            confiance=t.confiance,
            frequence_an=t.frequence_an,
            cout_externe_an=t.cout_externe_an,
            notes=Notes.model_validate(t.notes_automatisabilite)
            if t.notes_automatisabilite
            else None,
            voie_capture=t.voie_capture,
            capture_confirmee=t.capture_confirmee,
            cout_modele_execution=t.cout_modele_execution,
            supervision_min_execution=t.supervision_min_execution,
            cout_outils_an=t.cout_outils_an,
            risque=t.risque,
            effort_jours=t.effort_jours,
        )

    # Une affectation validée sur une tâche encore proposée ne compte pas : le contrôle de
    # cohérence signale alors le temps qui manque.
    connus = {x.id for liste in (roles, personnes, taches) for x in liste}
    affectations = tuple(
        AffectationValeur(
            tache_id=a.tache_id,
            part_temps=a.part_temps,
            role_id=a.role_id,
            effectif_concerne=a.effectif_concerne,
            personne_id=a.personne_id,
        )
        for a in lire(Affectation)
        if a.tache_id in connus and (a.role_id or a.personne_id) in connus
    )
    return DonneesValeur(
        marche=TypeAdapter(Marche).validate_python(depot.entreprise().marche),
        roles=tuple(
            RoleValeur(
                id=r.id,
                intitule=r.intitule,
                effectif=r.effectif,
                cout_charge_moyen_an=r.cout_charge_moyen_an,
                heures_an=r.heures_an,
            )
            for r in roles
        ),
        personnes=tuple(
            PersonneValeur(
                id=p.id,
                role_id=p.role_id,
                pseudonyme=p.pseudonyme,
                cout_charge_an=p.cout_charge_an,
                heures_an=p.heures_an,
            )
            for p in personnes
        ),
        comptes=tuple(
            CompteValeur(numero=c.numero_pcg, montant=c.montant)
            for c in comptes
            if c.exercice == exercice
        ),
        taches=tuple(tache(t) for t in taches),
        affectations=affectations,
        contient_non_valides=any(f.statut != "valide" for f in utilises),
    )


def metriques_du_gabarit(depot: Depot) -> list[Metrique]:
    """Entrées validées de l'entreprise, instanciées dans le gabarit de son secteur."""
    gabarit = gabarit_du_secteur(depot.entreprise().secteur)
    valeurs = {m.code: m.valeur for m in depot.lister(MetriqueEntree, ["valide"])}
    return gabarit.instancier(depot.entreprise_id, valeurs)
