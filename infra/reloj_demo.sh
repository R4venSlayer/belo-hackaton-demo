#!/usr/bin/env sh
# Reloj de la demo (docs/PLAN_CREDITO_E_INVERSIONES.md §9 y §13). Solo para la demo con datos simulados.
#
#   ./reloj_demo.sh 2026-12-18T19:00:00-03:00   # la app y el scheduler creen que es esa hora y cierran los días que faltan
#   ./reloj_demo.sh real                         # vuelve al reloj real
#
# Corre desde infra/. Reinicia app y scheduler con RELOJ_DEMO y luego cierra cada día desde hoy (real) hasta la
# fecha nueva, en orden: débitos automáticos, mora, valor cuota, órdenes y recordatorios. Es un comando del
# equipo, no un endpoint (docs/DECISIONES.md D2). Para volver a la semilla: db/herramientas/reiniciar_demo.sh.
set -eu
cd "$(dirname "$0")"

if [ "${1:-}" = "" ]; then
    echo "Uso: $0 AAAA-MM-DDTHH:MM:SS-03:00 | real" >&2
    exit 1
fi

if [ "$1" = "real" ]; then
    RELOJ_DEMO="" docker compose up -d app scheduler
    echo "Reloj real."
    exit 0
fi

DESTINO="$1"
DESDE="$(date -u +%Y-%m-%d)"
HASTA="$(printf '%s' "$DESTINO" | cut -c1-10)"

# Cierra cada dia desde hoy (real) hasta la fecha nueva, a las 23:00 de Buenos Aires. Es idempotente: repetir un
# dia no duplica nada. El valor cuota de un dia ya cargado no se muestra antes de las 18:00 del reloj.
if [ "$(printf '%s\n%s\n' "$DESDE" "$HASTA" | sort | head -n 1)" = "$DESDE" ]; then   # HASTA >= DESDE
    docker compose run --rm -T -e RELOJ_DEMO= app python manage.py cerrar_dia --fecha "$DESDE" --hasta "$HASTA"
fi
RELOJ_DEMO="$DESTINO" docker compose up -d app scheduler
echo "La app cree que es $DESTINO."
