-- Esquema del negocio. Las tablas de Django quedan en "public".
BEGIN;
CREATE SCHEMA IF NOT EXISTS mandale;
SET search_path = mandale, public;
COMMIT;
