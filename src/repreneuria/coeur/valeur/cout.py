"""Coût annuel de chaque tâche, à partir du temps que les rôles et les personnes y passent."""

from uuid import UUID

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur.donnees import DonneesValeur


class DonneesIncompletes(ValueError):
    """Il manque une donnée : on refuse de calculer plutôt que de deviner."""


class CoutTache(Modele):
    cout_an: float
    heures_an: float

    @property
    def cout_horaire(self) -> float | None:
        return self.cout_an / self.heures_an if self.heures_an else None


def couts_des_taches(donnees: DonneesValeur) -> dict[UUID, CoutTache]:
    roles = {r.id: r for r in donnees.roles}
    personnes = {p.id: p for p in donnees.personnes}
    couts = {t.id: t.cout_externe_an or 0.0 for t in donnees.taches}
    heures = dict.fromkeys(couts, 0.0)
    externes = {t.id for t in donnees.taches if t.cout_externe_an is not None}

    for affectation in donnees.affectations:
        tache = affectation.tache_id
        if tache not in couts:
            raise DonneesIncompletes(f"Affectation sur une tâche absente : {tache}")
        if tache in externes:
            raise DonneesIncompletes(f"La tâche {tache} est à la fois interne et achetée")
        if affectation.role_id is not None:
            role = roles.get(affectation.role_id)
            if role is None:
                raise DonneesIncompletes(f"Affectation sur un rôle absent : {affectation.role_id}")
            nom, cout, duree = role.intitule, role.cout_charge_moyen_an, role.heures_an
            unites = affectation.part_temps * (affectation.effectif_concerne or 0)
        else:
            personne = personnes.get(affectation.personne_id) if affectation.personne_id else None
            if personne is None:
                raise DonneesIncompletes("Affectation sur une personne absente")
            nom, cout, duree = personne.pseudonyme, personne.cout_charge_an, personne.heures_an
            unites = affectation.part_temps
        if cout is None or duree is None:
            raise DonneesIncompletes(f"Coût ou heures annuels manquants : {nom}")
        couts[tache] += unites * cout
        heures[tache] += unites * duree

    return {t: CoutTache(cout_an=couts[t], heures_an=heures[t]) for t in couts}
