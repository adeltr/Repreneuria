"""Ontologie de l'organisation (couche C4), la même pour toutes les entreprises.

Chaque table porte `entreprise_id`, et chaque clé étrangère est composée avec lui : la base
elle-même refuse un lien entre deux entreprises.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any, ClassVar, get_args
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from repreneuria.coeur.bdd import Base
from repreneuria.coeur.organisation import valeurs as v


def _parmi(colonne: str, litteral: object) -> CheckConstraint:
    liste = ", ".join(f"'{x}'" for x in get_args(litteral))
    return CheckConstraint(f"{colonne} IN ({liste})", name=f"{colonne}_connu")


def _entre(colonne: str, bas: float, haut: float) -> CheckConstraint:
    return CheckConstraint(f"{colonne} BETWEEN {bas} AND {haut}", name=f"{colonne}_borne")


def _positif(*colonnes: str) -> list[CheckConstraint]:
    return [CheckConstraint(f"{c} >= 0", name=f"{c}_positif") for c in colonnes]


class Organisation(Base):
    """Un repreneur ou un fonds : le client de l'outil."""

    __tablename__ = "organisation"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nom: Mapped[str] = mapped_column(unique=True)
    # Vide : pas de limite. Contrôlées avant chaque exécution d'agent.
    executions_mois_max: Mapped[int | None]
    budget_modeles_mois_eur: Mapped[float | None]


class Entreprise(Base):
    """Une cible ou une société rachetée. Sans organisation : visible en ligne de commande seule."""

    __tablename__ = "entreprise"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organisation_id: Mapped[UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    nom: Mapped[str]
    siren: Mapped[str | None]
    code_naf: Mapped[str | None]
    secteur: Mapped[str]
    effectif: Mapped[int | None]
    marche: Mapped[str] = mapped_column(default="france", server_default="france")


class DansEntreprise:
    """Ligne cloisonnée. `LIENS` associe une colonne à la table qu'elle désigne."""

    LIENS: ClassVar[dict[str, str]] = {}
    REGLES: ClassVar[list[Any]] = []
    if TYPE_CHECKING:
        __tablename__: Any

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    entreprise_id: Mapped[UUID] = mapped_column(
        ForeignKey("entreprise.id", ondelete="CASCADE"), index=True
    )
    cree_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...]:
        table = cls.__tablename__
        liens = [
            ForeignKeyConstraint(
                ["entreprise_id", colonne],
                [f"{cible}.entreprise_id", f"{cible}.id"],
                name=f"fk_{table}_{colonne}",
            )
            for colonne, cible in cls.LIENS.items()
        ]
        unique = UniqueConstraint("entreprise_id", "id", name=f"uq_{table}_entreprise_id")
        return (unique, *liens, *cls.REGLES)


class Fait(DansEntreprise):
    """Fait de l'ontologie : il porte toujours sa provenance."""

    source: Mapped[str]
    confiance: Mapped[float]
    statut: Mapped[v.Statut] = mapped_column(default="propose")
    modifie_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.clock_timestamp(),
        onupdate=func.clock_timestamp(),
    )

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...]:
        return (
            *super().__table_args__,
            _entre("confiance", 0, 1),
            _parmi("statut", v.Statut),
            CheckConstraint(f"source ~ '{v.MOTIF_SOURCE}'", name="source_connue"),
        )


class Unite(Fait, Base):
    __tablename__ = "unite"
    LIENS: ClassVar[dict[str, str]] = {"parent_id": "unite"}

    nom: Mapped[str]
    niveau: Mapped[int | None]
    parent_id: Mapped[UUID | None]


class Role(Fait, Base):
    __tablename__ = "role"
    LIENS: ClassVar[dict[str, str]] = {"unite_id": "unite", "superieur_id": "role"}
    REGLES: ClassVar[list[Any]] = [
        CheckConstraint("effectif > 0", name="effectif_positif"),
        *_positif("cout_charge_moyen_an"),
    ]

    intitule: Mapped[str]
    mission: Mapped[str | None]
    code_rome: Mapped[str | None]
    code_onet: Mapped[str | None]
    effectif: Mapped[float]  # équivalents temps plein, personnes clés comprises
    cout_charge_moyen_an: Mapped[float | None]
    heures_an: Mapped[float | None]
    unite_id: Mapped[UUID | None]
    superieur_id: Mapped[UUID | None]


