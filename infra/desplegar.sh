#!/bin/sh
# Reconstruye la PWA con la pista de acceso de la demo y levanta web + app.
# La contraseña se lee de env/app.env en el momento del build: no va al repositorio.
# Uso: sh infra/desplegar.sh
set -eu
cd "$(dirname "$0")"

DEMO_PASSWORD=$(grep -E '^DEMO_PASSWORD=' env/app.env | cut -d= -f2- || true)
if [ -z "$DEMO_PASSWORD" ]; then
  echo "Falta DEMO_PASSWORD en infra/env/app.env" >&2
  exit 1
fi

# UUID fijo del dispositivo de demo; su hash está sembrado como confiable.
DEMO_DEVICE_ID="${DEMO_DEVICE_ID:-f47ac10b-58cc-4372-a567-0e02b2c3d479}"

VITE_DEMO_PASSWORD="$DEMO_PASSWORD" \
VITE_DISPOSITIVO_DEMO="$DEMO_DEVICE_ID" \
  docker compose -f docker-compose.yml -f compose.local.yml build web
docker compose -f docker-compose.yml -f compose.local.yml up -d web app

echo "Listo. PWA local: http://localhost:8090"
