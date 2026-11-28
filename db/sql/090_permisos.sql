-- 090_permisos.sql: roles y permisos (db/PLAN.md, Hito 9).
--
--   mandale_app       lo usa Django: SELECT, INSERT y UPDATE en las tablas del esquema, sin DELETE ni
--                     TRUNCATE en ninguna (en particular asiento y operacion), sin UPDATE en asiento
--                     (además del trigger asiento_inmutable) y EXECUTE en las funciones.
--   mandale_lectura   análisis o notebook: solo SELECT en las vistas v_*.
--
-- Las contraseñas NO van aquí: crear_bd.py las asigna desde POSTGRES_APP_PASSWORD y
-- POSTGRES_LECTURA_PASSWORD. Este script corre después de 070_vistas.sql, que recrea las vistas
-- (y con eso pierden sus permisos): por eso todo se vuelve a otorgar en cada ejecución.
BEGIN;
SET search_path = mandale, public;

-- Roles (si no existen). mandale_app normalmente ya existe: lo crea infra/postgres/init con LOGIN.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mandale_app') THEN
        CREATE ROLE mandale_app NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mandale_lectura') THEN
        CREATE ROLE mandale_lectura NOLOGIN;
    END IF;
END
$$;

-- Punto de partida limpio (idempotente): se quita todo y se otorga solo lo necesario
REVOKE ALL ON ALL TABLES    IN SCHEMA mandale FROM PUBLIC, mandale_app, mandale_lectura;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA mandale FROM PUBLIC, mandale_app, mandale_lectura;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA mandale FROM PUBLIC, mandale_app, mandale_lectura;
REVOKE ALL ON SCHEMA mandale FROM PUBLIC;

GRANT USAGE ON SCHEMA mandale TO mandale_app, mandale_lectura;

-- mandale_app ----------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA mandale TO mandale_app;   -- incluye las vistas (solo se leen)
REVOKE UPDATE ON asiento FROM mandale_app;                                      -- el libro mayor no se edita
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA mandale TO mandale_app;          -- ids autoincrementales
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA mandale TO mandale_app;

-- mandale_lectura: solo las vistas ------------------------------------------------
DO $$
DECLARE
    v RECORD;
BEGIN
    FOR v IN SELECT table_name FROM information_schema.views WHERE table_schema = 'mandale' LOOP
        EXECUTE format('GRANT SELECT ON mandale.%I TO mandale_lectura', v.table_name);
    END LOOP;
END
$$;

COMMIT;
