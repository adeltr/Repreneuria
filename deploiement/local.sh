#!/usr/bin/env bash
# Installe et ouvre l'application sur ce poste, avec un compte et l'entreprise simulée.
# Rejouable : les données et le mot de passe restent d'une fois sur l'autre.
set -euo pipefail
cd "$(dirname "$0")/.."

COURRIEL="${1:-}"
if [[ ! "$COURRIEL" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]]; then
  echo "Donner votre courriel : make local COURRIEL=vous@exemple.fr" >&2
  exit 1
fi
for outil in docker uv openssl; do
  command -v "$outil" >/dev/null || { echo "Il manque « $outil » sur ce poste" >&2; exit 1; }
done
docker info >/dev/null 2>&1 || { echo "Docker est installé mais pas démarré" >&2; exit 1; }

SECRETS=.env.local
if [ ! -f "$SECRETS" ]; then
  (
    umask 077
    for nom in MOT_DE_PASSE_WEB MOT_DE_PASSE_ADMIN_LOCAL OIDC_SECRET_LOCAL; do
      echo "$nom=$(openssl rand -hex 24)"
    done > "$SECRETS"
  )
fi
set -a; . "./$SECRETS"; set +a
PROPRIETAIRE="postgresql+pg8000://repreneuria:repreneuria@localhost:${PORT_BASE:-5432}/repreneuria"
ORGANISATION="Mon espace"

echo "1/4 Démarrage de la base et du service de connexion (long la première fois)"
docker compose --profile local up -d --wait
for _ in $(seq 60); do
  curl -fsS -o /dev/null http://localhost:8180/realms/repreneuria/.well-known/openid-configuration 2>/dev/null && pret=1 && break
  sleep 2
done
[ "${pret:-}" ] || { echo "Le service de connexion ne répond pas : docker compose logs identite" >&2; exit 1; }

echo "2/4 Préparation de la base"
uv sync --quiet
DATABASE_URL="$PROPRIETAIRE" uv run repreneuria echelle preparer-base
DATABASE_URL="$PROPRIETAIRE" uv run repreneuria echelle creer-organisation "$ORGANISATION" \
  --proprietaire "Propriétaire" --courriel "$COURRIEL" --si-absente

echo "3/4 Chargement de l'entreprise simulée"
DATABASE_URL="$PROPRIETAIRE" uv run repreneuria echelle exemple "$ORGANISATION"

echo "4/4 Compte de connexion"
kc() { docker compose --profile local exec -T identite /opt/keycloak/bin/kcadm.sh "$@"; }
kc config credentials --server http://localhost:8180 --realm master --user admin \
  --password "$MOT_DE_PASSE_ADMIN_LOCAL" >/dev/null 2>&1
if kc get users -r repreneuria -q "email=$COURRIEL" -q exact=true --fields id | grep -q '"id"'; then
  echo "Compte déjà créé. Mot de passe : celui que vous avez choisi"
else
  PROVISOIRE="$(openssl rand -hex 10)"
  kc create users -r repreneuria -s "username=$COURRIEL" -s "email=$COURRIEL" \
    -s emailVerified=true -s firstName=Propriétaire -s lastName=Local -s enabled=true >/dev/null 2>&1
  kc set-password -r repreneuria --username "$COURRIEL" --new-password "$PROVISOIRE" --temporary
  echo "Mot de passe provisoire, à changer à la première connexion : $PROVISOIRE"
fi

echo
echo "Ouvrir http://localhost:8000 et se connecter avec $COURRIEL (Ctrl+C pour arrêter)"
export DATABASE_URL="postgresql+pg8000://repreneuria_web:$MOT_DE_PASSE_WEB@localhost:${PORT_BASE:-5432}/repreneuria"
export ADRESSE_PUBLIQUE=http://localhost:8000 OIDC_EMETTEUR=http://localhost:8180/realms/repreneuria
export OIDC_CLIENT=repreneuria OIDC_SECRET="$OIDC_SECRET_LOCAL"
exec uv run repreneuria echelle servir
