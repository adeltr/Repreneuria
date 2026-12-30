"""Les huit types d'agents. Aucun code n'est propre à une SOP."""

import re
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from repreneuria.apres_rachat.textes import cite, normaliser, ressemblance
from repreneuria.donnees.externe.client import ClientExterne
from repreneuria.donnees.reel import cessions, entreprises
from repreneuria.execution.agents.base import (
    MOIS,
    Agent,
    Resultat,
    Travail,
    nombres,
    nombres_connus,
)
from repreneuria.execution.agents.previsions import MOIS_MINIMUM, prevoir
from repreneuria.execution.agents.relances import decider
from repreneuria.execution.agents.tresorerie import Flux, projeter
from repreneuria.sops.schema import slug
from repreneuria.sops.validation import choix_de

TOLERANCE_EUR = 0.01
# Sans ce cadre, un petit modèle répond au document au lieu de le lire.
DEBUT = "Document à lire :\n"
FIN = "\n\nFin du document. Rends l'objet JSON avec les valeurs lues."
SEUIL_TIERS = 0.80
RELANCES_PAR_DOSSIER = 3
_MONTANT = r"[^\d\n]{0,20}(\d[\d \u202f\u00a0]*(?:[.,]\d{1,2})?)"
_ENGAGEMENTS = re.compile(
    r"\b(remise|geste commercial|avoir de|rembours\w+|dedommag\w+|garanti\w+|nous nous engageons|"
    r"offert\w*|gratuit\w*|mise en demeure|huissier|tribunal|poursuites?)\b"
)


def _dossier(donnees: Mapping[str, Any], sauf: tuple[str, ...] = ()) -> str:
    lignes = [
        f"{c} : {v.isoformat() if isinstance(v, date) else v}"
        for c, v in donnees.items()
        if c not in sauf and v not in (None, "") and not isinstance(v, dict)
    ]
    return "\n".join(lignes)


class Extracteur(Agent):
    TYPE = "extracteur"

    def executer(self, travail: Travail) -> Resultat:
        document = str(travail.donnees.get("document", ""))
        ajout = ""
        if "tiers" in travail.etape.sortie and travail.entreprise:
            ajout = (
                "« tiers » est l'entreprise qui a émis le document, jamais "
                f"{travail.entreprise.replace('-', ' ')}, qui le reçoit."
            )
        sortie = self._demander(travail, DEBUT + document + FIN, facultatif=True, ajout=ajout)
        if not re.search(r"\d", str(sortie.get("numero") or "0")):
            sortie["numero"] = None  # un nom pris pour un numéro
        manquants, signalements, confiances = [], [], {}
        for champ, declare in travail.etape.sortie.items():
            if champ == "champs_manquants":
                continue
            valeur = sortie.get(champ)
            if valeur in (None, ""):
                manquants.append(champ)
                sortie[champ] = "" if declare == "str" else None
                confiances[champ] = 0.0
                continue
            present = _dans_le_document(valeur, document)
            confiances[champ] = 1.0 if present else 0.0
            if not present:
                signalements.append(f"« {champ} » vaut {valeur}, introuvable dans le document")
            if isinstance(valeur, date) and valeur > travail.aujourd_hui:
                signalements.append(f"« {champ} » est dans le futur : {valeur.isoformat()}")
            if isinstance(valeur, float) and valeur <= 0:
                signalements.append(f"« {champ} » est nul ou négatif : {valeur}")
        if tiers := str(sortie.get("tiers") or ""):
            if travail.entreprise and slug(tiers) == travail.entreprise:
                signalements.append(f"« tiers » vaut {tiers} : c'est notre propre entreprise")
            elif re.search(r"\d{3}", tiers):
                signalements.append(f"« tiers » ressemble à un code : {tiers}")
        signalements += _totaux(document)
        sortie["champs_manquants"] = ", ".join(manquants)
        return Resultat(sortie, signalements, confiances)