class Personne(Fait, Base):
    """Direction et personnes clés seulement. Jamais de nom réel : le format l'interdit."""

    __tablename__ = "personne"
    LIENS: ClassVar[dict[str, str]] = {"role_id": "role"}
    REGLES: ClassVar[list[Any]] = [
        CheckConstraint("pseudonyme ~ '^P-[0-9]+$'", name="pseudonyme_format"),
        UniqueConstraint("entreprise_id", "pseudonyme", name="uq_personne_pseudonyme"),
        *_positif("cout_charge_an"),
    ]

    pseudonyme: Mapped[str]
    cout_charge_an: Mapped[float | None]
    heures_an: Mapped[float | None]
    est_personne_cle: Mapped[bool] = mapped_column(default=False)
    role_id: Mapped[UUID]


class Moat(Fait, Base):
    __tablename__ = "moat"
    REGLES: ClassVar[list[Any]] = [_entre("note", 0, 3)]

    type: Mapped[str]
    note: Mapped[int]
    justification: Mapped[str]


class Capacite(Fait, Base):
    __tablename__ = "capacite"
    LIENS: ClassVar[dict[str, str]] = {"parent_id": "capacite", "moat_id": "moat"}
    REGLES: ClassVar[list[Any]] = [_entre("niveau", 1, 3), _parmi("classe", v.ClasseCapacite)]

    nom: Mapped[str]
    niveau: Mapped[int]
    classe: Mapped[v.ClasseCapacite | None]
    # {dimension: note de 1 à 5}, contrôlé par `valeurs.Maturite`
    maturite_actuelle: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    maturite_cible: Mapped[dict[str, int] | None] = mapped_column(JSONB)
    parent_id: Mapped[UUID | None]
    moat_id: Mapped[UUID | None]


class Processus(Fait, Base):
    __tablename__ = "processus"
    LIENS: ClassVar[dict[str, str]] = {"capacite_id": "capacite"}

    nom: Mapped[str]
    code_apqc: Mapped[str | None]
    est_ecrit: Mapped[bool | None]
    capacite_id: Mapped[UUID | None]


class Compte(Fait, Base):
    __tablename__ = "compte"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "numero_pcg", "exercice", name="uq_compte_exercice"),
        CheckConstraint("numero_pcg ~ '^[1-8][0-9]*$'", name="numero_pcg_format"),
    ]

    numero_pcg: Mapped[str]
    libelle: Mapped[str]
    montant: Mapped[float]
    exercice: Mapped[int]


class Tache(Fait, Base):
    __tablename__ = "tache"
    LIENS: ClassVar[dict[str, str]] = {
        "processus_id": "processus",
        "role_id": "role",
        "compte_id": "compte",
    }
    REGLES: ClassVar[list[Any]] = [
        _parmi("entrees", v.Entrees),
        _parmi("regles", v.Regles),
        _parmi("nature", v.Nature),
        _parmi("tolerance_erreur", v.ToleranceErreur),
        _parmi("donnees_disponibles", v.DonneesDisponibles),
        _parmi("voie_capture", v.VoieCapture),
        _entre("risque", 0, 1),
        CheckConstraint("effort_jours > 0", name="effort_jours_positif"),
        *_positif(
            "frequence_an",
            "duree_min",
            "cout_externe_an",
            "cout_modele_execution",
            "supervision_min_execution",
            "cout_outils_an",
        ),
    ]

    libelle: Mapped[str]
    frequence_an: Mapped[float | None]
    duree_min: Mapped[float | None]
    entrees: Mapped[v.Entrees | None]
    regles: Mapped[v.Regles | None]
    nature: Mapped[v.Nature | None]
    tolerance_erreur: Mapped[v.ToleranceErreur | None]
    donnees_disponibles: Mapped[v.DonneesDisponibles | None]
    processus_id: Mapped[UUID | None]
    role_id: Mapped[UUID | None]
    compte_id: Mapped[UUID | None]
    # Valorisation (docs/references/modele-de-valeur.md)
    cout_externe_an: Mapped[float | None]  # tâche achetée à l'extérieur
    notes_automatisabilite: Mapped[dict[str, float] | None] = mapped_column(JSONB)
    voie_capture: Mapped[v.VoieCapture] = mapped_column(default="confort")
    capture_confirmee: Mapped[bool] = mapped_column(default=False)
    cout_modele_execution: Mapped[float | None]
    supervision_min_execution: Mapped[float] = mapped_column(default=0)
    cout_outils_an: Mapped[float] = mapped_column(default=0)
    risque: Mapped[float | None]
    effort_jours: Mapped[float | None]


