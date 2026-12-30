"""Rapport de screening en Markdown, écrit à partir des seules données du screening."""

from collections.abc import Iterable, Sequence

from repreneuria.avant_rachat import dependance, moats
from repreneuria.avant_rachat.constats import Constat, Etat, Unite
from repreneuria.avant_rachat.format import en_monnaie, fois, k_euros, nombres_inconnus, taux
from repreneuria.avant_rachat.marches import regles
from repreneuria.avant_rachat.screening import Screening
from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide
from repreneuria.coeur.modeles.client import ClientModele, ErreurModele
from repreneuria.coeur.valeur.parametres import SCENARIOS

ETATS: dict[Etat, str] = {
    "calcule": "calculé",
    "estime": "estimé",
    "a_confirmer": "à confirmer",
}
MODES = {"humain": "humain", "augmente": "augmenté", "automatise": "automatisé"}


def valeur(v: float | str | None, unite: Unite) -> str:
    if v is None:
        return "—"
    if isinstance(v, str):
        return v
    formes = {
        "euros": k_euros(v),
        "taux": taux(v),
        "ratio": fois(v),
        "jours": f"{v:.0f} jours",
    }
    return formes.get(unite, f"{v:.0f}")


def _tableau(entetes: Sequence[str], lignes: Iterable[Sequence[str]]) -> list[str]:
    def rangee(cellules: Sequence[str]) -> str:
        return "| " + " | ".join(c.replace("|", "/") for c in cellules) + " |"

    return [rangee(entetes), "|" + "---|" * len(entetes), *(rangee(x) for x in lignes), ""]


def _constats(titre: str, constats: Sequence[Constat]) -> list[str]:
    if not constats:
        return [f"**{titre}.** Aucune trace publique.", ""]
    return [
        f"**{titre}**",
        "",
        *_tableau(
            ("Fait", "Valeur", "État", "Source", "Date"),
            (
                (c.libelle, valeur(c.valeur, c.unite), ETATS[c.etat], c.source, str(c.jour or "—"))
                for c in constats
            ),
        ),
    ]


def _synthese(s: Screening) -> list[str]:
    lignes = ["## 1. Synthèse", ""]
    if s.synthese_redigee:
        lignes += [s.synthese_redigee, ""]
    lignes += [f"- {x}" for x in s.verdict]
    for titre, elements in (("Forces", s.forces), ("Risques", s.risques)):
        lignes += ["", f"**{titre}**", ""]
        lignes += [f"- {x}" for x in elements] or ["- Rien de net dans les données publiques."]
    return [*lignes, ""]


def _finance(s: Screening) -> list[str]:
    annees = [str(e.cloture) for e in s.finance.exercices]
    return [
        "## 2. Chiffres clés",
        "",
        f"Source : {s.finance.source}.",
        "",
        *_tableau(
            ("", *annees, "État"),
            (
                (x.libelle, *(valeur(v, x.unite) for v in x.valeurs), ETATS[x.etat])
                for x in s.chiffres_cles
            ),
        ),
        "## 3. EBITDA retraité",
        "",
        f"EBITDA retenu : **{k_euros(s.finance.ebitda_retraite)}**.",
        "",
        *_tableau(
            ("Retraitement", "Montant", "État", "Justification"),
            (
                (r.libelle, valeur(r.montant, "euros"), ETATS[r.etat], r.justification)
                for r in s.finance.retraitements
            ),
        ),
    ]


