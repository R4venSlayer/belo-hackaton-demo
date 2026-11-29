#!/bin/sh
# Reinicio de la demo restaurando un respaldo de referencia (docs/DECISIONES.md D2).
# No hay endpoint para reiniciar: es una tarea de administración en el servidor.
#
# Uso (desde la raíz del repositorio, con el docker compose corriendo):
#   sh db/herramientas/reiniciar_demo.sh --guardar   # una vez, con la base recién cargada:
#                                                    # toma respaldos/semilla.dump
#   sh db/herramientas/reiniciar_demo.sh             # restaura respaldos/semilla.dump
#   sh db/herramientas/reiniciar_demo.sh <archivo>   # restaura otro respaldo (pg_dump -Fc)
#
# Al restaurar:
#   1. detiene app y bot (nadie escribe durante la restauración);
#   2. restaura como el administrador de PostgreSQL (pg_restore --clean --if-exists) en una sola
#      transacción: si algo falla, la base queda como estaba;
#   3. arranca app y bot (migrate, crear_bd.py y cargar_semilla son repetibles y no cambian los datos);
#   4. imprime el resultado de verificar.py.
#
# pg_dump y pg_restore corren DENTRO del contenedor db con sus propias variables: ninguna contraseña
# pasa por este script. El respaldo incluye hashes de contraseñas: respaldos/ y *.dump no se suben.
set -eu

RAIZ=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
COMPOSE="docker compose -f $RAIZ/infra/docker-compose.yml"
REFERENCIA="$RAIZ/respaldos/semilla.dump"

if [ "${1:-}" = "--guardar" ]; then
    mkdir -p "$RAIZ/respaldos"
    TEMPORAL="$REFERENCIA.parcial"
    if $COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$TEMPORAL"; then
        mv "$TEMPORAL" "$REFERENCIA"
        echo "reiniciar_demo: respaldo de referencia guardado en $REFERENCIA"
    else
        rm -f "$TEMPORAL"
        echo "reiniciar_demo: ERROR, pg_dump falló; no se guardó el respaldo" >&2
        exit 1
    fi
    exit 0
fi

ARCHIVO=${1:-$REFERENCIA}
if [ ! -s "$ARCHIVO" ]; then
    echo "reiniciar_demo: no existe $ARCHIVO" >&2
    echo "  Tómalo con la base recién cargada: sh db/herramientas/reiniciar_demo.sh --guardar" >&2
    exit 1
fi

echo "reiniciar_demo: deteniendo app y bot"
$COMPOSE stop app 2>/dev/null || true
$COMPOSE stop bot 2>/dev/null || true

echo "reiniciar_demo: restaurando $ARCHIVO"
if ! $COMPOSE exec -T db sh -c \
        'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --single-transaction --exit-on-error' \
        < "$ARCHIVO"; then
    echo "reiniciar_demo: ERROR, la restauración falló; la base quedó como estaba" >&2
    $COMPOSE start app 2>/dev/null || true
    $COMPOSE start bot 2>/dev/null || true
    exit 1
fi

echo "reiniciar_demo: arrancando app"
$COMPOSE up -d --wait app
if docker image inspect infra-bot:latest >/dev/null 2>&1; then
    $COMPOSE up -d --wait bot
fi

$COMPOSE exec -T app python db/herramientas/verificar.py
