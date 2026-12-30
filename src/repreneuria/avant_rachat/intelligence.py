"""Intelligence externe : des faits datés et sourcés, jamais de conclusion sans donnée."""

import statistics
from collections.abc import Callable, Sequence
from datetime import date

from repreneuria.avant_rachat.constats import Constat, Unite
from repreneuria.avant_rachat.finance import AnalyseFinanciere
from repreneuria.coeur.domaine.modeles import Modele
from repreneuria.donnees.canada import conjoncture as canadienne
from repreneuria.donnees.canada import contrats
from repreneuria.donnees.externe.client import ClientExterne, ErreurSource
from repreneuria.donnees.reel import cessions, entreprises, marches_publics, ratios
from repreneuria.donnees.reel import conjoncture as sectorielle
from repreneuria.donnees.reel.entreprises import Fiche
from repreneuria.donnees.reel.ratios import Distribution, Ratios

TRANCHES_ELARGIES = ("21", "22", "31", "32")  # de 50 à 499 salariés
ALERTES_LEGALES: tuple[cessions.Famille, ...] = ("collective", "conciliation", "radiation")


class Position(Modele):
    """Place de la cible dans la distribution de ses pairs."""

    distribution: Distribution
    cible: float
    quartile: int  # 1 : parmi les plus faibles ; 4 : parmi les plus élevés


class Pairs(Modele):
    code_naf: str
    effectif: int  # entreprises comparables recensées
    exploitables: int  # dont les chiffres sont publics et récents
    elargi: bool
    croissance_mediane: float | None
    positions: tuple[Position, ...]
    source: str = "ratios-inpi"

    def position(self, indicateur: str) -> Position | None:
        return next((p for p in self.positions if p.distribution.indicateur == indicateur), None)


class Intelligence(Modele):
    situation: tuple[Constat, ...]
    marche_local: tuple[Constat, ...]
    signaux: tuple[Constat, ...]
    conjoncture: tuple[Constat, ...]
    pairs: Pairs | None


def situation_legale(client: ClientExterne, fiche: Fiche, lu_le: date) -> list[Constat]:
    source = entreprises.SOURCE
    constats = [
        Constat(
            libelle=libelle, valeur=valeur, unite=unite, etat="calcule", source=source, jour=lu_le
        )
        for libelle, valeur, unite in (
            ("Statut", "active" if fiche.est_active else "cessée", "texte"),
            ("Création", str(fiche.cree_le or "inconnue"), "texte"),
            ("Catégorie INSEE, groupe compris", fiche.categorie or "inconnue", "texte"),
            ("Établissements ouverts", float(fiche.etablissements_ouverts), "nombre"),
            ("Mandataires déclarés", float(len(fiche.dirigeants)), "nombre"),
        )
    ]
    societes = [d.siren for d in fiche.dirigeants if d.siren]
    for siren, nom in [(fiche.siren, "la cible"), *((s, f"sa mandataire {s}") for s in societes)]:
        annonces = cessions.lister_annonces(client, siren, ALERTES_LEGALES)
        if not annonces:
            constats.append(
                Constat(
                    libelle=f"Procédures et radiations publiées pour {nom}",
                    valeur=0,
                    unite="nombre",
                    etat="calcule",
                    source=cessions.SOURCE,
                    jour=lu_le,
                )
            )
        constats += [
            Constat(
                libelle=f"{a.libelle} : {nom}",
                valeur=a.adresse or a.id,
                unite="texte",
                etat="calcule",
                source=cessions.SOURCE,
                jour=a.parue_le,
            )
            for a in annonces[:5]
        ]
    return constats


def _quartile(valeur: float, d: Distribution) -> int:
    return 1 + sum(
        valeur > borne for borne in (d.premier_quartile, d.mediane, d.troisieme_quartile)
    )


def _croissance_mediane(tous: Sequence[Ratios]) -> float | None:
    """Médiane des croissances annuelles sur le dernier exercice de chaque entreprise."""
    par_siren: dict[str, list[Ratios]] = {}
    for r in sorted(tous, key=lambda r: r.cloture, reverse=True):
        par_siren.setdefault(r.siren, []).append(r)
    evolutions = []
    for liste in par_siren.values():
        if len(liste) < 2 or not 330 < (liste[0].cloture - liste[1].cloture).days < 400:
            continue
        recent, avant = liste[0].chiffre_affaires, liste[1].chiffre_affaires
        if recent and avant and avant > 0:
            evolutions.append(recent / avant - 1)
    return statistics.median(evolutions) if len(evolutions) >= 4 else None


