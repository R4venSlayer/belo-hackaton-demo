"""Tasas de conversión del dólar digital (USDT) a moneda local, con cadena de respaldo.

Orden: CriptoYa (precio real de USDT por exchange) → ExchangeRate-API (referencia de mercado)
→ tasa vigente en mandale.tasa_cambio → valores fijos. La cotización indica la fuente y si es en vivo.
Las tasas en vivo se guardan en mandale.tasa_cambio (como mucho una cada 10 minutos por moneda).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.envios.dominio.cotizacion import Tasa
from apps.referencia.models import TasaCambio

from .integraciones import mercado
from .integraciones.http import ServicioNoDisponible

log = logging.getLogger(__name__)

# Respaldo aproximado (noviembre de 2026). Solo se usa si no hay ninguna otra fuente.
# referencia = precio medio del dólar digital en el mercado local; conversion = mejor precio de venta.
RESPALDO = {
    "ARS": (Decimal("1740"), Decimal("1725")),
    "BOB": (Decimal("12.05"), Decimal("12.00")),
    "BRL": (Decimal("5.60"), Decimal("5.56")),
    "CLP": (Decimal("1045"), Decimal("1035")),
    "COP": (Decimal("3530"), Decimal("3490")),
    "PEN": (Decimal("3.60"), Decimal("3.55")),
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


def _registrar(t: Tasa, fuente: str) -> None:
    ahora = timezone.now()
    ultima = TasaCambio.objects.filter(moneda_id=t.moneda, vigente_desde__lte=ahora).order_by("-vigente_desde").first()
    if ultima is None or ultima.fuente != fuente or ahora - ultima.vigente_desde >= GUARDAR_CADA:
        TasaCambio.objects.create(moneda_id=t.moneda, unidades_por_usd=t.referencia.quantize(Decimal("0.000001")),
                                  vigente_desde=ahora, fuente=fuente)


def _desde_criptoya(moneda: str) -> tuple[Tasa, str] | None:
    try:
        d, fresco = mercado.usdt(moneda)
    except ServicioNoDisponible:
        return None
    if not d:
        return None
    return Tasa(
        moneda=moneda, referencia=Decimal(d["referencia"]), conversion=Decimal(d["conversion"]),
        fuente=f"CriptoYa · USDT, mejor precio en {d['mejor']} ({d['exchanges']} exchanges)",
        actualizada=_fecha(d["actualizada"]), en_vivo=fresco,
    ), "criptoya"


def _desde_referencia(moneda: str) -> tuple[Tasa, str] | None:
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
    ), "exchangerate-api"


def obtener_tasa(moneda: str) -> Tasa:
    for fuente in (_desde_criptoya, _desde_referencia):
        r = fuente(moneda)
        if r:
            t, nombre = r
            if t.en_vivo:
                try:
                    _registrar(t, nombre)
                except Exception:  # guardar el historial nunca debe tumbar una cotización
                    log.exception("No se pudo registrar la tasa de %s", moneda)
            return t
    ultima = TasaCambio.objects.filter(moneda_id=moneda, vigente_desde__lte=timezone.now()).order_by("-vigente_desde").first()
    if ultima:
        return Tasa(moneda=moneda, referencia=ultima.unidades_por_usd, conversion=ultima.unidades_por_usd * (1 - SPREAD_SIN_MERCADO),
                    fuente=f"Última tasa guardada ({ultima.fuente})", actualizada=ultima.vigente_desde, en_vivo=False)
    return tasa_respaldo(moneda)