def _marche(s: Screening) -> list[str]:
    lignes = ["## 4. Marché, pairs et signaux externes", ""]
    pairs = s.intelligence.pairs
    if s.cible.marche == "canada":
        lignes += [
            "**Pairs.** Aucun : au Canada, les sociétés non cotées ne publient pas leurs comptes. "
            "Le multiple d'entrée est un repère nord-américain, à confirmer avec un évaluateur.",
            "",
        ]
    elif pairs is None:
        lignes += ["**Pairs.** Pas assez d'entreprises comparables aux chiffres publics.", ""]
    else:
        taille = (
            "50 à 499 salariés, faute de pairs assez nombreux"
            if pairs.elargi
            else ("100 à 249 salariés")
        )
        lignes += [
            f"**Pairs** : entreprises du code {pairs.code_naf}, {taille}. "
            f"{pairs.effectif} recensées, {pairs.exploitables} aux chiffres publics et récents "
            f"(source : {pairs.source}, lue le {s.etabli_le}). Les comptes confidentiels "
            "manquent à l'échantillon.",
            "",
        ]

        def forme(indicateur: str, v: float) -> str:
            return valeur(v, "taux" if indicateur.startswith("Taux") else "jours")

        lignes += _tableau(
            ("Indicateur", "Cible", "Quartile 1", "Médiane", "Quartile 3", "Pairs"),
            (
                (
                    p.distribution.indicateur,
                    forme(p.distribution.indicateur, p.cible),
                    forme(p.distribution.indicateur, p.distribution.premier_quartile),
                    forme(p.distribution.indicateur, p.distribution.mediane),
                    forme(p.distribution.indicateur, p.distribution.troisieme_quartile),
                    str(p.distribution.effectif),
                )
                for p in pairs.positions
            ),
        )
    return [
        *lignes,
        *(
            ["**Situation légale et marché local.** Non regardés : aucune source branchée.", ""]
            if s.cible.marche == "canada"
            else [
                *_constats("Situation légale", s.intelligence.situation),
                *_constats("Marché local", s.intelligence.marche_local),
            ]
        ),
        *_constats("Signaux d'activité", s.intelligence.signaux),
        *_constats("Conjoncture", s.intelligence.conjoncture),
    ]


def _moats_et_dependance(s: Screening) -> list[str]:
    perte = s.dependance.perte
    return [
        "## 5. MOATs",
        "",
        "Notes de 0 à 3. Les comptes seuls ne justifient jamais 3.",
        "",
        *_tableau(
            ("MOAT", "Note", "État", "Faits"),
            (
                (
                    moats.NOMS[n.type],
                    "—" if n.note is None else str(n.note),
                    ETATS[n.etat],
                    " ; ".join(n.faits) or "Aucun fait public : voir les questions",
                )
                for n in s.moats
            ),
        ),
        "## 6. Dépendance aux personnes clés",
        "",
        f"Score : **{s.dependance.score:.0f} sur 100**. "
        f"{taux(s.dependance.part_par_defaut, 0)} du poids repose sur une valeur par défaut.",
        "",
        *_tableau(
            ("Critère", "Points", "Poids", "État"),
            (
                (dependance.NOMS[x.critere], f"{x.points:.0f}", f"{x.poids:.0f}", ETATS[x.etat])
                for x in s.dependance.lignes
            ),
        ),
        f"Marge exposée par an : {k_euros(perte['central'])} dans le scénario central, "
        f"de {k_euros(perte['haut'])} à {k_euros(perte['bas'])} (estimé).",
        "",
    ]


def _potentiel(s: Screening) -> list[str]:
    ia = s.potentiel
    relues = "relues" if ia.notes_relues else "proposées par un modèle et pas encore relues"
    return [
        "## 7. Potentiel IA",
        "",
        "**Hypothèse non validée sur un cas réel.** Profil de secteur "
        f"« {ia.profil} » appliqué à {k_euros(ia.masse_salariale)} de masse salariale. "
        f"Notes d'automatisabilité {relues}.",
        "",
        *_tableau(
            ("Par an (estimé)", *SCENARIOS),
            (
                ("Gain capté, avant coûts", *(k_euros(ia.gain_brut[x]) for x in SCENARIOS)),
                ("Gain net", *(k_euros(ia.gain_net[x]) for x in SCENARIOS)),
            ),
        ),
        *_tableau(
            ("Métier", "Part de la masse salariale", "Note moyenne", "Mode"),
            (
                (
                    m.metier,
                    taux(m.part_masse_salariale, 0),
                    taux(m.note_moyenne, 0),
                    MODES[m.mode],
                )
                for m in ia.metiers
            ),
        ),
    ]


