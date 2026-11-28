-- 000_base.sql: esquema "mandale" del negocio.
-- La zona horaria de la base (ALTER DATABASE <POSTGRES_DB> SET timezone TO 'UTC') la fija
-- herramientas/crear_bd.py, porque PostgreSQL no acepta "ALTER DATABASE CURRENT" (ver PENDIENTES.md).
-- gen_random_uuid() viene incluida en PostgreSQL 13+: no hace falta ninguna extensión.
BEGIN;
CREATE SCHEMA IF NOT EXISTS mandale;
COMMIT;
