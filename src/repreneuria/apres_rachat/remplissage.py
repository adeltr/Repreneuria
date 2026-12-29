"""Remplit l'ontologie d'une entreprise à partir de ses quatre sources."""

from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session

from repreneuria.apres_rachat.ingestion.extraction import Contexte
from repreneuria.apres_rachat.ingestion.lecture import (
    QUESTIONNAIRE,
    lire_passage,
    passages_a_lire,
    preparer_passages,
)
from repreneuria.apres_rachat.ingestion.masque import Annuaire
from repreneuria.apres_rachat.questionnaire import agreger, anonymiser
from repreneuria.apres_rachat.rapprochement import Rapprochement
from repreneuria.apres_rachat.systemes import VOLUMES, lire_systemes
from repreneuria.apres_rachat.tables import Contradiction, Passage
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.coeur.modeles.client import ClientModele
from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import ENTITES, Compte, Fait, Indicateur, Role, Tache
from repreneuria.coeur.vocabulaire.registre import vocabulaire_actif
from repreneuria.donnees.systemes.ingestion import empreinte, lire_enregistrements
from repreneuria.donnees.systemes.tables import Document, ImportSysteme


def contexte_de(session: Session, depot: Depot) -> Contexte:
    paie = lire_enregistrements(session, depot, "paie")
    extension = vocabulaire_actif(depot.entreprise().secteur).extension
    return Contexte(
        roles=tuple(dict.fromkeys(str(x["role"]) for x in paie)), outils=tuple(extension.outils)
    )


def lire_documents(
    session: Session,
    depot: Depot,
    client: ClientModele,
    annuaire: Annuaire,
    avancement: Callable[[int, int], None] = lambda fait, total: None,
) -> int:
    """Rend le nombre de passages lus. Enregistre après chacun : un arrêt ne perd rien."""
    preparer_passages(session, depot, annuaire)
    session.commit()
    contexte = contexte_de(session, depot)
    a_lire = passages_a_lire(session, depot)
    for rang, passage in enumerate(a_lire, start=1):
        lire_passage(session, depot, client, passage, contexte)
        session.commit()
        avancement(rang, len(a_lire))
    return len(a_lire)


class DejaRemplie(ValueError):
    """Remplir deux fois doublerait les faits, y compris ceux qu'un humain a validés."""


class Bilan(Modele):
    passages: int
    rejets: int
    faits: dict[str, int]
    contradictions: int


def remplir(
    session: Session,
    depot: Depot,
    client: ClientModele,
    annuaire: Annuaire,
    avancement: Callable[[int, int], None] = lambda fait, total: None,
) -> Bilan:
    """Reprend où un arrêt précédent s'est produit. Tous les faits naissent `propose`."""
    if depot.lister(Tache):
        raise DejaRemplie("Cette ontologie est déjà remplie : la suite se fait dans la revue")
    if not any(i.type == "paie" for i in depot.lister(ImportSysteme)):
        raise ValueError("Aucun export de paie : les rôles et leur effectif en viennent")
    if not depot.lister(Role):
        lire_systemes(session, depot)
        session.commit()
    lire_documents(session, depot, client, annuaire, avancement)
    indicateurs = {i.nom: i.valeur for i in depot.lister(Indicateur)}
    volumes = {t: indicateurs[nom] for t, nom in VOLUMES.items() if nom in indicateurs}
    Rapprochement(session, depot, volumes).lancer()
    session.commit()
    passages = depot.lister(Passage)
    par_table: dict[type[Fait], int] = {t: len(depot.lister(t)) for t in ENTITES if t is not Compte}
    return Bilan(
        passages=len(passages),
        rejets=sum(p.rejets for p in passages),
        faits={t.__tablename__: n for t, n in par_table.items() if n},
        contradictions=len(depot.lister(Contradiction)),
    )


def ranger_questionnaire(session: Session, depot: Depot, chemin: Path) -> int:
    """Rend le nombre de rôles qui ont répondu, 0 s'il est déjà rangé.

    Un numéro remplace l'identité du répondant.
    """
    if any(d.nom == QUESTIONNAIRE for d in depot.lister(Document)):
        return 0
    texte = chemin.read_text("utf-8-sig")
    resultats = agreger(texte)
    session.add(
        Document(
            entreprise_id=depot.entreprise_id,
            nom=QUESTIONNAIRE,
            type="questionnaire",
            empreinte=empreinte(chemin),
            texte=anonymiser(texte),
        )
    )
    session.flush()
    return len(resultats)
