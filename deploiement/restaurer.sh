#!/bin/bash
# restaurer.sh <sauvegarde> : restaure sur un serveur neuf, bases vides. Refuse d'écraser.
# Se lance dans le conteneur `sauvegarde`, avec /fichiers ouvert en écriture.
set -euo pipefail
source_="/sauvegardes/${1:?Nom de la sauvegarde attendu}"
(cd "$source_" && sha256sum --check --quiet empreintes.sha256)
tables=$(psql -d repreneuria -Atc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
if [ "$tables" != 0 ]; then
  echo "La base contient déjà $tables tables : restaurer sur une base vide" >&2
  exit 1
fi
# Les rôles n'appartiennent pas à une base : pg_dump ne les contient pas.
for role in repreneuria_entreprise repreneuria_acces; do
  psql -v ON_ERROR_STOP=1 -d repreneuria -qc \
    "DO \$\$ BEGIN CREATE ROLE $role NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END \$\$"
done
pg_restore --exit-on-error --no-owner --dbname=repreneuria "$source_/repreneuria.dump"
pg_restore --exit-on-error --no-owner --role=identite --dbname=identite "$source_/identite.dump"
tar -C /fichiers -xzf "$source_/fichiers.tar.gz"
echo "Restauration de $1 terminée"
