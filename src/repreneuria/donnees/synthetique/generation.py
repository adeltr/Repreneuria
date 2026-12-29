"""Production puis chargement de l'entreprise de test."""

import csv
import io
import json
import random
from collections.abc import Iterable, Sequence
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from repreneuria.coeur.organisation.depot import Depot
from repreneuria.coeur.organisation.tables import Entreprise
from repreneuria.donnees.reel.comptes import ComptesAnnuels, LigneDeCompte
from repreneuria.donnees.synthetique import textes
from repreneuria.donnees.synthetique.profil import Profil, lire_profil
from repreneuria.donnees.synthetique.ventes import generer_ventes
from repreneuria.donnees.synthetique.verite import construire_verite, couts_cales
from repreneuria.donnees.systemes.correspondance import lire_correspondance
from repreneuria.donnees.systemes.ingestion import importer_documents, importer_export
from repreneuria.donnees.systemes.lecture import Lecture, lire_export

# Sources des documents. `verite.json` et `defauts.md` n'en font jamais partie.
DOSSIERS_DOCUMENTS = ("documents", "entretiens")
SECTIONS_HORS_ONTOLOGIE = ("mesures", "noms_fictifs")


def _csv(entetes: Sequence[str], lignes: Iterable[Sequence[Any]]) -> str:
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";", lineterminator="\n")
    ecrivain.writerow(entetes)
    ecrivain.writerows(lignes)
    return tampon.getvalue()


def lire_balance(dossier: Path, exercice: int) -> tuple[dict[str, float], dict[str, str]]:
    correspondance = lire_correspondance(dossier / "exports/correspondance.yaml")
    export = next(e for e in correspondance.exports if e.type == "comptes")
    lignes = [
        x for x in lire_export(dossier / "exports", export).lignes if x["exercice"] == exercice
    ]
    return (
        {x["numero_pcg"]: x["montant"] for x in lignes},
        {x["numero_pcg"]: x["libelle"] for x in lignes},
    )


def fabriquer(dossier: Path) -> dict[str, str]:
    """Contenu de chaque fichier généré. Même profil, même balance : mêmes fichiers."""
    profil: Profil = lire_profil(dossier / "profil.yaml")
    comptes, libelles = lire_balance(dossier, profil.exercice)

    def alea(usage: str) -> random.Random:
        """Une suite par usage : modifier l'un ne change pas les autres."""
        return random.Random(f"{profil.graine}:{usage}")

    chiffre_affaires = comptes["707"] + comptes["706"]
    tableaux, mesures = generer_ventes(profil, chiffre_affaires, comptes["37"], alea("ventes"))
    fichiers = {f"exports/{nom}": _csv(*tableau) for nom, tableau in tableaux.items()}
    couts = couts_cales(profil, comptes["641"] + comptes["645"])
    fichiers["exports/paie.csv"] = _csv(
        ["Emploi", "Effectif", "Coût chargé", "Heures"],
        [
            [
                r.intitule,
                r.effectif,
                f"{couts[c] * r.effectif:.2f}".replace(".", ","),
                r.effectif * profil.heures_an,
            ]
            for c, r in profil.roles.items()
        ],
    )
    generes = {
        **textes.procedures(profil),
        "organisation/organigramme.md": textes.organigramme(profil),
        **textes.fiches_de_poste(profil, alea("fiches")),
    }
    fichiers |= {f"documents/generes/{nom}": texte for nom, texte in generes.items()}
    fichiers |= {
        f"entretiens/{nom}": texte
        for nom, texte in textes.entretiens(profil, alea("entretiens")).items()
    }
    fichiers["questionnaire.csv"] = _csv(
        ["Emploi", "Répondant", "Tâche", "Part du temps (%)"],
        textes.questionnaire(profil, alea("questionnaire")),
    )
    verite = {
        **construire_verite(profil, comptes, libelles),
        "mesures": mesures,
        "noms_fictifs": textes.noms_fictifs(profil),
    }
    fichiers["verite.json"] = json.dumps(verite, ensure_ascii=False, indent=1) + "\n"
    return fichiers


def generer(dossier: Path) -> int:
    fichiers = fabriquer(dossier)
    for nom, contenu in fichiers.items():
        chemin = dossier / nom
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(contenu, "utf-8")
    return len(fichiers)


def charger_entreprise_de_test(session: Session, dossier: Path) -> tuple[UUID, list[Lecture], int]:
    """Charge ce qu'une vraie entreprise remettrait, et rien de la vérité terrain."""
    profil = lire_profil(dossier / "profil.yaml")
    entreprise = Entreprise(**profil.entreprise)
    session.add(entreprise)
    session.flush()
    depot = Depot(session, entreprise.id)
    correspondance = lire_correspondance(dossier / "exports/correspondance.yaml")
    lectures = [
        importer_export(session, depot, dossier / "exports", export, "générateur")
        for export in correspondance.exports
    ]
    chemins = [p for d in DOSSIERS_DOCUMENTS for p in (dossier / d).rglob("*.md")]
    chemins.append(dossier / "questionnaire.csv")
    return entreprise.id, lectures, importer_documents(session, depot, dossier, chemins)


def comptes_annuels(dossier: Path) -> list[ComptesAnnuels]:
    """Balance de l'entreprise de test, au même format que les comptes publics."""
    profil = lire_profil(dossier / "profil.yaml")
    exercices = []
    for annee in range(profil.exercice - 2, profil.exercice + 1):
        montants, libelles = lire_balance(dossier, annee)
        exercices.append(
            ComptesAnnuels(
                siren=profil.entreprise["siren"],
                cloture=date(annee, 12, 31),
                chiffre_affaires=sum(montants.get(n, 0) for n in ("707", "706", "701")),
                lignes=tuple(
                    LigneDeCompte(numero_pcg=n, libelle=libelles[n], montant=m)
                    for n, m in montants.items()
                ),
            )
        )
    return exercices


def factures(dossier: Path) -> list[tuple[str, date, float]]:
    """(client, date, montant) de chaque facture de l'entreprise de test."""
    correspondance = lire_correspondance(dossier / "exports/correspondance.yaml")
    export = next(e for e in correspondance.exports if e.type == "factures")
    lignes = lire_export(dossier / "exports", export).lignes
    return [(x["client"], x["date"], x["montant"]) for x in lignes]
