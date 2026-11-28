#!/bin/sh
set -e
# Esperar a PostgreSQL (docker compose ya espera el healthcheck, esto es respaldo).
# DATABASE_URL es la de mandale_app (la que usa Django).
until python -c "import psycopg, os; psycopg.connect(os.environ['DATABASE_URL']).close()" 2>/dev/null; do
  echo "Esperando a PostgreSQL..."; sleep 2
done

# 1. Tablas de Django en public (auth_user, lista negra de JWT). Va primero porque
#    el esquema mandale referencia public.auth_user (db/PLAN.md, Hito 10).
python manage.py migrate --noinput

# 2. Esquema "mandale" (idempotente), como administrador (DATABASE_ADMIN_URL)
python db/herramientas/crear_bd.py

# 3. Datos de demo (cargar_csv.py, también como administrador). Pendiente: usuario de Django de
#    Valeria con DEMO_PASSWORD (backend/PENDIENTES.md)
python manage.py cargar_semilla

# Gunicorn no necesita la URL de administrador ni las contraseñas de los roles
# (docs/DECISIONES.md S1). "docker compose exec app ..." sigue recibiéndolas para los scripts.
unset DATABASE_ADMIN_URL POSTGRES_APP_PASSWORD POSTGRES_LECTURA_PASSWORD
exec "$@"