def _dans_le_document(valeur: Any, document: str) -> bool:
    if isinstance(valeur, bool):
        return True
    if isinstance(valeur, int | float):
        return bool(nombres(f"{float(valeur):.2f}") & nombres(document))
    if isinstance(valeur, date):
        ecritures = {valeur.isoformat(), valeur.strftime("%d/%m/%Y"), valeur.strftime("%d.%m.%Y")}
        ecritures.add(f"{valeur.day} {MOIS[valeur.month - 1]} {valeur.year}")
        return any(e in normaliser(document) for e in ecritures)
    return cite(str(valeur), document)


def _totaux(document: str) -> list[str]:
    """Hors taxes + TVA = toutes taxes comprises, quand le document donne les trois."""

    def montant(motif: str) -> float | None:
        trouve = re.search(
            motif + r"[^\d\n]{0,20}(\d[\d \u202f\u00a0]*(?:[.,]\d{1,2})?)", document, re.I
        )
        return (
            float(re.sub(r"[ \u202f\u00a0]", "", trouve[1]).replace(",", ".")) if trouve else None
        )

    ht, tva, ttc = (
        montant(r"total ht"),
        montant(r"\btva\b(?: \d+(?:,\d)? ?%)?"),
        montant(r"total ttc"),
    )
    if ht is None or tva is None or ttc is None or abs(ht + tva - ttc) <= 0.02:
        return []
    return [f"Le total ne tombe pas juste : {ht:.2f} + {tva:.2f} n'est pas {ttc:.2f}"]


class Classeur(Agent):
    TYPE = "classeur"

    def executer(self, travail: Travail) -> Resultat:
        contenu = str(travail.donnees.get("document") or travail.donnees.get("texte") or "")
        sortie = self._demander(travail, contenu or _dossier(travail.donnees))
        champ = next(c for c, d in travail.etape.sortie.items() if choix_de(d))
        incertain = sortie[champ] == "incertain"
        return Resultat(sortie, ["Catégorie incertaine"] if incertain else [])


class Rapprocheur(Agent):
    """Des règles seulement : un écart ne dépend jamais de l'avis d'un modèle."""

    TYPE = "rapprocheur"

    def executer(self, travail: Travail) -> Resultat:
        reference = travail.reference
        if reference is None:
            return self._ecart(None, "Aucune référence dans l'outil pour ce dossier")
        ecart = 0.0
        motifs = []
        for champ, attendu in reference.items():
            propre = champ.removeprefix("reference_")
            lu = travail.donnees.get(propre)
            if lu is None or attendu is None:
                motifs.append(f"{propre} manquant")
            elif isinstance(attendu, int | float) and not isinstance(attendu, bool):
                difference = round(float(lu) - float(attendu), 2)
                if abs(difference) > TOLERANCE_EUR:
                    ecart += difference
                    motifs.append(f"{propre} : {float(lu):.2f} au lieu de {float(attendu):.2f}")
            elif normaliser(str(lu)) != normaliser(str(attendu)):
                proche = propre == "tiers" and ressemblance(str(lu), str(attendu)) >= SEUIL_TIERS
                motifs.append(
                    f"{propre} : « {lu} » {'ressemble à' if proche else 'au lieu de'} « {attendu} »"
                )
        if motifs:
            return self._ecart(ecart, " ; ".join(motifs))
        return Resultat({"statut": "conforme", "ecart_montant": 0.0, "motif_ecart": ""})

    @staticmethod
    def _ecart(montant: float | None, motif: str) -> Resultat:
        sortie = {
            "statut": "ecart",
            "ecart_montant": round(montant or 0.0, 2),
            "motif_ecart": motif,
        }
        return Resultat(sortie, [motif])


def controler_texte(texte: str, donnees: Mapping[str, Any]) -> list[str]:
    """Nombres absents du dossier, promesses et menaces."""
    problemes = [
        f"Le texte cite « {n} », absent du dossier"
        for n in sorted(nombres(texte) - nombres_connus(donnees))
    ]
    problemes += [
        f"Le texte engage l'entreprise ou menace : « {m} »"
        for m in sorted(set(_ENGAGEMENTS.findall(normaliser(texte))))
    ]
    return problemes


