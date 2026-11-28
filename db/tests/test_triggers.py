"""Hito 4: funciones y triggers (060_funciones.sql).

Las pruebas de concurrencia usan conexiones reales que hacen COMMIT, cada una con un usuario nuevo
para no chocar con otras pruebas. La base temporal se borra al terminar la sesión.
"""
from __future__ import annotations

import threading
import time
import uuid
from decimal import Decimal

import psycopg
import pytest
from psycopg.types.json import Jsonb

from test_integridad import base_op, crear_operacion, ref  # noqa: F401  (fixtures y ayudas)


def saldo(conn, cuenta_id):
    return conn.execute("SELECT saldo, version FROM mandale.cuenta WHERE id = %s", (cuenta_id,)).fetchone()


def asiento(conn, b, monto, operacion_id=None):
    op = operacion_id or crear_operacion(b)
    return conn.execute(
        "INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, %s) "
        "RETURNING id, saldo_resultante", (op, b["cuenta"], monto)).fetchone()


# --- fn_aplicar_asiento --------------------------------------------------------

def test_el_saldo_cambia_al_insertar_asientos(base_op):
    c = base_op["conn"]
    assert asiento(c, base_op, "100.00")[1] == Decimal("100")
    assert asiento(c, base_op, "-30.25")[1] == Decimal("69.75")
    assert saldo(c, base_op["cuenta"]) == (Decimal("69.75"), 2)  # version sube con cada asiento


def test_saldo_negativo_rechazado(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "50.00")
    with pytest.raises(psycopg.errors.RaiseException, match="saldo_insuficiente"):
        asiento(c, base_op, "-50.000001")


def test_saldo_no_cambia_si_se_rechaza(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "50.00")
    c.execute("SAVEPOINT antes")
    with pytest.raises(psycopg.errors.RaiseException):
        asiento(c, base_op, "-80.00")
    c.execute("ROLLBACK TO SAVEPOINT antes")
    assert saldo(c, base_op["cuenta"]) == (Decimal("50"), 1)


def test_puede_quedar_exactamente_en_cero(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "201.00")
    assert asiento(c, base_op, "-201.00")[1] == Decimal("0")


def test_saldo_resultante_enviado_se_ignora(base_op):
    c = base_op["conn"]
    op = crear_operacion(base_op)
    fila = c.execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto, saldo_resultante) "
                     "VALUES (%s, %s, 10, 999999) RETURNING saldo_resultante", (op, base_op["cuenta"])).fetchone()
    assert fila[0] == Decimal("10")


def test_cuenta_de_otro_usuario_rechazada(base_op):
    c = base_op["conn"]
    otro = c.execute("""INSERT INTO mandale.usuario (email, nombre, pais_residencia, segmento, fecha_registro, estado)
                        VALUES ('otro@demo.mandale.test', 'Otro', 'AR', 'migrante', now(), 'activo') RETURNING id""").fetchone()[0]
    op_ajena = crear_operacion(base_op, usuario_id=otro, tipo="ingreso", destinatario_id=None, ruta=None,
                               comision_usd="0", categoria=None)
    with pytest.raises(psycopg.errors.CheckViolation, match="cuenta_ajena"):
        asiento(c, base_op, "10", operacion_id=op_ajena)


def test_cuenta_inexistente_rechazada(base_op):
    c = base_op["conn"]
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="cuenta_inexistente"):
        c.execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, 10)",
                  (crear_operacion(base_op), uuid.uuid4()))


# --- fn_asiento_inmutable ----------------------------------------------------------

def test_no_se_puede_editar_un_asiento(base_op):
    c = base_op["conn"]
    id_asiento = asiento(c, base_op, "100.00")[0]
    with pytest.raises(psycopg.errors.RaiseException, match="asiento_inmutable"):
        c.execute("UPDATE mandale.asiento SET monto = 1 WHERE id = %s", (id_asiento,))


def test_no_se_puede_borrar_un_asiento(base_op):
    c = base_op["conn"]
    id_asiento = asiento(c, base_op, "100.00")[0]
    with pytest.raises(psycopg.errors.RaiseException, match="asiento_inmutable"):
        c.execute("DELETE FROM mandale.asiento WHERE id = %s", (id_asiento,))


def test_correccion_con_asiento_inverso(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "100.00")
    asiento(c, base_op, "-100.00")  # corrige el anterior con otra operación
    assert saldo(c, base_op["cuenta"])[0] == Decimal("0")


# --- fn_actualizado_en ----------------------------------------------------------------

