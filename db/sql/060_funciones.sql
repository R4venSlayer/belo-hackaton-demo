-- 060_funciones.sql: funciones PL/pgSQL y triggers (db/PLAN.md, Hito 4).
--
-- Errores que puede ver el backend (mensaje = código del contrato, docs/contratos_api.md §3):
--   saldo_insuficiente          el asiento dejaría la cuenta en negativo
--   asiento_inmutable           se intentó editar o borrar un asiento (corregir con un asiento inverso)
--   cuenta_inexistente          el asiento apunta a una cuenta que no existe
--   cuenta_ajena                el asiento mueve una cuenta de otro usuario
--   clave_repetida_otros_datos  fn_registrar_operacion con una clave ya usada para otra operación
BEGIN;
SET search_path = mandale, public;

-- ---------------------------------------------------------------------------
-- fn_aplicar_asiento: BEFORE INSERT en asiento.
-- Bloquea la fila de la cuenta (FOR UPDATE), calcula el saldo nuevo, rechaza si queda negativo,
-- guarda saldo_resultante y actualiza cuenta.saldo y cuenta.version. Por el bloqueo, dos asientos
-- simultáneos sobre la misma cuenta se aplican uno detrás del otro y no pueden dejarla en negativo.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_aplicar_asiento() RETURNS trigger
LANGUAGE plpgsql
SET search_path = mandale, public
AS $$
DECLARE
    v_saldo       NUMERIC(20,6);
    v_dueno       UUID;
    v_usuario_op  UUID;
    v_nuevo       NUMERIC(20,6);
BEGIN
    SELECT saldo, usuario_id INTO v_saldo, v_dueno
    FROM cuenta WHERE id = NEW.cuenta_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'cuenta_inexistente' USING ERRCODE = 'foreign_key_violation',
              DETAIL = format('cuenta_id=%s', NEW.cuenta_id);
    END IF;

    -- Si la operación no existe, la FK fk_asiento_operacion rechaza la fila después
    SELECT usuario_id INTO v_usuario_op FROM operacion WHERE id = NEW.operacion_id;
    IF FOUND AND v_usuario_op <> v_dueno THEN
        RAISE EXCEPTION 'cuenta_ajena' USING ERRCODE = 'check_violation',
              DETAIL = format('operacion_id=%s cuenta_id=%s', NEW.operacion_id, NEW.cuenta_id);
    END IF;

    v_nuevo := v_saldo + NEW.monto;
    IF v_nuevo < 0 THEN
        -- Sin montos en el detalle: los logs no deben registrar cifras
        RAISE EXCEPTION 'saldo_insuficiente' USING DETAIL = format('cuenta_id=%s', NEW.cuenta_id);
    END IF;

    NEW.saldo_resultante := v_nuevo;   -- ignora cualquier valor que haya enviado quien inserta
    UPDATE cuenta SET saldo = v_nuevo, version = version + 1 WHERE id = NEW.cuenta_id;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_asiento_aplicar ON asiento;
CREATE TRIGGER trg_asiento_aplicar
    BEFORE INSERT ON asiento
    FOR EACH ROW EXECUTE FUNCTION fn_aplicar_asiento();

-- ---------------------------------------------------------------------------
-- fn_asiento_inmutable: BEFORE UPDATE OR DELETE en asiento. Siempre rechaza.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_asiento_inmutable() RETURNS trigger
LANGUAGE plpgsql
SET search_path = mandale, public
AS $$
BEGIN
    RAISE EXCEPTION 'asiento_inmutable'
        USING HINT = 'Las correcciones se hacen con un asiento inverso.';
END;
$$;

DROP TRIGGER IF EXISTS trg_asiento_inmutable ON asiento;
CREATE TRIGGER trg_asiento_inmutable
    BEFORE UPDATE OR DELETE ON asiento
    FOR EACH ROW EXECUTE FUNCTION fn_asiento_inmutable();

-- ---------------------------------------------------------------------------
-- fn_actualizado_en: BEFORE UPDATE en usuario, cuenta, destinatario, operacion y preferencia.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_actualizado_en() RETURNS trigger
LANGUAGE plpgsql
SET search_path = mandale, public
AS $$
BEGIN
    NEW.actualizado_en := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_usuario_actualizado_en ON usuario;
CREATE TRIGGER trg_usuario_actualizado_en
    BEFORE UPDATE ON usuario FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_cuenta_actualizado_en ON cuenta;
CREATE TRIGGER trg_cuenta_actualizado_en
    BEFORE UPDATE ON cuenta FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_destinatario_actualizado_en ON destinatario;
CREATE TRIGGER trg_destinatario_actualizado_en
    BEFORE UPDATE ON destinatario FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_operacion_actualizado_en ON operacion;