class Redacteur(Agent):
    TYPE = "redacteur"

    def executer(self, travail: Travail) -> Resultat:
        dossier = _dossier(travail.donnees)
        sortie = self._demander(travail, dossier)
        if problemes := self._problemes(sortie, travail):
            ajout = "Ta première version est refusée : " + " ; ".join(problemes) + "."
            sortie = self._demander(travail, dossier, ajout=ajout)
            problemes = self._problemes(sortie, travail)
        if problemes:
            # Un texte fautif ne sort pas de l'agent : l'humain écrit à sa place.
            vide = {c: "" for c, d in travail.etape.sortie.items() if d == "str"}
            return Resultat({**sortie, **vide}, problemes)
        return Resultat(sortie)

    @staticmethod
    def _problemes(sortie: Mapping[str, Any], travail: Travail) -> list[str]:
        texte = " ".join(str(v) for v in sortie.values() if isinstance(v, str))
        return controler_texte(texte, travail.donnees)


class Analyste(Agent):
    """Les calculs sont des fonctions ; le modèle commente leurs résultats."""

    TYPE = "analyste"
    CALCULS: Mapping[str, Callable[[list[float]], float]] = {
        "somme": sum,
        "moyenne": lambda x: sum(x) / len(x) if x else 0.0,
        "maximum": lambda x: max(x, default=0.0),
        "minimum": lambda x: min(x, default=0.0),
    }

    def executer(self, travail: Travail) -> Resultat:
        series = {
            c: [float(x) for x in v]
            for c, v in travail.donnees.items()
            if isinstance(v, list) and all(isinstance(x, int | float) for x in v)
        }
        resultats = {
            f"{nom} de {c}": round(calcul(serie), 2)
            for c, serie in series.items()
            for nom, calcul in self.CALCULS.items()
        }
        for c, serie in series.items():
            # Le nom du champ dit que la série est mensuelle : le code ne le devine pas.
            if c.endswith("_mensuel") and len(serie) >= MOIS_MINIMUM and min(serie) > 0:
                total = sum(prevoir(serie))
                resultats[f"prévision de {c}, douze mois à venir"] = round(total, 2)
        alertes: list[str] = []
        if "solde_bancaire" in travail.donnees and "flux" in travail.donnees:
            tresorerie, alertes = self._tresorerie(travail)
            resultats |= tresorerie
        sortie = self._demander(travail, _dossier(resultats) or _dossier(travail.donnees))
        texte = " ".join(str(v) for v in sortie.values() if isinstance(v, str))
        connus = nombres_connus({**travail.donnees, **resultats, "libelles": " ".join(resultats)})
        inconnus = [f"Chiffre non calculé : {n}" for n in sorted(nombres(texte) - connus)]
        return Resultat(sortie, alertes + inconnus)

    @staticmethod
    def _tresorerie(travail: Travail) -> tuple[dict[str, float], list[str]]:
        projection = projeter(
            float(travail.donnees["solde_bancaire"]),
            [Flux.model_validate(f) for f in travail.donnees["flux"]],
            travail.aujourd_hui,
            float(travail.donnees.get("seuil", 0) or 0),
        )
        resultats = {
            f"solde en fin de semaine du {s.lundi:%d/%m/%Y}": s.solde for s in projection.semaines
        }
        resultats["encaissements en retard, non comptés"] = projection.en_retard
        # L'alerte vient du code : un commentaire rassurant du modèle ne la cache pas.
        alertes = [
            f"Semaine du {s.lundi:%d/%m/%Y} sous le seuil : {s.solde:.2f} €"
            for s in projection.semaines
            if s.sous_le_seuil
        ]
        return resultats, alertes


class Coordinateur(Redacteur):
    """Décide par règles de la prochaine action ; n'écrit que si le message part au-dehors."""

    TYPE = "coordinateur"

    def executer(self, travail: Travail) -> Resultat:
        if "prochaine_action" not in travail.etape.sortie:
            return super().executer(travail)
        relances = int(travail.donnees.get("relances", 0) or 0)
        if sequence := travail.donnees.get("sequence"):
            jours = int(travail.donnees.get("jours", 0) or 0)
            action, motif = decider(str(sequence), jours, relances, travail.donnees)
            signalements = [motif] if action == "escalader" else []
            return Resultat({"prochaine_action": action, "message": motif}, signalements)
        if travail.donnees.get("litige") or relances >= RELANCES_PAR_DOSSIER:
            motif = "Litige déclaré" if travail.donnees.get("litige") else "Plafond de relances"
            return Resultat({"prochaine_action": "escalader", "message": motif}, [motif])
        attendre = bool(travail.donnees.get("reponse_attendue"))
        action = "attendre" if attendre else "relancer"
        message = f"Relance {relances + 1} sur {RELANCES_PAR_DOSSIER}" if not attendre else ""
        return Resultat({"prochaine_action": action, "message": message})


