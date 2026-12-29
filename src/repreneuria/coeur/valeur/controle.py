"""Rapprochement obligatoire entre les tâches, le temps des rôles et les comptes."""

from collections import defaultdict
from collections.abc import Mapping
from uuid import UUID

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur.cout import CoutTache
from repreneuria.coeur.valeur.donnees import DonneesValeur
from repreneuria.coeur.valeur.parametres import Parametres


class Ecart(Modele):
    objet: str
    attendu: float
    constate: float

    def __str__(self) -> str:
        def ecrire(x: float) -> str:
            return f"{x:,.2f}".replace(",", "\u202f").replace(".", ",")

        return f"{self.objet} : attendu {ecrire(self.attendu)}, constaté {ecrire(self.constate)}"


class ComptesIncoherents(ValueError):
    def __init__(self, ecarts: list[Ecart]) -> None:
        self.ecarts = ecarts
        super().__init__("Contrôle de cohérence en échec\n" + "\n".join(f"- {e}" for e in ecarts))


def groupe_de_comptes(numero: str, parametres: Parametres) -> tuple[str, ...]:
    """Les comptes de personnel se rapprochent ensemble ; les autres un par un."""
    personnel = parametres.comptes_personnel
    return personnel if numero.startswith(personnel) else (numero,)


def ecarts_de_comptes(
    donnees: DonneesValeur, couts: Mapping[UUID, CoutTache], parametres: Parametres
) -> list[Ecart]:
    constates: dict[tuple[str, ...], float] = defaultdict(float)
    constates[parametres.comptes_personnel] = 0.0
    sans_compte = 0.0
    for tache in donnees.taches:
        if tache.compte is None:
            sans_compte += couts[tache.id].cout_an
        else:
            constates[groupe_de_comptes(tache.compte, parametres)] += couts[tache.id].cout_an
    ecarts = []
    if sans_compte:
        ecarts.append(Ecart(objet="Tâches sans compte", attendu=0, constate=sans_compte))
    for groupe, constate in constates.items():
        attendu = sum(
            c.montant for c in donnees.comptes if groupe_de_comptes(c.numero, parametres) == groupe
        )
        nom = "Compte " + "+".join(groupe)
        if attendu <= 0:
            ecarts.append(Ecart(objet=f"{nom} (absent ou nul)", attendu=attendu, constate=constate))
        elif abs(constate - attendu) / attendu > parametres.tolerance_comptes:
            ecarts.append(Ecart(objet=nom, attendu=attendu, constate=constate))
    return ecarts


def ecarts_de_temps(donnees: DonneesValeur, parametres: Parametres) -> list[Ecart]:
    """Chaque rôle répartit tout son temps. Une personne décrite à part compte pour un."""
    par_role: dict[UUID, float] = defaultdict(float)
    par_personne: dict[UUID, float] = defaultdict(float)
    for a in donnees.affectations:
        if a.role_id is not None:
            par_role[a.role_id] += a.part_temps * (a.effectif_concerne or 0)
        elif a.personne_id is not None:
            par_personne[a.personne_id] += a.part_temps
    ecarts = []
    for personne in donnees.personnes:
        temps = par_personne[personne.id]
        par_role[personne.role_id] += temps
        if abs(temps - 1) > parametres.tolerance_temps:
            ecarts.append(Ecart(objet=f"Temps de {personne.pseudonyme}", attendu=1, constate=temps))
    for role in donnees.roles:
        temps = par_role[role.id]
        if abs(temps / role.effectif - 1) > parametres.tolerance_temps:
            ecarts.append(
                Ecart(objet=f"Temps du rôle {role.intitule}", attendu=role.effectif, constate=temps)
            )
    return ecarts


def controler(
    donnees: DonneesValeur, couts: Mapping[UUID, CoutTache], parametres: Parametres
) -> None:
    ecarts = ecarts_de_temps(donnees, parametres) + ecarts_de_comptes(donnees, couts, parametres)
    if ecarts:
        raise ComptesIncoherents(ecarts)
