"""Notes de MOAT, de 0 à 3, toujours fondées sur des faits.

Les comptes publics seuls ne justifient jamais 3 : au mieux, un indice à confirmer.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self, get_args

from pydantic import Field, model_validator

from repreneuria.avant_rachat.constats import Etat, Question
from repreneuria.avant_rachat.finance import AnalyseFinanciere
from repreneuria.avant_rachat.format import taux
from repreneuria.avant_rachat.intelligence import Pairs
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Moat

TypeMoat = Literal[
    "couts_de_changement",
    "echelle",
    "reglementaire",
    "marque",
    "savoir_faire",
    "emplacement",
    "donnees",
]
NOMS: Mapping[TypeMoat, str] = {
    "couts_de_changement": "Coûts de changement",
    "echelle": "Échelle",
    "reglementaire": "Réglementaire",
    "marque": "Marque et réputation",
    "savoir_faire": "Savoir-faire",
    "emplacement": "Emplacement et actifs",
    "donnees": "Données",
}
Note3 = Annotated[int, Field(ge=0, le=3)]


class NoteMoat(Modele):
    type: TypeMoat
    note: Note3 | None
    faits: tuple[TexteNonVide, ...]
    etat: Etat

    @model_validator(mode="after")
    def _fondee(self) -> Self:
        if self.note is not None and not self.faits:
            raise ValueError(f"MOAT {self.type} : une note sans fait est interdite")
        return self


class IndiceMoat(Modele):
    """Extrait d'un document de data room, relevé par le modèle et vérifié par le code."""

    type: TypeMoat
    document: TexteNonVide
    extrait: TexteNonVide


class IndicesMoats(Modele):
    indices: tuple[IndiceMoat, ...] = ()


