"""Semilla de Valeria (db/PLAN.md §9 y docs/contratos_api.md §12): cifras exactas de los mockups.

Si no hay semilla, las pruebas se saltan (fixture carpeta_semilla).
"""
from __future__ import annotations

from decimal import Decimal

import consultas
import verificar

VALERIA = "00000000-0000-4000-8000-00000000a1e1"
Q = consultas.cargar()


def consulta(conn, nombre, **params):
    return conn.execute(Q[nombre], {"usuario_id": VALERIA, **params}).fetchall()


def test_resumen_noviembre(conn_semilla):
    # recibido 2.400 (2 pagos); enviado 400 (2 envíos); gastado 610 (9 cobros); comisiones 1,00
    fila = consulta(conn_semilla, "resumen_mes", mes="2026-11-01")[0]
    assert fila[1:] == (Decimal("2400"), 2, Decimal("400"), 2, Decimal("610"), 9, Decimal("1.0"))


def test_por_destinatario_mama_2026(conn_semilla):
    # 2.200 USD en 11 envíos; comisiones 5,50
    filas = consulta(conn_semilla, "por_destinatario", anio=2026, destinatario="Mamá")
    assert [(f[1], f[2], f[3], f[4]) for f in filas] == [("Mamá", Decimal("2200"), 11, Decimal("5.50"))]


def test_por_destinatario_todos_2026(conn_semilla):
    filas = consulta(conn_semilla, "por_destinatario", anio=2026, destinatario=None)
    assert [(f[1], f[2], f[3], f[4]) for f in filas] == [
        ("Mamá", Decimal("2200"), 11, Decimal("5.50")), ("Carlos", Decimal("300"), 2, Decimal("1.0"))]


def test_cobros_duplicados_noviembre(conn_semilla):
    # 1 fila: suscripción de música, 11,99, 2 veces
    filas = consulta(conn_semilla, "cobros_duplicados", mes="2026-11-01")
    # columnas: comercio_id, comercio, mes, monto, moneda, veces, operaciones
    assert [(f[1], f[3], f[4], f[5]) for f in filas] == [("Música streaming", Decimal("11.99"), "USD", 2)]


def test_saldos_con_total_en_usd(conn_semilla):
    # 1.941,50 USD y 1.629.400 ARS (≈ 1.163,86 USD); total ≈ 3.105,36
    filas = {f[0]: (f[2], f[4]) for f in consulta(conn_semilla, "saldos")}
    assert filas == {"USD": (Decimal("1941.5"), Decimal("1941.5")), "ARS": (Decimal("1629400"), Decimal("1163.857143"))}
    assert round(sum(usd for _, usd in filas.values()), 2) == Decimal("3105.36")


def test_conversiones_a_usd_desde_marzo(conn_semilla):
    # 500 USD por 574.000 ARS (incluye la recarga de 80,10 USD del 5 nov)
    guardado, pesos, n, moneda = consulta(conn_semilla, "conversiones_a_usd", desde="2026-03-01T00:00:00Z")[0]
    assert (guardado, pesos, moneda) == (Decimal("500"), Decimal("574000"), "ARS")


def test_rendimiento_del_contrato(conn_semilla):
    # Contrato §5.6: valor hoy 700.000 ARS (500 × 1.400) y +21,95 % frente a 574.000 ARS
    guardado, pesos, _, _ = consulta(conn_semilla, "conversiones_a_usd", desde="2026-03-01T00:00:00Z")[0]
    tasa_hoy = conn_semilla.execute("SELECT unidades_por_usd FROM mandale.v_tasa_vigente WHERE moneda = 'ARS'").fetchone()[0]
    valor_hoy = guardado * tasa_hoy
    assert valor_hoy == Decimal("700000")
    assert round((valor_hoy / pesos - 1) * 100, 2) == Decimal("21.95")


def test_gasto_por_categoria_noviembre(conn_semilla):
    # Contrato §12: total 1.010 (envíos 400, arriendo 320, servicios 140, compras 96, suscripciones 54)
    filas = dict(consulta(conn_semilla, "gasto_por_categoria", mes="2026-11-01"))
    assert filas == {"envios": Decimal("400"), "arriendo": Decimal("320"), "servicios": Decimal("140"),
                     "compras": Decimal("96"), "suscripciones": Decimal("54")}
    assert sum(filas.values()) == Decimal("1010")


def test_movimientos_del_contrato(conn_semilla):
    # Contrato §5.3: pago de 1.200, envío a Mamá −200,50 (con comisión) y cobro duplicado marcado
    filas = {(f[1].isoformat(), f[2]): f for f in consulta(conn_semilla, "movimientos", categoria=None, limite=100)}
    assert filas[("2026-11-25T14:00:00+00:00", "ingreso")][7] == Decimal("1200")
    envio = filas[("2026-11-05T15:00:00+00:00", "envio")]
    assert (envio[6], envio[7]) == ("Mamá", Decimal("-200.5"))
    musica = filas[("2026-11-12T11:02:00+00:00", "gasto")]
    assert (musica[6], musica[7], musica[10]) == ("Música streaming", Decimal("-11.99"), "cobro_duplicado")


def test_serie_de_tasa_cierre_de_marzo(conn_semilla):
    # Contrato §5.6 serie_tasa: marzo 1.017,05
    tasa = conn_semilla.execute(
        "SELECT unidades_por_usd FROM mandale.tasa_cambio WHERE moneda = 'ARS' AND vigente_desde < '2026-04-01' "
        "ORDER BY vigente_desde DESC LIMIT 1").fetchone()[0]
    assert round(tasa, 2) == Decimal("1017.05")


def test_saldos_de_valeria(conn_semilla):
    saldos = dict(conn_semilla.execute(
        "SELECT moneda, saldo FROM mandale.cuenta WHERE usuario_id = %s", (VALERIA,)).fetchall())
    assert saldos == {"USD": Decimal("1941.50"), "ARS": Decimal("1629400")}


def test_verificar_pasa_con_la_semilla(conn_semilla):
    resultados = verificar.verificar(conn_semilla)
    assert [(r.nombre, r.estado) for r in resultados if r.estado != "OK"] == []
    assert len(resultados) == 6


def test_verificar_detecta_un_saldo_descuadrado(conn_semilla):
    # Se desincroniza el caché a propósito (sin asiento); se revierte al final de la prueba
    conn_semilla.execute("UPDATE mandale.cuenta SET saldo = saldo + 1 WHERE usuario_id = %s AND moneda = 'USD'",
                         (VALERIA,))
    falla = {r.nombre: r for r in verificar.verificar(conn_semilla)}["1. Saldo de la cuenta igual a la suma de sus asientos"]
    assert falla.estado == "FALLA"
    assert falla.filas[0]["saldo"] - falla.filas[0]["suma_asientos"] == Decimal("1")
