"""Agent d'entretien : une question à la fois, une relance quand la réponse est vague.

Le guide et les relances suivent des règles, sans modèle : les questions sont les mêmes pour
tous et rien ne juge la réponse. Le modèle n'intervient qu'après, pour relever les tâches.
"""

from collections.abc import Callable, Sequence

from repreneuria.apres_rachat.temps import frequence_annuelle, part_du_temps
from repreneuria.apres_rachat.textes import normaliser
from repreneuria.coeur.domaine.modeles import Modele

TACHES_MAXIMUM = 12
FIN = ("c'est tout", "rien d'autre", "non", "voila", "fini", "")


class Guide(Modele):
    role: str
    taches_connues: tuple[str, ...]  # d'après les documents et le référentiel du métier
    outils: tuple[str, ...]


class Echange(Modele):
    question: str
    reponse: str


def _relances(reponse: str, outils: Sequence[str]) -> list[str]:
    questions = []
    if frequence_annuelle(reponse) is None:
        questions.append("Combien de fois, par jour, par semaine ou par mois ?")
    if part_du_temps(reponse) is None:
        questions.append("Quelle part de votre temps cela prend-il ?")
    if not any(normaliser(o) in normaliser(reponse) for o in outils):
        questions.append(f"Avec quel outil ({', '.join(outils)}, papier…) ?")
    return questions


def mener(guide: Guide, repondre: Callable[[str], str]) -> list[Echange]:
    """`repondre` pose la question à la personne et rend sa réponse."""
    echanges: list[Echange] = []

    def demander(question: str) -> str:
        reponse = repondre(question).strip()
        echanges.append(Echange(question=question, reponse=reponse))
        return reponse

    demander("Quel est votre rôle dans l'entreprise ?")
    dites: list[str] = []
    question = "Que faites-vous au quotidien ? Une tâche à la fois, s'il vous plaît."
    for _ in range(TACHES_MAXIMUM):
        reponse = demander(question)
        if normaliser(reponse).strip(" .!") in FIN:
            break
        dites.append(reponse)
        for relance in _relances(reponse, guide.outils):
            demander(relance)
        question = "Et ensuite ? (« c'est tout » pour finir)"
    entendu = normaliser(" ".join(dites))
    for tache in guide.taches_connues:
        if normaliser(tache) not in entendu:
            reponse = demander(f"Faites-vous aussi ceci : {tache} ?")
            if normaliser(reponse).startswith("oui"):
                for relance in _relances(reponse, guide.outils):
                    demander(relance)
    demander("Qu'est-ce qui vous fait perdre du temps ?")
    demander("Y a-t-il quelque chose que vous êtes seul à savoir faire ?")
    return echanges


def transcrire(role: str, echanges: Sequence[Echange]) -> str:
    corps = "\n\n".join(f"**Q :** {e.question}\n\n**R :** {e.reponse}" for e in echanges)
    return f"# Entretien — {role}\n\n{corps}\n"
