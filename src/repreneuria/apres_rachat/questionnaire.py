"""Questionnaire de répartition du temps : anonyme, et muet sous cinq répondants."""

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Sequence

from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele

REPONDANTS_MINIMUM = 5
AUTRE = "Autre (préciser)"
ENTETES = ("Emploi", "Répondant", "Tâche", "Part du temps (%)")
TOLERANCE_TOTAL = 2.0  # points de pourcentage
# Écart-type rapporté à la moyenne, pondéré par le temps : au-delà, le rôle en cache plusieurs.
# Valeur de départ, réglée sur `negoce` (0,50 pour le rôle dispersé, 0,11 au plus ailleurs).
SEUIL_DISPERSION = 0.30


class QuestionnaireInvalide(ValueError):
    """Les colonnes attendues sont absentes."""


class PartAgregee(Modele):
    tache: str
    moyenne: float
    ecart_type: float


class ResultatRole(Modele):
    role: str
    repondants: int
    taches: tuple[str, ...]
    # Vide sous cinq répondants : une moyenne y désignerait des personnes.
    parts: tuple[PartAgregee, ...] = ()
    reponses_ecartees: int = 0

    @property
    def dispersion(self) -> float | None:
        if not self.parts:
            return None
        return sum(p.ecart_type for p in self.parts) / sum(p.moyenne for p in self.parts)


def modele_vierge(role: str, taches: Iterable[str]) -> str:
    """Formulaire à envoyer : les tâches entendues en entretien, plus une ligne libre."""
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\n")
    ecrivain.writerow(ENTETES)
    ecrivain.writerows([role, "", t, ""] for t in [*taches, AUTRE])
    return tampon.getvalue()


def anonymiser(texte: str) -> str:
    """Remplace ce qui est écrit dans la colonne du répondant par un numéro, et ne garde
    que les colonnes attendues."""
    lignes = _lire(texte)
    numeros: dict[tuple[str, str], int] = {}
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\n")
    ecrivain.writerow(ENTETES)
    for x in lignes:
        qui = (x[ENTETES[0]], x[ENTETES[1]])
        numero = numeros.setdefault(qui, len(numeros) + 1)
        ecrivain.writerow([x[ENTETES[0]], numero, x[ENTETES[2]], x[ENTETES[3]]])
    return tampon.getvalue()


def _lire(texte: str) -> list[dict[str, str]]:
    lignes = list(csv.DictReader(io.StringIO(texte.lstrip("\ufeff")), delimiter=";"))
    if not lignes or set(ENTETES) - set(lignes[0]):
        raise QuestionnaireInvalide(f"Colonnes attendues : {', '.join(ENTETES)}")
    return lignes


def agreger(texte: str) -> list[ResultatRole]:
    """Une réponse qui ne fait pas 100 % est écartée et comptée."""
    lignes = _lire(texte)
    reponses: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    for x in lignes:
        part = float((x[ENTETES[3]] or "0").replace(",", "."))
        reponses[x["Emploi"].strip()][x["Répondant"].strip()][x["Tâche"].strip()] = part
    return [_du_role(role, list(par_personne.values())) for role, par_personne in reponses.items()]


def _du_role(role: str, reponses: Sequence[dict[str, float]]) -> ResultatRole:
    valides = [r for r in reponses if abs(sum(r.values()) - 100) <= TOLERANCE_TOTAL]
    taches = tuple(dict.fromkeys(t for r in valides for t, part in r.items() if part > 0))
    parts: list[PartAgregee] = []
    if len(valides) >= REPONDANTS_MINIMUM:
        normees = [{t: p / sum(r.values()) for t, p in r.items()} for r in valides]
        for tache in taches:
            valeurs = [r.get(tache, 0.0) for r in normees]
            moyenne = sum(valeurs) / len(valeurs)
            variance = sum((v - moyenne) ** 2 for v in valeurs) / (len(valeurs) - 1)
            parts.append(PartAgregee(tache=tache, moyenne=moyenne, ecart_type=variance**0.5))
    return ResultatRole(
        role=role,
        repondants=len(valides),
        taches=tuple(t for t in taches if not normaliser(t).startswith("autre")),
        parts=tuple(parts),
        reponses_ecartees=len(reponses) - len(valides),
    )
