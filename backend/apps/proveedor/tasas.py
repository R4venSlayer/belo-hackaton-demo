"""Tasas de conversión de dólares digitales a moneda local, con cadena de respaldo.

Orden: CriptoYa (precio real de USDC por exchange) → ExchangeRate-API (referencia de mercado)
→ última tasa guardada en la base → valores fijos. La cotización indica siempre la fuente y si es en vivo.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.envios.dominio.cotizacion import Tasa

from .integraciones import mercado
from .integraciones.http import ServicioNoDisponible
from .models import TasaRegistrada

log = logging.getLogger(__name__)

# Respaldo aproximado (noviembre de 2026). Solo se usa si no hay ninguna otra fuente.
# referencia = precio medio del dólar digital en el mercado local; conversion = mejor precio de venta.
RESPALDO = {
    "ARS": (Decimal("1740"), Decimal("1725")),
    "BRL": (Decimal("5.60"), Decimal("5.56")),
    "MXN": (Decimal("19.60"), Decimal("19.43")),
    "COP": (Decimal("3530"), Decimal("3490")),
    "PEN": (Decimal("3.60"), Decimal("3.55")),
    "CLP": (Decimal("1045"), Decimal("1035")),
}
SPREAD_SIN_MERCADO = Decimal("0.01")  # si solo hay referencia, se asume 1 % de costo de conversión
GUARDAR_CADA = timedelta(minutes=10)


def tasa_respaldo(moneda: str) -> Tasa:
    ref, conv = RESPALDO[moneda]
    return Tasa(moneda=moneda, referencia=ref, conversion=conv, fuente="Valor de respaldo", actualizada=None, en_vivo=False)


def _fecha(iso: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(iso) if iso else None
    except ValueError:
        return None


def _registrar(t: Tasa) -> None:
    ultima = TasaRegistrada.objects.filter(moneda=t.moneda).first()
    if ultima is None or timezone.now() - ultima.obtenida >= GUARDAR_CADA:
        TasaRegistrada.objects.create(moneda=t.moneda, referencia=t.referencia, conversion=t.conversion, fuente=t.fuente[:120])


def _desde_criptoya(moneda: str) -> Tasa | None:
    try:
        d, fresco = mercado.usdc(moneda)
    except ServicioNoDisponible:
        return None
    if not d:
        return None
    return Tasa(
        moneda=moneda, referencia=Decimal(d["referencia"]), conversion=Decimal(d["conversion"]),
        fuente=f"CriptoYa · mejor precio en {d['mejor']} ({d['exchanges']} exchanges)",
        actualizada=_fecha(d["actualizada"]), en_vivo=fresco,
    )


def _desde_referencia(moneda: str) -> Tasa | None:
    try:
        d, fresco = mercado.referencias_usd()
    except ServicioNoDisponible:
        return None
    if not d or moneda not in d["tasas"]:
        return None
    ref = Decimal(d["tasas"][moneda])
    return Tasa(
        moneda=moneda, referencia=ref, conversion=ref * (1 - SPREAD_SIN_MERCADO),
        fuente="ExchangeRate-API (referencia de mercado)", actualizada=_fecha(d["actualizada"]), en_vivo=fresco,
    )


def obtener_tasa(moneda: str) -> Tasa:
    for fuente in (_desde_criptoya, _desde_referencia):
        t = fuente(moneda)
        if t:
            if t.en_vivo:
                try:
                    _registrar(t)
                except Exception:  # guardar el historial nunca debe tumbar una cotización
                    log.exception("No se pudo registrar la tasa de %s", moneda)
            return t
    ultima = TasaRegistrada.objects.filter(moneda=moneda).first()
    if ultima:
        return Tasa(moneda=moneda, referencia=ultima.referencia, conversion=ultima.conversion,
                    fuente=f"Última tasa guardada · {ultima.fuente}", actualizada=ultima.obtenida, en_vivo=False)
    return tasa_respaldo(moneda)
