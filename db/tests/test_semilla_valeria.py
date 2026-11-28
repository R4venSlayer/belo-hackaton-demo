"""Semilla de Valeria (db/PLAN.md §9): cifras exactas de los mockups.

Hito 7: saldos cargados y verificar.py. Las consultas de resumen, por destinatario, cobros
duplicados y conversiones se agregan en el Hito 8 (vistas y consultas).
Si no hay semilla, las pruebas se saltan (fixture carpeta_semilla).
"""
from __future__ import annotations

from decimal import Decimal

import verificar

VALERIA = "00000000-0000-4000-8000-00000000a1e1"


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
