-- Roles y permisos (Hito 9). Las contraseñas no van aquí: las asigna crear_bd.py desde el entorno.
-- mandale_app lo crea infra/postgres/init/01_usuario_app.sh; aquí se tolera que ya exista.
BEGIN;
SET search_path = mandale, public;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mandale_app') THEN
        CREATE ROLE mandale_app NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mandale_lectura') THEN
        CREATE ROLE mandale_lectura NOLOGIN;
    END IF;
END;
$$;

-- Aplicación (Django): lee y escribe, pero nunca borra operaciones ni asientos.
GRANT USAGE ON SCHEMA mandale TO mandale_app;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA mandale TO mandale_app;
REVOKE DELETE ON ALL TABLES IN SCHEMA mandale FROM mandale_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA mandale TO mandale_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA mandale TO mandale_app;

-- Lectura (análisis, notebook): solo las vistas.
GRANT USAGE ON SCHEMA mandale TO mandale_lectura;
REVOKE ALL ON ALL TABLES IN SCHEMA mandale FROM mandale_lectura;
GRANT SELECT ON v_movimiento, v_resumen_mensual, v_gasto_por_categoria, v_por_destinatario,
                v_cobro_duplicado, v_tasa_vigente, v_saldo, v_perfil_envios
    TO mandale_lectura;
COMMIT;