def _moic(s: Screening) -> list[str]:
    lignes = ["## 8. MOIC", ""]
    if s.moic is None:
        return [*lignes, f"Non calculable : {s.moic_impossible}.", ""]
    m, h = s.moic, s.moic.hypotheses
    multiples = sorted({x.multiple_entree for x in m.sensibilite})
    parts = sorted({x.part_du_potentiel_ia for x in m.sensibilite})
    grille = {(x.multiple_entree, x.part_du_potentiel_ia): x.moic for x in m.sensibilite}
    return [
        *lignes,
        "Calculé par le moteur de scénarios. Leviers validés pour simulation par "
        f"{m.leviers_valides_par}.",
        "",
        *_tableau(
            ("", *SCENARIOS),
            (
                ("**MOIC**", *(f"**{fois(m.moic[x])}**" for x in SCENARIOS)),
                ("EBITDA à la sortie", *(k_euros(m.ebitda_sortie[x]) for x in SCENARIOS)),
                ("Croissance annuelle", *(taux(h.croissance[x]) for x in SCENARIOS)),
            ),
        ),
        f"Hypothèses de l'analyste : entrée à {fois(h.multiple_entree)} l'EBITDA, sortie à "
        f"{fois(h.multiple_sortie)}, dette de {k_euros(h.dette)} à {taux(h.taux_interet)}, "
        f"détention de {h.duree} ans. Prix des titres : {k_euros(m.prix_des_titres)}, dette nette "
        f"des comptes déduite. Fonds propres investis : {k_euros(m.fonds_propres)}. "
        f"Flux annuel estimé : {k_euros(m.flux_annuel)}.",
        "",
        "**D'où vient le MOIC central**",
        "",
        *_tableau(("Source", "Apport"), ((c.libelle, fois(c.moic)) for c in m.decomposition)),
        "**Sensibilité** : MOIC selon le prix payé et la part du potentiel IA réellement captée.",
        "",
        *_tableau(
            ("Multiple d'entrée", *(f"IA captée à {taux(x, 0)}" for x in parts)),
            ((fois(e), *(fois(grille[e, x]) for x in parts)) for e in multiples),
        ),
    ]


def rendre(s: Screening) -> str:
    with en_monnaie(regles(s.cible.marche).monnaie):
        return _rendre(s)


def _rendre(s: Screening) -> str:
    identite = f"SIREN {s.cible.siren}" if s.cible.siren else "Entreprise fictive"
    if s.cible.marche == "canada":
        identite = "Marché canadien, montants en dollars canadiens"
    lignes = [
        f"# Screening — {s.cible.nom}",
        "",
        f"{identite}. Activité {s.cible.code_naf or 'inconnue'}, secteur « {s.cible.secteur} ». "
        f"Établi le {s.etabli_le} à partir des données disponibles à cette date.",
        "",
        "Chaque chiffre est **calculé** (tiré des données), **estimé** (issu d'une hypothèse) ou "
        "**à confirmer** (à demander en data room).",
        "",
        *_synthese(s),
        *_finance(s),
        *_marche(s),
        *_moats_et_dependance(s),
        *_potentiel(s),
        *_moic(s),
        "## 9. À confirmer en data room",
        "",
        *_tableau(("Sujet", "Question"), ((q.sujet, q.texte) for q in s.questions)),
        "**Limites**",
        "",
        *(f"- {x}" for x in s.limites),
    ]
    return "\n".join(lignes) + "\n"


class SyntheseRedigee(Modele):
    texte: TexteNonVide


def rediger_synthese(client: ClientModele, s: Screening) -> Screening:
    """Le modèle rédige ; un seul nombre absent des données fait rejeter son texte."""
    with en_monnaie(regles(s.cible.marche).monnaie):
        return _rediger(client, s)


def _rediger(client: ClientModele, s: Screening) -> Screening:
    reponse = client.appel_type(
        SyntheseRedigee,
        "Rédige en français une synthèse de 5 phrases au plus pour un repreneur. Recopie les "
        "nombres exactement comme ils sont écrits. N'en calcule et n'en ajoute aucun.",
        "\n".join(_synthese(s)),
        etape="synthese",
    )
    if inconnus := nombres_inconnus(reponse.texte, s.model_dump()):
        raise ErreurModele(f"Synthèse rejetée, nombres absents des données : {inconnus}")
    return s.model_copy(update={"synthese_redigee": reponse.texte})
