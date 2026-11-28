"""Tasas de conversión de dólares digitales a moneda local.

Fase 1: valores de respaldo. Fase 2 agrega las fuentes en vivo (CriptoYa, ExchangeRate-API) con caché.
"""
from __future__ import annotations

from decimal import Decimal

from apps.envios.dominio.cotizacion import Tasa

# Respaldo aproximado (noviembre de 2026). Solo se usa si las fuentes en vivo no responden.
# referencia = precio medio del dólar digital en el mercado local; conversion = mejor precio de venta.
RESPALDO = {
    "ARS": (Decimal("1740"), Decimal("1725")),
    "BRL": (Decimal("5.60"), Decimal("5.56")),
    "MXN": (Decimal("19.60"), Decimal("19.43")),
    "COP": (Decimal("3530"), Decimal("3490")),
    "PEN": (Decimal("3.60"), Decimal("3.55")),
    "CLP": (Decimal("1045"), Decimal("1035")),
}


def tasa_respaldo(moneda: str) -> Tasa:
    ref, conv = RESPALDO[moneda]
    return Tasa(moneda=moneda, referencia=ref, conversion=conv, fuente="respaldo", actualizada=None, en_vivo=False)


def obtener_tasa(moneda: str) -> Tasa:
    return tasa_respaldo(moneda)