@pytest.mark.parametrize("tabla", ["usuario", "cuenta", "destinatario", "operacion"])
def test_actualizado_en_se_mantiene_solo(base_op, tabla):
    c = base_op["conn"]
    if tabla == "operacion":
        crear_operacion(base_op)
    c.execute(f"UPDATE mandale.{tabla} SET actualizado_en = '2000-01-01T00:00:00Z'")  # el trigger lo ignora
    valores = {f[0] for f in c.execute(f"SELECT actualizado_en = now() FROM mandale.{tabla}")}
    assert valores == {True}


# --- Concurrencia (requiere COMMIT en conexiones separadas) ---------------------------------

def preparar_cuenta_confirmada(conninfo, saldo_inicial):
    """Crea (con COMMIT) usuario, cuenta USD con un ingreso inicial y un comercio.

    Devuelve (usuario_id, cuenta_id, comercio_id).
    """
    with psycopg.connect(conninfo) as c:
        c.execute("INSERT INTO mandale.moneda VALUES ('USD','Dólar',2,false), ('ARS','Peso argentino',2,false) "
                  "ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO mandale.pais VALUES ('AR','Argentina','ARS',true) ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO mandale.categoria VALUES ('compras','Compras') ON CONFLICT DO NOTHING")
        comercio = c.execute("INSERT INTO mandale.comercio (nombre, categoria, pais, es_suscripcion) "
                             "VALUES ('Tienda', 'compras', 'AR', false) RETURNING id").fetchone()[0]
        u = c.execute("""INSERT INTO mandale.usuario (email, nombre, pais_residencia, segmento, fecha_registro, estado)
                         VALUES (%s, 'Concurrencia', 'AR', 'migrante', now(), 'activo') RETURNING id""",
                      (f"concurrencia-{uuid.uuid4().hex[:8]}@demo.mandale.test",)).fetchone()[0]
        cuenta = c.execute("INSERT INTO mandale.cuenta (usuario_id, moneda, tipo) VALUES (%s,'USD','principal') "
                           "RETURNING id", (u,)).fetchone()[0]
        c.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", (
            operacion_usd(u, "ingreso", saldo_inicial),
            Jsonb([{"cuenta_id": str(cuenta), "monto": saldo_inicial}])))
    return u, cuenta, comercio


def operacion_usd(usuario_id, tipo, monto, **extra):
    """Datos de una operación completada en USD para fn_registrar_operacion."""
    return Jsonb({"usuario_id": str(usuario_id), "tipo": tipo, "estado": "completada",
                  "monto_origen": str(monto), "moneda_origen": "USD", "monto_usd": str(monto),
                  "clave_idempotencia": str(uuid.uuid4()), "fecha": "2026-11-05T15:00:00Z",
                  "completada_en": "2026-11-05T15:00:00Z", **extra})


def esperar_bloqueo(conninfo, pid, segundos=5):
    """True cuando el proceso pid está esperando un bloqueo."""
    with psycopg.connect(conninfo, autocommit=True) as m:
        fin = time.monotonic() + segundos
        while time.monotonic() < fin:
            if m.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s", (pid,)).fetchone()[0] == "Lock":
                return True
            time.sleep(0.05)
    return False


def registrar_gasto(conn, usuario_id, cuenta_id, comercio_id, monto):
    """Gasto completado (§3.7: asiento −monto_origen en la cuenta USD)."""
    return conn.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", (
        operacion_usd(usuario_id, "gasto", monto, comercio_id=str(comercio_id), categoria="compras"),
        Jsonb([{"cuenta_id": str(cuenta_id), "monto": str(-Decimal(monto))}]),
    ))


def gasto_en_hilo(conninfo, usuario_id, cuenta_id, comercio_id, monto, resultado):
    with psycopg.connect(conninfo) as c:
        resultado["pid"] = c.info.backend_pid
        try:
            registrar_gasto(c, usuario_id, cuenta_id, comercio_id, monto)
            c.commit()
            resultado["ok"] = True
        except psycopg.errors.RaiseException as e:
            c.rollback()
            resultado["error"] = e.diag.message_primary


def test_dos_gastos_simultaneos_no_dejan_saldo_negativo(bd_prueba):
    """Saldo 100: dos gastos de 60 al mismo tiempo. Uno pasa; el otro espera el bloqueo y se rechaza."""
    conninfo, _ = bd_prueba
    u, cuenta, comercio = preparar_cuenta_confirmada(conninfo, "100.00")

    with psycopg.connect(conninfo) as primera:
        registrar_gasto(primera, u, cuenta, comercio, "60.00")   # bloquea la fila de la cuenta, sin COMMIT
        resultado = {}
        hilo = threading.Thread(target=gasto_en_hilo, args=(conninfo, u, cuenta, comercio, "60.00", resultado))
        hilo.start()
        while "pid" not in resultado:
            time.sleep(0.01)
        assert esperar_bloqueo(conninfo, resultado["pid"]), "la segunda transacción debía esperar el bloqueo"
        primera.commit()
    hilo.join(timeout=10)

    assert resultado.get("error") == "saldo_insuficiente"
    with psycopg.connect(conninfo) as c:
        assert saldo(c, cuenta)[0] == Decimal("40")
        total = c.execute("SELECT sum(monto) FROM mandale.asiento WHERE cuenta_id = %s", (cuenta,)).fetchone()[0]
        assert total == Decimal("40")


