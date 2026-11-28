#!/bin/sh
# Lo ejecuta la imagen oficial de PostgreSQL solo al inicializar un volumen vacío.
# Crea el usuario con el que se conecta Django (POSTGRES_APP_USER) y le permite
# crear las tablas propias de Django en "public" (desde PostgreSQL 15 no viene por defecto).
# Los permisos sobre el esquema "mandale" los define db/sql/090_permisos.sql (Hito 9 de db/PLAN.md).
set -e

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v app_user="$POSTGRES_APP_USER" -v app_pw="$POSTGRES_APP_PASSWORD" -v db="$POSTGRES_DB" <<'EOSQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'app_user', :'app_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user')
\gexec
GRANT CONNECT ON DATABASE :"db" TO :"app_user";
GRANT USAGE, CREATE ON SCHEMA public TO :"app_user";
ALTER DATABASE :"db" SET timezone TO 'UTC';
EOSQL
