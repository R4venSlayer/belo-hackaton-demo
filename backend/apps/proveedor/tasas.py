"""Tasas de conversión del dólar digital (USDT) a moneda local.

- TASAS_EN_VIVO=false (por defecto): la tasa de la base, la misma de v_tasa_vigente (docs/DECISIONES.md D1: la última
  de la serie, sin compararla con la fecha actual). Así las cifras de la demo son siempre las mismas.
- TASAS_EN_VIVO=true: CriptoYa (precio real de USDT por exchange) → ExchangeRate-API (referencia de mercado) → la tasa
  de la base. La cotización indica la fuente y si es en vivo.
- Sin ninguna de las anteriores: valores fijos de respaldo.

Las tasas en vivo **no** se escriben en mandale.tasa_cambio (backend/PLAN.md, A1): se quedan en la caché del
proveedor. Si se guardaran, la última fila de la serie cambiaría el saldo total y el rendimiento de la demo.
"""
from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal

from django.conf import settings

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


def tasa_respaldo(moneda: str) -> Tasa:
    ref, conv = RESPALDO[moneda]
    return Tasa(moneda=moneda, referencia=ref, conversion=conv, fuente="Valor de respaldo", actualizada=None, en_vivo=False)


def _fecha(iso: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(iso) if iso else None
    except ValueError:
        return None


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


def tasa_de_la_base(moneda: str) -> Tasa | None:
    """La última tasa de mandale.tasa_cambio para la moneda (misma regla que v_tasa_vigente, D1)."""
    ultima = TasaCambio.objects.filter(moneda_id=moneda).order_by("-vigente_desde").first()
    if ultima is None:
        return None
    return Tasa(moneda=moneda, referencia=ultima.unidades_por_usd,
                conversion=ultima.unidades_por_usd * (1 - SPREAD_SIN_MERCADO),
                fuente=f"Última tasa guardada ({ultima.fuente})", actualizada=ultima.vigente_desde, en_vivo=False)


def obtener_tasa(moneda: str) -> Tasa:
    if settings.TASAS_EN_VIVO:
        for fuente in (_desde_criptoya, _desde_referencia):
            r = fuente(moneda)
            if r:
                return r[0]  # solo en la caché del proveedor; nunca se guarda en tasa_cambio
    return tasa_de_la_base(moneda) or tasa_respaldo(moneda)
