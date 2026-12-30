"""De chaque document aux observations, un passage à la fois."""

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion import extraction as ex
from repreneuria.apres_rachat.ingestion.detecteur import depuis_environnement
from repreneuria.apres_rachat.ingestion.formats import EXTENSIONS, DocumentIllisible, lire_document
from repreneuria.apres_rachat.ingestion.masque import Annuaire, Masque
from repreneuria.apres_rachat.ingestion.passages import decouper
from repreneuria.apres_rachat.tables import Observation, Passage
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Outil, Role
from repreneuria.donnees.systemes.ingestion import empreinte
from repreneuria.donnees.systemes.tables import Document

ENTRETIENS = "entretiens"
QUESTIONNAIRE = "questionnaire.csv"
_PSEUDONYME = re.compile(r"\bP-\d+\b")


def mots_connus(depot: Depot) -> list[str]:
    roles = [r.intitule for r in depot.lister(Role)]
    return [depot.entreprise().nom, *roles, *(o.nom for o in depot.lister(Outil))]


def ingerer(
    session: Session, depot: Depot, racine: Path, annuaire: Annuaire
) -> tuple[int, list[str]]:
    """Range en base les documents d'un pilote, noms masqués. Rend le nombre et les refus.

    Le type d'un document est le nom de son dossier.
    """
    textes: dict[Path, str] = {}
    refus: list[str] = []
    for chemin in sorted(p for p in racine.rglob("*") if p.is_file() and not p.is_symlink()):
        if chemin.suffix.lower() not in EXTENSIONS:
            refus.append(f"Format non pris en charge : {chemin.name}")
            continue
        try:
            textes[chemin] = lire_document(chemin)
        except DocumentIllisible as erreur:
            refus.append(str(erreur))
    masque = Masque(annuaire, depuis_environnement(), mots_connus(depot))
    for chemin, texte in textes.items():
        masque.apprendre(texte)
        masque.apprendre(chemin.stem.replace("_", " "))
    connus = {d.nom for d in depot.lister(Document)}
    nouveaux = 0
    for chemin, texte in textes.items():
        # Un nom de fichier porte souvent un nom de personne.
        nom = masque.masquer(str(chemin.relative_to(racine)).replace("_", " "))
        if nom in connus:
            continue
        session.add(
            Document(
                entreprise_id=depot.entreprise_id,
                nom=nom,
                type=chemin.parent.name,
                empreinte=empreinte(chemin),
                texte=masque.masquer(texte),
            )
        )
        connus.add(nom)
        nouveaux += 1
    session.flush()
    return nouveaux, refus


def preparer_passages(session: Session, depot: Depot, annuaire: Annuaire) -> int:
    """Masque et découpe les documents qui ne l'ont pas encore été."""
    faits = {p.document_id for p in depot.lister(Passage)}
    documents = [d for d in depot.lister(Document) if d.nom != QUESTIONNAIRE]
    masque = Masque(annuaire, depuis_environnement(), mots_connus(depot))
    # Les entretiens d'abord : les gens s'y présentent par leur nom complet.
    for document in sorted(documents, key=lambda d: (d.type != ENTRETIENS, d.nom)):
        masque.apprendre(document.texte)
    nombre = 0
    for document in documents:
        if document.id in faits:
            continue
        for rang, morceau in enumerate(decouper(masque.masquer(document.texte)), start=1):
            session.add(
                Passage(
                    entreprise_id=depot.entreprise_id,
                    document_id=document.id,
                    rang=rang,
                    repere=morceau.repere,
                    texte=morceau.texte,
                )
            )
            nombre += 1
    session.flush()
    return nombre


def _titre(texte: str) -> str:
    premiere = next((x for x in texte.splitlines() if x.strip()), "")
    return re.split(r"\s[—–-]\s", premiere.strip("# "))[-1].strip()


def _enregistrer(
    session: Session,
    depot: Depot,
    trouvailles: Iterable[ex.Trouvaille],
    source: str,
    confiance: float,
    communs: dict[str, Any],
) -> None:
    for t in trouvailles:
        session.add(
            Observation(
                entreprise_id=depot.entreprise_id,
                type=t.type,
                contenu={**t.contenu, **communs},
                source=source,
                citation=t.citation,
                confiance=confiance,
            )
        )


def lire_passage(
    session: Session, depot: Depot, client: ClientModele, passage: Passage, contexte: ex.Contexte
) -> None:
    document = depot.obtenir(Document, passage.document_id)
    entretien = document.type == ENTRETIENS
    source = f"{'entretien' if entretien else 'document'}:{document.id}#{passage.rang}"
    annee = ex.annee_du_document(document.texte)
    communs = {"document": document.type, "annee": annee}
    trouvailles: list[ex.Trouvaille] = []
    if entretien:
        titre = _titre(document.texte)
        role = ex.role_connu(titre, document.texte, contexte.roles) or titre
        communs["entretien"] = str(document.id)
        trouvailles, passage.rejets = ex.extraire_entretien(client, passage.texte, contexte, role)
        if passage.rang == 1 and (qui := _PSEUDONYME.search(passage.texte)):
            trouvailles.append(
                ex.Trouvaille(
                    type="personne",
                    contenu={"pseudonyme": qui[0], "role": role},
                    citation=titre,
                )
            )
    elif arborescence := ex.lire_arborescence(passage.texte):
        trouvailles = arborescence
    else:
        trouvailles, passage.rejets = ex.extraire_document(client, passage.texte, contexte)
    if passage.rang == 1 and document.type == "procedures":
        trouvailles = [
            *trouvailles,
            ex.Trouvaille(
                type="processus", contenu={"nom": _titre(document.texte)}, citation=document.nom
            ),
        ]
    if document.type == "procedures":
        communs["processus"] = _titre(document.texte)
    confiance = ex.CONFIANCE.get(document.type, ex.CONFIANCE_AUTRE)
    _enregistrer(session, depot, trouvailles, source, confiance, communs)
    passage.lu = True
    session.flush()


def passages_a_lire(session: Session, depot: Depot) -> list[Passage]:
    requete = (
        select(Passage)
        .join(Document, Document.id == Passage.document_id)
        .where(Passage.entreprise_id == depot.entreprise_id, Passage.lu.is_(False))
        .add_columns(Document.nom)
    )
    # Trié ici, pas en base : l'ordre ne doit pas dépendre de la langue du serveur.
    lignes = sorted(session.execute(requete).all(), key=lambda x: (x[1], x[0].rang))
    return [x[0] for x in lignes]
