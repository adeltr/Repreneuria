#!/bin/bash
# sauvegarder.sh une-fois | chaque-jour
# Écrit /sauvegardes/<date>/ : les deux bases, les fichiers, et une empreinte de chacun.
set -euo pipefail
umask 077
: "${JOURS_GARDES:=30}"

une_fois() {
  local nom provisoire
  nom=$(date -u +%Y-%m-%dT%H%M%SZ)
  provisoire="/sauvegardes/.$nom"
  mkdir -p "$provisoire"
  for base in repreneuria identite; do
    pg_dump --format=custom --dbname="$base" --file="$provisoire/$base.dump"
  done
  tar -C /fichiers -czf "$provisoire/fichiers.tar.gz" --exclude=./cache .
  (cd "$provisoire" && sha256sum -- * > empreintes.sha256)
  # Le nom définitif n'apparaît qu'une fois tout écrit : jamais de sauvegarde à moitié faite.
  mv "$provisoire" "/sauvegardes/$nom"
  find /sauvegardes -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime "+$JOURS_GARDES" -exec rm -rf {} +
  echo "Sauvegarde $nom terminée"
}

case "${1:-}" in
  une-fois) une_fois ;;
  chaque-jour)
    while true; do
      une_fois || echo "ÉCHEC de la sauvegarde du $(date -u)" >&2
      sleep 86400 & wait $!
    done ;;
  *) echo "Usage : $0 une-fois | chaque-jour" >&2; exit 2 ;;
esac
