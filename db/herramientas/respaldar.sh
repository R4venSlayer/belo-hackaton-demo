#!/bin/sh
# Respaldo de la base con pg_dump en formato personalizado (restaurable con pg_restore).
# Uso desde infra/:  docker compose exec -T db sh < ../db/herramientas/respaldar.sh > respaldo.dump
#   o en un equipo con psql:  DATABASE_URL=... sh db/herramientas/respaldar.sh > respaldo.dump
set -e
if [ -n "$DATABASE_URL" ]; then
  exec pg_dump -Fc "$DATABASE_URL"
else
  exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"
fi
