"""Correspondance entre les colonnes d'un export et les champs attendus."""

from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import Field, model_validator

from repreneuria.coeur.domaine.modeles import Modele, TexteNonVide

TypeChamp = Literal["texte", "nombre", "date"]
TypeExport = Literal[
    "comptes",
    "paie",
    "clients",
    "fournisseurs",
    "articles",
    "commandes",
    "factures",
    "stocks",
    "devis",
]


class SchemaExport(Modele):
    obligatoires: dict[str, TypeChamp]
    facultatifs: dict[str, TypeChamp] = Field(default_factory=dict)
    cle: tuple[str, ...] = ()

    @property
    def champs(self) -> dict[str, TypeChamp]:
        return self.obligatoires | self.facultatifs


# Aucun champ ne désigne une personne : un tiers ou un salarié n'y figure que par un code.
SCHEMAS: Mapping[TypeExport, SchemaExport] = {
    "comptes": SchemaExport(
        obligatoires={
            "exercice": "nombre",
            "numero_pcg": "texte",
            "libelle": "texte",
            "montant": "nombre",
        },
        cle=("exercice", "numero_pcg"),
    ),
    "paie": SchemaExport(
        obligatoires={"role": "texte", "effectif": "nombre", "cout_charge": "nombre"},
        facultatifs={"heures": "nombre"},
        cle=("role",),
    ),
    "clients": SchemaExport(
        obligatoires={"code": "texte"},
        facultatifs={"cree_le": "date", "segment": "texte", "commercial": "texte"},
        cle=("code",),
    ),
    "fournisseurs": SchemaExport(
        obligatoires={"code": "texte"}, facultatifs={"cree_le": "date"}, cle=("code",)
    ),
    "articles": SchemaExport(
        obligatoires={"code": "texte"},
        facultatifs={"famille": "texte", "prix_vente": "nombre", "prix_achat": "nombre"},
        cle=("code",),
    ),
    "commandes": SchemaExport(
        obligatoires={"numero": "texte", "client": "texte", "date": "date", "montant": "nombre"},
        facultatifs={"canal": "texte"},
        cle=("numero",),
    ),
    "factures": SchemaExport(
        obligatoires={"numero": "texte", "client": "texte", "date": "date", "montant": "nombre"},
        facultatifs={"echeance": "date", "reglee_le": "date"},
        cle=("numero",),
    ),
    "stocks": SchemaExport(
        obligatoires={"article": "texte", "quantite": "nombre", "valeur": "nombre"},
        cle=("article",),
    ),
    "devis": SchemaExport(
        obligatoires={"numero": "texte", "client": "texte", "date": "date", "montant": "nombre"},
        facultatifs={"demande_le": "date", "etat": "texte"},
        cle=("numero",),
    ),
}


class Export(Modele):
    fichier: TexteNonVide
    type: TypeExport
    colonnes: dict[str, TexteNonVide]

    @model_validator(mode="after")
    def _champs_connus(self) -> Self:
        schema = SCHEMAS[self.type]
        if inconnus := set(self.colonnes) - set(schema.champs):
            raise ValueError(f"{self.fichier} : champs inconnus {sorted(inconnus)}")
        if manquants := set(schema.obligatoires) - set(self.colonnes):
            raise ValueError(f"{self.fichier} : champs manquants {sorted(manquants)}")
        if Path(self.fichier).name != self.fichier:
            raise ValueError(f"{self.fichier} : le fichier doit être dans le dossier des exports")
        return self


class Correspondance(Modele):
    exports: tuple[Export, ...] = Field(min_length=1)


def lire_correspondance(chemin: Path) -> Correspondance:
    return Correspondance.model_validate(yaml.safe_load(chemin.read_text("utf-8")))