class Affectation(Fait, Base):
    """Part du temps consacrée à une tâche, par un rôle (et un effectif) ou par une personne."""

    __tablename__ = "affectation"
    LIENS: ClassVar[dict[str, str]] = {
        "tache_id": "tache",
        "role_id": "role",
        "personne_id": "personne",
    }
    REGLES: ClassVar[list[Any]] = [
        CheckConstraint("part_temps > 0 AND part_temps <= 1", name="part_temps_borne"),
        CheckConstraint("num_nonnulls(role_id, personne_id) = 1", name="role_ou_personne"),
        CheckConstraint("(role_id IS NULL) = (effectif_concerne IS NULL)", name="effectif_si_role"),
        CheckConstraint("effectif_concerne > 0", name="effectif_concerne_positif"),
    ]

    part_temps: Mapped[float]
    effectif_concerne: Mapped[float | None]
    tache_id: Mapped[UUID]
    role_id: Mapped[UUID | None]
    personne_id: Mapped[UUID | None]


class Outil(Fait, Base):
    __tablename__ = "outil"

    nom: Mapped[str]
    type: Mapped[str | None]
    a_une_api: Mapped[bool | None]


class JeuDeDonnees(Fait, Base):
    __tablename__ = "jeu_de_donnees"
    LIENS: ClassVar[dict[str, str]] = {"outil_id": "outil"}

    nom: Mapped[str]
    profondeur_annees: Mapped[float | None]
    structure: Mapped[str | None]
    fraicheur: Mapped[str | None]
    droits: Mapped[str | None]
    outil_id: Mapped[UUID | None]


class Indicateur(Fait, Base):
    """Mesure de terrain ; `code_metrique` la relie aux couches C3 et C2 du moteur."""

    __tablename__ = "indicateur"
    LIENS: ClassVar[dict[str, str]] = {"capacite_id": "capacite", "processus_id": "processus"}

    nom: Mapped[str]
    unite: Mapped[str]
    valeur: Mapped[float]
    periode: Mapped[str]
    code_metrique: Mapped[str | None]
    capacite_id: Mapped[UUID | None]
    processus_id: Mapped[UUID | None]


class MetriqueEntree(Fait, Base):
    """Entrée du gabarit de secteur : chiffre des comptes ou hypothèse de l'analyste."""

    __tablename__ = "metrique_entree"
    REGLES: ClassVar[list[Any]] = [
        UniqueConstraint("entreprise_id", "code", name="uq_metrique_entree_code")
    ]

    code: Mapped[str]
    valeur: Mapped[float]


class Decision(Fait, Base):
    __tablename__ = "decision"

    libelle: Mapped[str]


class DecisionRole(Fait, Base):
    """Droit de décision RAPID d'un rôle."""

    __tablename__ = "decision_role"
    LIENS: ClassVar[dict[str, str]] = {"decision_id": "decision", "role_id": "role"}
    REGLES: ClassVar[list[Any]] = [_parmi("lettre", v.LettreRapid)]

    decision_id: Mapped[UUID]
    role_id: Mapped[UUID]
    lettre: Mapped[v.LettreRapid]


class TacheOutil(Fait, Base):
    __tablename__ = "tache_outil"
    LIENS: ClassVar[dict[str, str]] = {"tache_id": "tache", "outil_id": "outil"}

    tache_id: Mapped[UUID]
    outil_id: Mapped[UUID]


class TacheJeuDeDonnees(Fait, Base):
    __tablename__ = "tache_jeu_de_donnees"
    LIENS: ClassVar[dict[str, str]] = {
        "tache_id": "tache",
        "jeu_de_donnees_id": "jeu_de_donnees",
    }

    tache_id: Mapped[UUID]
    jeu_de_donnees_id: Mapped[UUID]


class JournalValidation(DansEntreprise, Base):
    """Qui a décidé quoi, et quand. On y ajoute, on n'y modifie rien."""

    __tablename__ = "journal_validation"

    entite: Mapped[str]
    fait_id: Mapped[UUID]
    action: Mapped[str]
    auteur: Mapped[str]
    detail: Mapped[str | None]


# Dans l'ordre des dépendances : une table ne désigne que des tables qui la précèdent.
ENTITES: tuple[type[Fait], ...] = (
    Unite,
    Role,
    Personne,
    Moat,
    Capacite,
    Processus,
    Compte,
    Tache,
    Affectation,
    Outil,
    JeuDeDonnees,
    Indicateur,
    MetriqueEntree,
    Decision,
    DecisionRole,
    TacheOutil,
    TacheJeuDeDonnees,
)
