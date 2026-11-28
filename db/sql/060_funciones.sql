-- Funciones y triggers del libro mayor y de auditoría (Hito 4)
BEGIN;
SET search_path = mandale, public;

-- Aplica un asiento: bloquea la cuenta, calcula el saldo nuevo, rechaza saldos negativos
-- y deja la cuenta (saldo y versión) igual a la suma de sus asientos.
CREATE OR REPLACE FUNCTION fn_aplicar_asiento() RETURNS trigger
LANGUAGE plpgsql
SET search_path = mandale, public
AS $$
DECLARE
    v_saldo NUMERIC(20,6);
BEGIN
    SELECT saldo INTO v_saldo FROM cuenta WHERE id = NEW.cuenta_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'cuenta_inexistente';
    END IF;
    v_saldo := v_saldo + NEW.monto;
    IF v_saldo < 0 THEN
        RAISE EXCEPTION 'saldo_insuficiente';
    END IF;
    NEW.saldo_resultante := v_saldo;
    UPDATE cuenta SET saldo = v_saldo, version = version + 1 WHERE id = NEW.cuenta_id;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tr_asiento_aplicar ON asiento;
CREATE TRIGGER tr_asiento_aplicar BEFORE INSERT ON asiento
    FOR EACH ROW EXECUTE FUNCTION fn_aplicar_asiento();

-- Los asientos no se editan ni se borran: se corrigen con un asiento inverso.
CREATE OR REPLACE FUNCTION fn_asiento_inmutable() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'asiento_inmutable';
END;
$$;

DROP TRIGGER IF EXISTS tr_asiento_inmutable ON asiento;
CREATE TRIGGER tr_asiento_inmutable BEFORE UPDATE OR DELETE ON asiento
    FOR EACH ROW EXECUTE FUNCTION fn_asiento_inmutable();

-- actualizado_en automático
CREATE OR REPLACE FUNCTION fn_actualizado_en() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.actualizado_en := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tr_operacion_actualizado ON operacion;
CREATE TRIGGER tr_operacion_actualizado BEFORE UPDATE ON operacion
    FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();
DROP TRIGGER IF EXISTS tr_cuenta_actualizado ON cuenta;
CREATE TRIGGER tr_cuenta_actualizado BEFORE UPDATE ON cuenta
    FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();
DROP TRIGGER IF EXISTS tr_destinatario_actualizado ON destinatario;
CREATE TRIGGER tr_destinatario_actualizado BEFORE UPDATE ON destinatario
    FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();
DROP TRIGGER IF EXISTS tr_usuario_actualizado ON usuario;
CREATE TRIGGER tr_usuario_actualizado BEFORE UPDATE ON usuario
    FOR EACH ROW EXECUTE FUNCTION fn_actualizado_en();
COMMIT;
