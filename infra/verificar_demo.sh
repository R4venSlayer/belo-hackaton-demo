#!/bin/sh
# Salud del entorno de demo: contenedores, API local, URL pública, PWA y túnel.
# Uso: sh infra/verificar_demo.sh
set -u

RAIZ=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DEMO_URL=${DEMO_URL:-https://mandale.trebollabs.com}
LOCAL_API=${LOCAL_API:-http://localhost:8090/api/salud}
LOCAL_UI=${LOCAL_UI:-http://localhost:8095/}
fallos=0

ok()   { printf '  OK   %s\n' "$1"; }
mal()  { printf '  FALLA %s\n' "$1"; fallos=$((fallos + 1)); }
check() { if eval "$2" >/dev/null 2>&1; then ok "$1"; else mal "$1"; fi; }

printf '\nMándale · verificación del entorno\n'
printf '  público: %s\n\n' "$DEMO_URL"

printf 'Contenedores\n'
for c in infra-app-1 infra-db-1 infra-web-1 mandale-ui-test; do
    check "$c corriendo" "docker ps --format '{{.Names}}' | grep -qx '$c'"
done

printf '\nAPI y aplicación\n'
check "salud local" "curl -fsS --max-time 8 '$LOCAL_API' | grep -q '\"ok\":true'"
check "UI local 8095" "curl -fsS --max-time 8 -o /dev/null '$LOCAL_UI'"
check "salud pública" "curl -fsS --max-time 15 '$DEMO_URL/api/salud' | grep -q '\"ok\":true'"
check "UI pública" "curl -fsS --max-time 15 -o /dev/null '$DEMO_URL/'"

printf '\nPWA\n'
check "manifest con iconos" "curl -fsS --max-time 15 '$DEMO_URL/manifest.webmanifest' | grep -q 'iconos/512.png'"
check "share_target de Radar" "curl -fsS --max-time 15 '$DEMO_URL/manifest.webmanifest' | grep -q '\"action\":\"/radar\"'"
check "sw.js no-store" "curl -sI --max-time 15 '$DEMO_URL/sw.js' | grep -qi 'cache-control: no-store'"

printf '\nTúnel\n'
if command -v launchctl >/dev/null 2>&1; then
    check "LaunchAgent del túnel" "launchctl print gui/$(id -u)/com.trebol.mandale-tunnel 2>/dev/null | grep -q 'state = running'"
else
    printf '  --   launchctl no disponible; se omite\n'
fi

printf '\n'
if [ "$fallos" -eq 0 ]; then
    printf 'DEMO LISTA · %s\n\n' "$(date '+%H:%M:%S')"
    exit 0
fi
printf 'REVISAR · %s fallo(s)\n\n' "$fallos"
exit 1