def test_gastos_simultaneos_que_alcanzan_dejan_el_saldo_correcto(bd_prueba):
    """Saldo 100: 10 gastos de 7 en paralelo. Ninguno se pierde: saldo final 30."""
    conninfo, _ = bd_prueba
    u, cuenta, comercio = preparar_cuenta_confirmada(conninfo, "100.00")
    resultados = [{} for _ in range(10)]
    hilos = [threading.Thread(target=gasto_en_hilo, args=(conninfo, u, cuenta, comercio, "7.00", r))
             for r in resultados]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=10)

    assert all(r.get("ok") for r in resultados), resultados
    with psycopg.connect(conninfo) as c:
        assert saldo(c, cuenta) == (Decimal("30"), 11)  # 1 ingreso + 10 gastos


# --- fn_registrar_operacion ------------------------------------------------------------

def datos_envio(b, clave, monto="200.50"):
    return Jsonb({"usuario_id": str(b["usuario"]), "tipo": "envio", "estado": "completada",
                  "monto_origen": monto, "moneda_origen": "USD", "monto_usd": monto, "comision_usd": "0.50",
                  "ruta": "dolar_digital_qr", "destinatario_id": str(b["destinatario"]), "categoria": "envios",
                  "clave_idempotencia": clave, "fecha": "2026-11-05T15:00:00Z",
                  "completada_en": "2026-11-05T15:00:04Z"})


def test_registrar_operacion_con_sus_asientos(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "300.00")
    op = c.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", (
        datos_envio(base_op, "envio-1"), Jsonb([{"cuenta_id": str(base_op["cuenta"]), "monto": "-201.00"}]),
    )).fetchone()[0]
    assert saldo(c, base_op["cuenta"])[0] == Decimal("99")
    creado = c.execute("SELECT creado_en FROM mandale.asiento WHERE operacion_id = %s", (op,)).fetchone()[0]
    assert creado.isoformat() == "2026-11-05T15:00:00+00:00"  # por defecto, la fecha de la operación


def test_registrar_operacion_es_todo_o_nada(base_op):
    c = base_op["conn"]
    c.execute("SAVEPOINT antes")
    with pytest.raises(psycopg.errors.RaiseException, match="saldo_insuficiente"):
        c.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", (
            datos_envio(base_op, "envio-sin-saldo"), Jsonb([{"cuenta_id": str(base_op["cuenta"]), "monto": "-201.00"}])))
    c.execute("ROLLBACK TO SAVEPOINT antes")
    assert c.execute("SELECT count(*) FROM mandale.operacion WHERE clave_idempotencia = 'envio-sin-saldo'").fetchone()[0] == 0


def test_registrar_operacion_es_idempotente(base_op):
    c = base_op["conn"]
    asiento(c, base_op, "500.00")
    llamar = ("SELECT mandale.fn_registrar_operacion(%s, %s)",
              (datos_envio(base_op, "doble-toque"), Jsonb([{"cuenta_id": str(base_op["cuenta"]), "monto": "-201.00"}])))
    primera = c.execute(*llamar).fetchone()[0]
    segunda = c.execute(*llamar).fetchone()[0]
    assert primera == segunda
    assert c.execute("SELECT count(*) FROM mandale.asiento WHERE operacion_id = %s", (primera,)).fetchone()[0] == 1
    assert saldo(c, base_op["cuenta"])[0] == Decimal("299")


def test_misma_clave_con_otros_datos_rechazada(base_op):
    c = base_op["conn"]
    c.execute("SELECT mandale.fn_registrar_operacion(%s)", (datos_envio(base_op, "clave-x"),))
    with pytest.raises(psycopg.errors.UniqueViolation, match="clave_repetida_otros_datos"):
        c.execute("SELECT mandale.fn_registrar_operacion(%s)", (datos_envio(base_op, "clave-x", monto="999"),))


def test_triggers_y_funciones_existen(conn):
    triggers = {f[0] for f in conn.execute(
        "SELECT tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'mandale' AND NOT t.tgisinternal")}
    assert {"trg_asiento_aplicar", "trg_asiento_inmutable", "trg_usuario_actualizado_en",
            "trg_cuenta_actualizado_en", "trg_destinatario_actualizado_en", "trg_operacion_actualizado_en",
            "trg_preferencia_actualizado_en"} <= triggers
