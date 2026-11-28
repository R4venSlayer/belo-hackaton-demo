#!/bin/sh
# Respaldo de la base con pg_dump en formato personalizado (-Fc), comprimido.
#
# Uso (desde la raíz del repositorio, con el docker compose corriendo):
#   sh db/herramientas/respaldar.sh            # deja el archivo en ./respaldos/
#   sh db/herramientas/respaldar.sh /ruta      # o en la carpeta indicada
#
# pg_dump corre DENTRO del contenedor db con sus propias variables (POSTGRES_USER, POSTGRES_DB):
# ninguna contraseña pasa por este script ni por la línea de comandos.
# El respaldo incluye el esquema mandale y las tablas de Django (con los hashes de contraseñas):
# guárdalo fuera del repositorio (respaldos/ y *.dump están en .gitignore).
#
# Restaurar (borra y reemplaza los objetos existentes):
#   docker compose -f infra/docker-compose.yml exec -T db \
#     sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < respaldos/<archivo>.dump
set -eu

RAIZ=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
DESTINO=${1:-"$RAIZ/respaldos"}
COMPOSE="docker compose -f $RAIZ/infra/docker-compose.yml"

mkdir -p "$DESTINO"
ARCHIVO="$DESTINO/mandale-$(date -u +%Y%m%dT%H%M%SZ).dump"
TEMPORAL="$ARCHIVO.parcial"

# Se escribe a un archivo temporal y se renombra solo si pg_dump terminó bien
if $COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$TEMPORAL"; then
    mv "$TEMPORAL" "$ARCHIVO"
    echo "respaldar: $ARCHIVO ($(wc -c < "$ARCHIVO" | tr -d ' ') bytes)"
else
    rm -f "$TEMPORAL"
    echo "respaldar: ERROR, pg_dump falló; no se dejó ningún archivo" >&2
    exit 1
fi