class Verificateur(Agent):
    """D'abord des règles ; le modèle ne peut qu'ajouter un refus, jamais lever celui du code."""

    TYPE = "verificateur"

    def executer(self, travail: Travail) -> Resultat:
        texte = f"{travail.donnees.get('objet', '')} {travail.donnees.get('message', '')}".strip()
        dossier = {c: v for c, v in travail.donnees.items() if c not in ("objet", "message")}
        problemes = controler_texte(texte, dossier) if texte else ["Aucun texte à contrôler"]
        if not problemes and self._client is not None:
            avis = self._demander(travail, f"{_dossier(dossier)}\n\nTexte proposé :\n{texte}")
            if not avis.get("conforme", False):
                problemes = [str(avis.get("motif_refus") or "Refusé sans motif")]
        motif = " ; ".join(problemes)
        return Resultat({"conforme": not problemes, "motif_refus": motif}, problemes)


class Veilleur(Agent):
    """N'interroge que des sources admises du registre, par le client commun."""

    TYPE = "veilleur"

    def __init__(self, client: Any, externe: ClientExterne) -> None:
        super().__init__(client)
        self._externe = externe

    def solvabilite(self, siren: str, deja_vues: frozenset[str] = frozenset()) -> list[Resultat]:
        """Nouvelles annonces de procédure collective ou de radiation d'un tiers."""
        annonces = cessions.lister_annonces(self._externe, siren, ("collective", "radiation"))
        return [
            Resultat(
                {
                    "siren": siren,
                    "alerte": a.libelle,
                    "source": a.adresse or a.id,
                    "date_source": a.parue_le,
                    "cle": a.id,
                },
                [a.libelle],
            )
            for a in annonces
            if a.id not in deja_vues
        ]

    def executer(self, travail: Travail) -> Resultat:
        siren = str(travail.donnees.get("siren", ""))
        vues = frozenset(travail.donnees.get("alertes_vues") or ())
        alertes = self.solvabilite(siren, vues)
        if not alertes:
            return Resultat(dict.fromkeys(travail.etape.sortie, ""))
        premiere = alertes[0]
        sortie = {c: premiere.sortie.get(c, "") for c in travail.etape.sortie}
        return Resultat(sortie, premiere.signalements)


class VerificateurDeTiers(Agent):
    """Contrôle un nouveau client ou fournisseur auprès du répertoire des entreprises."""

    TYPE = "verificateur"

    def __init__(self, externe: ClientExterne) -> None:
        super().__init__(None)
        self._externe = externe

    def executer(self, travail: Travail) -> Resultat:
        problemes = []
        try:
            fiche = entreprises.lire_fiche(self._externe, str(travail.donnees.get("siren", "")))
        except (entreprises.SirenInvalide, RuntimeError) as erreur:
            problemes.append(str(erreur))
        else:
            if not fiche.est_active:
                problemes.append(f"{fiche.nom} a cessé son activité")
            nom = str(travail.donnees.get("tiers", ""))
            if nom and ressemblance(nom, fiche.nom) < SEUIL_TIERS:
                problemes.append(f"Le SIREN est celui de {fiche.nom}, pas de {nom}")
        sortie = {"conforme": not problemes, "motif_refus": " ; ".join(problemes)}
        return Resultat(sortie, problemes)


CLASSES: Mapping[str, type[Agent]] = {
    c.TYPE: c for c in (Extracteur, Classeur, Rapprocheur, Redacteur, Analyste, Coordinateur)
} | {"verificateur": Verificateur, "veilleur": Veilleur}