class GrilleDonnees(Modele):
    """Les six critères du MOAT de données, remplis en data room."""

    exclusivite: Note3
    profondeur: Note3
    structure: Note3
    fraicheur: Note3
    utilite_ia: Note3
    droits: Note3
    faits: tuple[TexteNonVide, ...] = Field(min_length=1)

    def note(self) -> int:
        """Des données inexploitables ne protègent rien, même abondantes."""
        if self.utilite_ia < 2 or self.droits < 2:
            return 0
        notes = (self.exclusivite, self.profondeur, self.structure, self.fraicheur)
        return min(3, (sum(notes) + self.utilite_ia + self.droits) // 6)


QUESTIONS_DONNEES = (
    Question(
        sujet="MOAT de données", texte="Quelles données un concurrent ne peut-il pas obtenir ?"
    ),
    Question(
        sujet="MOAT de données",
        texte="Combien d'années d'historique de ventes, de prix et de devis sont conservées ?",
    ),
    Question(
        sujet="MOAT de données",
        texte="Ces données sont-elles dans une base, dans des fichiers, ou dans les têtes ?",
    ),
    Question(sujet="MOAT de données", texte="Sont-elles alimentées tous les jours ?"),
    Question(
        sujet="MOAT de données",
        texte="Quelle décision ou quelle tâche répétée pourrait s'appuyer dessus ?",
    ),
    Question(
        sujet="MOAT de données",
        texte="Les contrats et le droit des données personnelles permettent-ils de les exploiter ?",
    ),
)
QUESTIONS_MOATS: Mapping[TypeMoat, str] = {
    "couts_de_changement": "Quelle est l'ancienneté des vingt premiers clients ? Leurs contrats ?",
    "reglementaire": "Quels agréments ou habilitations l'entreprise détient-elle, à quel nom ?",
    "marque": "Quelle part des nouveaux clients vient d'une recommandation ?",
    "savoir_faire": "Quels procédés un concurrent mettrait-il plus d'un an à reproduire ?",
    "emplacement": "Quels baux, terrains ou exclusivités territoriales l'entreprise a-t-elle ?",
    "echelle": "Quelle est la part de marché locale, et face à qui les ventes se perdent-elles ?",
}


def _echelle(pairs: Pairs | None) -> NoteMoat:
    position = pairs.position("Taux d'EBE") if pairs else None
    if pairs is None or position is None:
        return NoteMoat(type="echelle", note=None, faits=(), etat="a_confirmer")
    note = {4: 2, 3: 1}.get(position.quartile, 0)
    fait = (
        f"Taux d'EBITDA de {taux(position.cible)}, pour une médiane de "
        f"{taux(position.distribution.mediane)} sur {position.distribution.effectif} pairs"
    )
    return NoteMoat(type="echelle", note=note, faits=(fait,), etat="estime")


def _marque(finance: AnalyseFinanciere, pairs: Pairs | None) -> NoteMoat:
    valeurs = [e.taux_marge_brute for e in finance.exercices]
    position = pairs.position("Taux de marge brute") if pairs else None
    if len(valeurs) < 3 or position is None:
        return NoteMoat(type="marque", note=None, faits=(), etat="a_confirmer")
    amplitude = max(valeurs) - min(valeurs)
    faits = (
        f"Taux de marge brute entre {taux(min(valeurs))} et {taux(max(valeurs))} "
        f"sur {len(valeurs)} exercices",
        f"Médiane des pairs : {taux(position.distribution.mediane)}",
    )
    solide = amplitude <= 0.02 and position.quartile >= 3
    return NoteMoat(type="marque", note=1 if solide else 0, faits=faits, etat="estime")


def noter(
    finance: AnalyseFinanciere,
    pairs: Pairs | None,
    indices: Sequence[IndiceMoat] = (),
    grille: GrilleDonnees | None = None,
) -> list[NoteMoat]:
    notes: dict[TypeMoat, NoteMoat] = {
        "echelle": _echelle(pairs),
        "marque": _marque(finance, pairs),
    }
    for type_moat in get_args(TypeMoat):
        if type_moat == "donnees":
            continue
        trouves = [i for i in indices if i.type == type_moat]
        base = notes.get(type_moat)
        if trouves:
            documents = {i.document for i in trouves}
            faits = tuple(f"{i.document} : « {i.extrait} »" for i in trouves)
            # Un document donne un indice, deux documents un indice recoupé.
            note = max(min(2, len(documents)), base.note or 0 if base else 0)
            notes[type_moat] = NoteMoat(
                type=type_moat,
                note=note,
                faits=(*(base.faits if base else ()), *faits),
                etat="estime",
            )
        elif base is None:
            notes[type_moat] = NoteMoat(type=type_moat, note=None, faits=(), etat="a_confirmer")
    notes["donnees"] = (
        NoteMoat(type="donnees", note=grille.note(), faits=grille.faits, etat="estime")
        if grille
        else NoteMoat(type="donnees", note=None, faits=(), etat="a_confirmer")
    )
    return [notes[t] for t in get_args(TypeMoat)]


def questions(notes: Sequence[NoteMoat]) -> list[Question]:
    ouvertes = [
        Question(sujet=f"MOAT : {NOMS[n.type]}", texte=QUESTIONS_MOATS[n.type])
        for n in notes
        if n.type != "donnees" and (n.note is None or n.note < 3)
    ]
    sans_donnees = any(n.type == "donnees" and n.note is None for n in notes)
    return ouvertes + (list(QUESTIONS_DONNEES) if sans_donnees else [])


def relever_indices(client: ClientModele, documents: Mapping[str, str]) -> list[IndiceMoat]:
    """Le modèle relève des extraits ; le code ne garde que ceux qui existent mot pour mot."""
    retenus = []
    for nom, texte in documents.items():
        reponse = client.appel_type(
            IndicesMoats,
            "Relève les passages qui montrent un avantage concurrentiel durable de l'entreprise. "
            "Recopie chaque extrait mot pour mot. S'il n'y en a pas, rends une liste vide.",
            f"Document : {nom}\n\n{texte}",
            etape="moats",
        )
        compact = " ".join(texte.split())
        retenus += [
            i.model_copy(update={"document": nom})
            for i in reponse.indices
            if " ".join(i.extrait.split()) in compact
        ]
    return retenus


def enregistrer(depot: Depot, notes: Sequence[NoteMoat]) -> int:
    """Écrit les notes fondées, au statut `propose`."""
    ecrites = 0
    for n in notes:
        if n.note is not None:
            depot.ajouter(
                Moat(
                    type=n.type,
                    note=n.note,
                    justification=" ; ".join(n.faits),
                    source="systeme:screening",
                    confiance=0.5,
                )
            )
            ecrites += 1
    return ecrites