def comparer_aux_pairs(
    client: ClientExterne,
    code_naf: str,
    siren: str | None,
    finance: AnalyseFinanciere,
    lu_le: date,
    minimum: int,
) -> Pairs | None:
    depuis = date(lu_le.year - 3, 1, 1)
    elargi = False
    fiches = entreprises.lister_pairs(client, code_naf)

    def exploiter(liste: list[Fiche]) -> list[Ratios]:
        autres = [f.siren for f in liste if f.siren != siren]
        return [r for r in ratios.lire_ratios(client, autres) if r.cloture >= depuis]

    lus = exploiter(fiches)
    if len({r.siren for r in lus}) < minimum:
        elargi = True
        fiches = entreprises.lister_pairs(client, code_naf, TRANCHES_ELARGIES)
        lus = exploiter(fiches)
    distributions = ratios.comparer(lus, depuis)
    if not distributions:
        return None
    dernier = finance.dernier
    # Seulement les indicateurs dont la définition est la même des deux côtés.
    cible = {
        "Taux de marge brute": dernier.taux_marge_brute,
        "Taux d'EBE": dernier.taux_ebitda,
        "Délai clients (jours)": dernier.delai_clients_hors_taxe,
    }
    return Pairs(
        code_naf=code_naf,
        effectif=len([f for f in fiches if f.siren != siren]),
        exploitables=len({r.siren for r in lus}),
        elargi=elargi,
        croissance_mediane=_croissance_mediane(lus),
        positions=tuple(
            Position(
                distribution=d,
                cible=cible[d.indicateur],
                quartile=_quartile(cible[d.indicateur], d),
            )
            for d in distributions
            if d.indicateur in cible
        ),
    )


def marche_local(
    client: ClientExterne, code_naf: str, departement: str, lu_le: date
) -> list[Constat]:
    depuis = date(lu_le.year - 5, lu_le.month, 1)
    actives, fiches = entreprises.lister_activite_locale(client, code_naf, departement, True)
    fermees, anciennes = entreprises.lister_activite_locale(client, code_naf, departement, False)

    def constat(libelle: str, valeur: float, complet: bool) -> Constat:
        return Constat(
            # Au-delà de 500 fiches, seule une partie est lue.
            libelle=libelle if complet else f"{libelle} (au moins)",
            valeur=valeur,
            unite="nombre",
            etat="calcule" if complet else "estime",
            source=entreprises.SOURCE,
            jour=lu_le,
        )

    creees = sum(1 for f in fiches if f.cree_le and f.cree_le >= depuis)
    cessees = sum(1 for f in anciennes if f.fermee_le and f.fermee_le >= depuis)
    zone = f"{code_naf} dans le département {departement}"
    return [
        constat(f"Entreprises actives de même activité ({zone})", float(actives), True),
        constat("Créées depuis 5 ans et encore actives", float(creees), len(fiches) >= actives),
        constat("Cessées depuis 5 ans", float(cessees), len(anciennes) >= fermees),
    ]


def marches_gagnes(client: ClientExterne, siren: str, lu_le: date) -> list[Constat]:
    m = marches_publics.lire_marches(client, siren, date(lu_le.year - 3, lu_le.month, 1))
    lignes: list[tuple[str, float | str, Unite]] = [
        (
            "Marchés publics gagnés en 3 ans" + ("" if m.complet else " (au moins)"),
            m.nombre,
            "nombre",
        )
    ]
    if m.nombre and m.montant_median is not None and m.part_premier_acheteur is not None:
        lignes += [
            ("Montant médian publié, souvent un plafond", m.montant_median, "euros"),
            ("Acheteurs publics différents", m.acheteurs, "nombre"),
            ("Part des marchés venant du premier acheteur", m.part_premier_acheteur, "taux"),
        ]
    return [
        Constat(
            libelle=libelle,
            valeur=valeur,
            unite=unite,
            etat="calcule",
            source=marches_publics.SOURCE,
            jour=lu_le,
        )
        for libelle, valeur, unite in lignes
    ]


def conjoncture_du_secteur(client: ClientExterne, code_naf: str, lu_le: date) -> list[Constat]:
    """Évolution sur un an. Le secteur couvert est parfois plus large que l'activité."""
    constats = []
    for serie in (sectorielle.activite(client, code_naf), sectorielle.prix(client, code_naf)):
        if serie is None or (evolution := serie.evolution_annuelle) is None:
            continue
        constats.append(
            (f"{serie.libelle} sur un an (code {serie.code}, {serie.dernier_mois})", evolution)
        )
    if faillites := sectorielle.defaillances(client, code_naf):
        constats.append(
            (f"Défaillances du secteur sur un an (section {faillites[0]})", faillites[1])
        )
    return [
        Constat(
            libelle=libelle,
            valeur=valeur,
            unite="taux",
            etat="calcule",
            source=sectorielle.SOURCE,
            jour=lu_le,
        )
        for libelle, valeur in constats
    ]


def _ou_a_confirmer(quoi: str, lire: Callable[[], list[Constat]]) -> list[Constat]:
    """Une source en panne n'empêche pas le rapport : elle y est dite."""
    try:
        return lire()
    except ErreurSource as erreur:
        return [
            Constat(
                libelle=quoi,
                valeur=None,
                unite="texte",
                etat="a_confirmer",
                source=f"non lu : {erreur}",
            )
        ]


