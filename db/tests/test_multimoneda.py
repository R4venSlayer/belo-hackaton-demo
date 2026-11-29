"""M1 de docs/PLAN_MULTIMONEDA.md: movimientos en la moneda de origen.

En envíos, v_movimiento.monto es lo que salió de verdad (la suma de los asientos del envío sobre la cuenta de su
moneda_origen, comisión incluida) y moneda = moneda_origen. monto_usd sigue siendo −(monto_usd + comision_usd).
Caso de referencia (sección 3 del plan): 200000 ARS a Mamá, tasa 1400, comisión 0,50 USD = 700 ARS → débito 200700 ARS,
monto_usd 142.857143.
"""
from __future__ import annotations

from decimal import Decimal

import consultas
from test_integridad import base_op, crear_cuenta, crear_operacion, ref  # noqa: F401

Q = consultas.cargar()
VALERIA = "00000000-0000-4000-8000-00000000a1e1"


def asiento(conn, operacion_id, cuenta_id, monto):
    conn.execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, %s)",
                 (operacion_id, cuenta_id, monto))


def envio_desde_ars(b):
    """Cuenta ARS con 300000 (ingreso) y un envío de 200000 ARS a Mamá con su asiento de −200700 ARS."""
    c = b["conn"]
    crear_cuenta(c, b["usuario"], moneda="ARS")
    ars = c.execute("SELECT id FROM mandale.cuenta WHERE usuario_id = %s AND moneda = 'ARS'", (b["usuario"],)).fetchone()[0]
    ingreso = crear_operacion(b, tipo="ingreso", destinatario_id=None, ruta=None, comision_usd="0", categoria="ingresos",
                              moneda_origen="ARS", monto_origen="300000", monto_usd="214.285714",
                              fecha="2026-11-01T12:00:00Z", completada_en="2026-11-01T12:00:00Z")
    asiento(c, ingreso, ars, "300000")
    envio = crear_operacion(b, moneda_origen="ARS", monto_origen="200000", monto_usd="142.857143", comision_usd="0.50",
                            moneda_destino="BOB", monto_destino="979.37", tasa_aplicada="0.004897",
                            fecha="2026-11-20T15:00:00Z", completada_en="2026-11-20T15:00:04Z")
    asiento(c, envio, ars, "-200700")
    return envio


def test_envio_desde_ars_aparece_en_pesos_con_la_comision(base_op):
    envio = envio_desde_ars(base_op)
    fila = base_op["conn"].execute("SELECT monto, moneda, monto_usd FROM mandale.v_movimiento WHERE id = %s",
                                   (envio,)).fetchone()
    assert fila == (Decimal("-200700"), "ARS", Decimal("-143.357143"))


def test_envio_desde_ars_suma_su_equivalente_en_usd_a_enviado(base_op):
    envio_desde_ars(base_op)
    fila = base_op["conn"].execute(Q["resumen_mes"], {"usuario_id": base_op["usuario"], "mes": "2026-11-01"}).fetchone()
    # (mes, recibido, n_recibidos, enviado, n_envios, gastado, n_gastos, comisiones)
    assert (fila[3], fila[4], fila[7]) == (Decimal("142.857143"), 1, Decimal("0.50"))


def test_envio_desde_usd_no_cambia(base_op):
    """Sin otra moneda de origen, el movimiento es el de siempre: −(monto + comisión) en USD."""
    b, c = base_op, base_op["conn"]
    ingreso = crear_operacion(b, tipo="ingreso", destinatario_id=None, ruta=None, comision_usd="0", categoria="ingresos",
                              monto_origen="300", monto_usd="300", fecha="2026-11-01T12:00:00Z",
                              completada_en="2026-11-01T12:00:00Z")
    asiento(c, ingreso, b["cuenta"], "300")  # saldo previo: el trigger no deja la cuenta en negativo
    envio = crear_operacion(b, monto_origen="200", monto_usd="200", comision_usd="0.50")
    asiento(c, envio, b["cuenta"], "-200.50")
    fila = c.execute("SELECT monto, moneda, monto_usd FROM mandale.v_movimiento WHERE id = %s", (envio,)).fetchone()
    assert fila == (Decimal("-200.50"), "USD", Decimal("-200.50"))


def test_movimientos_de_la_semilla_no_cambian(conn_semilla):
    """§12: cada envío de Valeria sigue apareciendo con −(monto_origen + comision_usd) en USD."""
    filas = conn_semilla.execute(
        "SELECT m.monto, m.moneda, -(o.monto_origen + o.comision_usd), o.moneda_origen "
        "FROM mandale.v_movimiento m JOIN mandale.operacion o ON o.id = m.id "
        "WHERE m.usuario_id = %s AND m.tipo = 'envio'", (VALERIA,)).fetchall()
    assert len(filas) > 0
    assert all(monto == esperado and moneda == origen == "USD" for monto, moneda, esperado, origen in filas)


def test_resumen_de_noviembre_de_la_semilla_no_cambia(conn_semilla):
    fila = conn_semilla.execute(Q["resumen_mes"], {"usuario_id": VALERIA, "mes": "2026-11-01"}).fetchone()
    assert fila[1:] == (Decimal("2400"), 2, Decimal("400"), 2, Decimal("610"), 9, Decimal("1.0"))
