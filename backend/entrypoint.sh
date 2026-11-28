#!/bin/sh
set -e
# Esperar a PostgreSQL (docker compose ya espera el healthcheck, esto es respaldo)
until python -c "import psycopg, os; psycopg.connect(os.environ['DATABASE_URL']).close()" 2>/dev/null; do
  echo "Esperando a PostgreSQL..."; sleep 2
done

# 1. Tablas de Django en public (auth_user, lista negra de JWT). Va primero porque
#    el esquema mandale referencia public.auth_user (db/PLAN.md, Hito 10).
python manage.py migrate --noinput

# 2. Esquema "mandale" (idempotente). Lo crea el Hito 1 de db/PLAN.md; mientras no exista, se omite.
if [ -f db/herramientas/crear_bd.py ]; then
  python db/herramientas/crear_bd.py
else
  echo "db/herramientas/crear_bd.py aún no existe; se omite el esquema mandale."
fi

# 3. Datos de demo + usuario de Django de Valeria con DEMO_PASSWORD (idempotente)
python manage.py cargar_semilla
exec "$@"