def etudier_canada(client: ClientExterne, nom: str, scian: str | None, lu_le: date) -> Intelligence:
    """Sources publiques canadiennes. Ni pairs ni situation légale : voir `sources-canada.md`."""

    def constat(libelle: str, valeur: float, unite: Unite, source: str) -> Constat:
        return Constat(
            libelle=libelle, valeur=valeur, unite=unite, etat="calcule", source=source, jour=lu_le
        )

    def federaux() -> list[Constat]:
        c = contrats.lire_contrats(client, nom, date(lu_le.year - 3, lu_le.month, 1))
        limite = "" if c.complet else " (au moins)"
        titre = f"Contrats fédéraux trouvés à ce nom en 3 ans{limite}"
        return [
            constat(titre, c.nombre, "nombre", contrats.SOURCE),
            *(
                [constat("Leur montant total", c.total, "euros", contrats.SOURCE)]
                if c.nombre
                else []
            ),
        ]

    def secteur() -> list[Constat]:
        if scian is None:
            return []
        serie = canadienne.activite(client, scian)
        if (evolution := serie.evolution_annuelle) is None:
            return []
        titre = f"{serie.libelle} sur un an (code {serie.code}, {serie.dernier_mois})"
        return [constat(titre, evolution, "taux", canadienne.SOURCE)]

    def directeur() -> list[Constat]:
        jour, valeur = canadienne.taux_directeur(client)
        return [constat(f"Taux directeur au {jour}", valeur, "taux", canadienne.SOURCE_TAUX)]

    manque = (
        ("Procédures d'insolvabilité", "non regardé : registre fédéral payant"),
        ("Contrats provinciaux et municipaux", "non regardé : aucune source branchée"),
        ("Offres d'emploi", "non regardé : l'employeur n'est pas nommé dans les données"),
        ("Actualité", "non regardé : aucune source retenue"),
    )
    return Intelligence(
        situation=(),
        marche_local=(),
        signaux=(
            *_ou_a_confirmer("Contrats fédéraux", federaux),
            *(
                Constat(libelle=q, valeur=None, unite="texte", etat="a_confirmer", source=s)
                for q, s in manque
            ),
        ),
        conjoncture=(
            *_ou_a_confirmer("Activité du secteur", secteur),
            *_ou_a_confirmer("Taux directeur", directeur),
        ),
        pairs=None,
    )


def signaux_non_couverts() -> list[Constat]:
    """Dit ce qui n'a pas été regardé : une absence de source n'est pas une absence de signal."""
    return [
        Constat(
            libelle=libelle,
            valeur=None,
            unite="texte",
            etat="a_confirmer",
            source=source,
        )
        for libelle, source in (
            ("Offres d'emploi", "non regardé : un compte France Travail est nécessaire"),
            ("Actualité", "non regardé : aucune source retenue"),
        )
    ]


def conjoncture(finance: AnalyseFinanciere, pairs: Pairs | None, lu_le: date) -> list[Constat]:
    constats = []
    if pairs and pairs.croissance_mediane is not None:
        constats.append(
            Constat(
                libelle="Croissance médiane des pairs sur leur dernier exercice",
                valeur=pairs.croissance_mediane,
                unite="taux",
                etat="calcule",
                source=pairs.source,
                jour=lu_le,
            )
        )
    if finance.croissance_annuelle is not None:
        constats.append(
            Constat(
                libelle="Croissance annuelle moyenne de la cible",
                valeur=finance.croissance_annuelle,
                unite="taux",
                etat="calcule",
                source=finance.source,
                jour=finance.dernier.cloture,
            )
        )
    return constats


def etudier(
    client: ClientExterne, fiche: Fiche, finance: AnalyseFinanciere, lu_le: date, minimum: int
) -> Intelligence:
    if fiche.code_naf is None:
        raise ErreurSource(f"Aucun code d'activité pour {fiche.siren}")
    pairs = comparer_aux_pairs(client, fiche.code_naf, fiche.siren, finance, lu_le, minimum)
    local = (
        marche_local(client, fiche.code_naf, fiche.departement, lu_le) if fiche.departement else []
    )
    naf, siren = fiche.code_naf, fiche.siren
    signaux = _ou_a_confirmer("Marchés publics", lambda: marches_gagnes(client, siren, lu_le))
    secteur = _ou_a_confirmer(
        "Conjoncture du secteur", lambda: conjoncture_du_secteur(client, naf, lu_le)
    )
    return Intelligence(
        situation=tuple(situation_legale(client, fiche, lu_le)),
        marche_local=tuple(local),
        signaux=(*signaux, *signaux_non_couverts()),
        conjoncture=(*conjoncture(finance, pairs, lu_le), *secteur),
        pairs=pairs,
    )
