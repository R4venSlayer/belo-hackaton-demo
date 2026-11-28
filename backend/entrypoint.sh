#!/bin/sh
set -e
# Esperar a PostgreSQL (docker compose ya espera el healthcheck, esto es respaldo)
until python -c "import psycopg, os; psycopg.connect(os.environ['DATABASE_URL']).close()" 2>/dev/null; do
  echo "Esperando a PostgreSQL..."; sleep 2
done

# Esquema "mandale" (idempotente). Lo crea el Hito 1 de db/PLAN.md; mientras no exista, se omite.
if [ -f db/herramientas/crear_bd.py ]; then
  python db/herramientas/crear_bd.py
else
  echo "db/herramientas/crear_bd.py aún no existe; se omite el esquema mandale."
fi

python manage.py migrate --noinput          # tablas de Django en public
python manage.py cargar_semilla             # datos de demo (idempotente)
exec "$@"
