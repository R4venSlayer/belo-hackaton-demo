-- Excepción acotada al libro de Valeria para repetir la demo (§10).
BEGIN;
CREATE OR REPLACE FUNCTION mandale.reiniciar_demo() RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, mandale, pg_temp AS $$
DECLARE
    valeria uuid;
    creadas uuid[];
BEGIN
    SELECT id INTO STRICT valeria FROM mandale.usuario
        WHERE email = 'valeria@demo.mandale.test' FOR UPDATE;
    LOCK TABLE mandale.operacion, mandale.cuenta, mandale.asiento IN ACCESS EXCLUSIVE MODE;
    -- El generador asigna a cada operación de semilla la clave gen-<su propio UUID>.
    SELECT array_agg(id) INTO creadas FROM mandale.operacion
        WHERE usuario_id = valeria AND clave_idempotencia <> 'gen-' || id::text;
    IF creadas IS NULL THEN RETURN; END IF;

    DELETE FROM mandale.notificacion WHERE usuario_id = valeria AND tipo = 'envio_entregado'
        AND payload->>'operacion_id' IN (SELECT unnest(creadas)::text);
    DELETE FROM mandale.evaluacion_riesgo WHERE operacion_id = ANY(creadas);
    DELETE FROM mandale.reporte_fraude WHERE operacion_id = ANY(creadas);
    ALTER TABLE mandale.asiento DISABLE TRIGGER tr_asiento_inmutable;
    DELETE FROM mandale.asiento WHERE operacion_id = ANY(creadas);
    ALTER TABLE mandale.asiento ENABLE TRIGGER tr_asiento_inmutable;
    DELETE FROM mandale.operacion WHERE id = ANY(creadas);
    UPDATE mandale.cuenta c SET saldo = COALESCE(
        (SELECT sum(a.monto) FROM mandale.asiento a WHERE a.cuenta_id = c.id), 0),
        version = version + 1 WHERE c.usuario_id = valeria;
END;
$$;
REVOKE ALL ON FUNCTION mandale.reiniciar_demo() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION mandale.reiniciar_demo() TO mandale_app;
COMMIT;