CREATE TRIGGER trg_operacion_actualizado_en
    BEFORE UPDATE ON operacion FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_preferencia_actualizado_en ON preferencia;
CREATE TRIGGER trg_preferencia_actualizado_en
    BEFORE UPDATE ON preferencia FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

-- Crédito e inversiones (055 y 057)
DROP TRIGGER IF EXISTS trg_perfil_financiero_actualizado_en ON perfil_financiero;
CREATE TRIGGER trg_perfil_financiero_actualizado_en
    BEFORE UPDATE ON perfil_financiero FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_credito_actualizado_en ON credito;
CREATE TRIGGER trg_credito_actualizado_en
    BEFORE UPDATE ON credito FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

DROP TRIGGER IF EXISTS trg_posicion_fondo_actualizado_en ON posicion_fondo;
CREATE TRIGGER trg_posicion_fondo_actualizado_en
    BEFORE UPDATE ON posicion_fondo FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();

-- ---------------------------------------------------------------------------
-- fn_registrar_operacion(p_operacion, p_asientos): inserta la operación y sus asientos en la
-- transacción de quien la llama (todo o nada). Así el backend no reparte la lógica contable.
--
--   p_operacion  JSONB con las columnas de "operacion" (id, creado_en y actualizado_en opcionales).
--                Los montos pueden ir como texto ("200.50") para no perder precisión.
--   p_asientos   JSONB: [{"cuenta_id": "...", "monto": "-201.00", "creado_en": "..."}]
--                (creado_en opcional; por defecto la "fecha" de la operación). Vacío para
--                operaciones que no mueven plata (pendiente, pausada, cancelada).
--   Devuelve     el id de la operación.
--
-- Idempotencia (docs/contratos_api.md §1): si ya existe una operación del usuario con la misma
-- clave_idempotencia y los mismos datos esenciales, devuelve su id sin duplicar nada; si los datos
-- son distintos, falla con clave_repetida_otros_datos.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_registrar_operacion(p_operacion JSONB, p_asientos JSONB DEFAULT '[]'::jsonb)
RETURNS UUID
LANGUAGE plpgsql
SET search_path = mandale, public
AS $$
DECLARE
    o          operacion%ROWTYPE;
    existente  operacion%ROWTYPE;
    a          JSONB;
BEGIN
    o := jsonb_populate_record(NULL::operacion, p_operacion);

    SELECT * INTO existente FROM operacion
    WHERE usuario_id = o.usuario_id AND clave_idempotencia = o.clave_idempotencia;
    IF FOUND THEN
        IF (existente.tipo, existente.monto_origen, existente.moneda_origen,
            existente.destinatario_id, existente.comercio_id)
           IS NOT DISTINCT FROM
           (o.tipo, o.monto_origen, o.moneda_origen, o.destinatario_id, o.comercio_id) THEN
            RETURN existente.id;
        END IF;
        RAISE EXCEPTION 'clave_repetida_otros_datos' USING ERRCODE = 'unique_violation',
              DETAIL = format('clave_idempotencia=%s', o.clave_idempotencia);
    END IF;

    INSERT INTO operacion (
        id, usuario_id, tipo, estado, monto_origen, moneda_origen, monto_destino, moneda_destino,
        monto_usd, tasa_aplicada, comision_usd, ruta, destinatario_id, comercio_id, categoria,
        descripcion, mensaje, dispositivo_id, operacion_padre_id, disponible_desde,
        clave_idempotencia, fecha, completada_en, creado_en, actualizado_en)
    VALUES (
        COALESCE(o.id, gen_random_uuid()), o.usuario_id, o.tipo, o.estado, o.monto_origen,
        o.moneda_origen, o.monto_destino, o.moneda_destino, o.monto_usd, o.tasa_aplicada,
        COALESCE(o.comision_usd, 0), o.ruta, o.destinatario_id, o.comercio_id, o.categoria,
        o.descripcion, o.mensaje, o.dispositivo_id, o.operacion_padre_id, o.disponible_desde,
        o.clave_idempotencia, o.fecha, o.completada_en,
        COALESCE(o.creado_en, now()), COALESCE(o.actualizado_en, now()))
    RETURNING id INTO o.id;

    FOR a IN SELECT value FROM jsonb_array_elements(COALESCE(p_asientos, '[]'::jsonb)) LOOP
        INSERT INTO asiento (operacion_id, cuenta_id, monto, creado_en)
        VALUES (o.id, (a->>'cuenta_id')::uuid, (a->>'monto')::numeric,
                COALESCE((a->>'creado_en')::timestamptz, o.fecha));
    END LOOP;

    RETURN o.id;
END;
$$;

COMMIT;
