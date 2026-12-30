#!/bin/bash
# Exécuté une seule fois, à la création du volume. Une base à part pour les comptes Keycloak.
set -euo pipefail
psql -v ON_ERROR_STOP=1 -v secret="$MOT_DE_PASSE_IDENTITE" -U "$POSTGRES_USER" <<'SQL'
CREATE ROLE identite LOGIN PASSWORD :'secret';
CREATE DATABASE identite OWNER identite;
REVOKE CONNECT ON DATABASE identite FROM PUBLIC;
REVOKE CONNECT ON DATABASE repreneuria FROM PUBLIC;
SQL
