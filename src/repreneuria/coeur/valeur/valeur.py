"""Valeur nette de chaque tâche, en trois scénarios."""

from uuid import UUID

from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.valeur import capture
from repreneuria.coeur.valeur.automatisabilite import mode_recommande, note
from repreneuria.coeur.valeur.controle import controler
from repreneuria.coeur.valeur.cout import CoutTache, DonneesIncompletes, couts_des_taches
from repreneuria.coeur.valeur.donnees import DonneesValeur, TacheValeur
from repreneuria.coeur.valeur.parametres import SCENARIOS, Evolution, Mode, NomScenario, Parametres


class Montants(Modele):
    gain_brut: float
    cout_fonctionnement: float
    valeur_nette: float


ZERO = Montants(gain_brut=0, cout_fonctionnement=0, valeur_nette=0)


class ValeurTache(Modele):
    tache: TacheValeur
    cout_an: float
    note: float | None
    mode: Mode | None  # None : tâche pas encore notée
    evolution: Evolution | None = None
    potentiel: dict[NomScenario, Montants]
    """Ce que la tâche rapporterait si sa voie de capture était confirmée."""

    def part_restante(self, scenario: NomScenario) -> float:
        """Part du travail qui reste à prendre par un agent."""
        return 1 - self.evolution.part_sans_agent[scenario] if self.evolution else 1.0

    @property
    def est_comptee(self) -> bool:
        return capture.est_comptee(self.tache)

    def montants(self, scenario: NomScenario) -> Montants:
        return self.potentiel[scenario] if self.est_comptee else ZERO

    def priorite(self, scenario: NomScenario = "central") -> float | None:
        if self.tache.risque is None or self.tache.effort_jours is None:
            return None
        nette = self.montants(scenario).valeur_nette
        return nette * (1 - self.tache.risque) / self.tache.effort_jours


class Valorisation(Modele):
    taches: tuple[ValeurTache, ...]
    contient_non_valides: bool

    def total(self, scenario: NomScenario) -> float:
        return sum(t.montants(scenario).valeur_nette for t in self.taches)


def _montants(
    tache: TacheValeur,
    cout: CoutTache,
    mode: Mode,
    scenario: NomScenario,
    p: Parametres,
    evolution: Evolution | None,
) -> Montants:
    if mode == "humain":
        return ZERO
    if tache.frequence_an is None:
        raise DonneesIncompletes(f"Fréquence manquante : {tache.libelle}")
    cout_execution = tache.cout_modele_execution
    if cout_execution is None:
        cout_execution = p.cout_modele_execution[scenario]
    supervision = 0.0
    if tache.supervision_min_execution:
        if cout.cout_horaire is None:
            raise DonneesIncompletes(f"Aucun coût horaire pour superviser : {tache.libelle}")
        heures = tache.frequence_an * tache.supervision_min_execution / 60
        supervision = heures * cout.cout_horaire
    reste = 1 - evolution.part_sans_agent[scenario] if evolution else 1.0
    fonctionnement = reste * (tache.frequence_an * cout_execution + supervision)
    fonctionnement += tache.cout_outils_an
    gain = reste * cout.cout_an * p.part_liberee[mode][scenario] * capture.taux(tache, scenario, p)
    return Montants(
        gain_brut=gain, cout_fonctionnement=fonctionnement, valeur_nette=gain - fonctionnement
    )


def valoriser(donnees: DonneesValeur, parametres: Parametres) -> Valorisation:
    """Refuse de calculer si les tâches ne se rapprochent pas des comptes."""
    couts: dict[UUID, CoutTache] = couts_des_taches(donnees)
    controler(donnees, couts, parametres)
    valeurs = []
    for tache in donnees.taches:
        note_tache = note(tache.notes, parametres) if tache.notes else None
        mode = (
            mode_recommande(note_tache, tache.est_differenciante, parametres)
            if note_tache is not None
            else None
        )
        evolution = next(
            (e for e in parametres.evolutions if e.concerne(tache.libelle, donnees.marche)), None
        )
        valeurs.append(
            ValeurTache(
                tache=tache,
                cout_an=couts[tache.id].cout_an,
                note=note_tache,
                mode=mode,
                evolution=evolution,
                potentiel={
                    s: _montants(tache, couts[tache.id], mode, s, parametres, evolution)
                    if mode
                    else ZERO
                    for s in SCENARIOS
                },
            )
        )
    return Valorisation(taches=tuple(valeurs), contient_non_valides=donnees.contient_non_valides)
