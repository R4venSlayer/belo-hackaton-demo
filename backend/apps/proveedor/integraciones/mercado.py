"""Precios de mercado del dólar digital y tasas de referencia.

- CriptoYa (criptoya.com/api/usdt/{fiat}/1): precio de compra/venta de USDT en cada exchange de la región.
  conversion = mejor precio neto de venta (totalBid, incluye comisiones); referencia = mediana del precio medio.
- ExchangeRate-API (open.er-api.com/v6/latest/USD): tasa de referencia si CriptoYa no responde.
- DolarApi (dolarapi.com/v1/dolares): cotizaciones del dólar en Argentina (oficial, blue, MEP, cripto…).
- datos.gov.co (32sa-8pi3): TRM oficial de Colombia.
"""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone as tz
from decimal import Decimal

from .http import ServicioNoDisponible, con_cache, obtener_json

MAX_ANTIGUEDAD_S = 6 * 3600  # precios de exchanges más viejos que esto se descartan


def _dec(x) -> Decimal:
    return Decimal(str(x))


def resumir_criptoya(datos: dict, ahora: float | None = None) -> dict | None:
    """Resume la respuesta de CriptoYa: {referencia, conversion, mejor, exchanges, actualizada}."""
    ahora = ahora or time.time()
    filas = []
    for nombre, p in (datos or {}).items():
        if not isinstance(p, dict):
            continue
        ask, bid, total_bid, t = p.get("ask") or 0, p.get("bid") or 0, p.get("totalBid") or 0, p.get("time") or 0
        if ask <= 0 or bid <= 0 or total_bid <= 0 or ask < bid or (t and ahora - t > MAX_ANTIGUEDAD_S):
            continue
        filas.append((nombre, _dec(ask), _dec(bid), _dec(total_bid), t))
    if not filas:
        return None
    medios = [(a + b) / 2 for _, a, b, _, _ in filas]
    referencia = _dec(statistics.median(medios))
    # Un exchange con un precio fuera de mercado no puede definir la cotización: se ignoran los que se
    # alejan más de 5 % de la mediana, y la conversión nunca supera la referencia.
    mediana_bid = _dec(statistics.median(f[3] for f in filas))
    sanos = [f for f in filas if abs(f[3] - mediana_bid) <= mediana_bid * Decimal("0.05")] or filas
    mejor = max(sanos, key=lambda f: f[3])
    mejor = (mejor[0], mejor[1], mejor[2], min(mejor[3], referencia), mejor[4])
    return {
        "referencia": str(referencia.quantize(Decimal("0.0001"))),
        "conversion": str(mejor[3].quantize(Decimal("0.0001"))),
        "mejor": mejor[0],
        "exchanges": len(sanos),
        "actualizada": datetime.fromtimestamp(max(f[4] for f in filas) or ahora, tz.utc).isoformat(),
    }


def usdt(moneda: str) -> tuple[dict | None, bool]:
    """USDT es el dólar digital del modelo de datos (moneda USDT)."""
    return con_cache(f"criptoya:usdt:{moneda}", 60, lambda: resumir_criptoya(obtener_json(f"https://criptoya.com/api/usdt/{moneda.lower()}/1")))


def referencias_usd() -> tuple[dict | None, bool]:
    def cargar():
        d = obtener_json("https://open.er-api.com/v6/latest/USD")
        if not d or d.get("result") != "success":
            raise ServicioNoDisponible("open.er-api.com: respuesta inválida")
        return {
            "tasas": {k: str(v) for k, v in d["rates"].items() if k in ("ARS", "BOB", "BRL", "CLP", "COP", "PEN")},
            "actualizada": datetime.fromtimestamp(d["time_last_update_unix"], tz.utc).isoformat(),
        }

    return con_cache("erapi:USD", 3600, cargar)


def dolares_argentina() -> tuple[list | None, bool]:
    def cargar():
        d = obtener_json("https://dolarapi.com/v1/dolares")
        if not isinstance(d, list):
            raise ServicioNoDisponible("dolarapi.com: respuesta inválida")
        return [
            {"casa": x.get("casa"), "nombre": x.get("nombre"), "compra": x.get("compra"), "venta": x.get("venta"), "actualizada": x.get("fechaActualizacion")}
            for x in d if x.get("venta")
        ]

    return con_cache("dolarapi:AR", 300, cargar)


def trm_colombia() -> tuple[dict | None, bool]:
    def cargar():
        d = obtener_json("https://www.datos.gov.co/resource/32sa-8pi3.json", {"$limit": 1, "$order": "vigenciadesde DESC"})
        if not d:
            raise ServicioNoDisponible("datos.gov.co: sin TRM")
        return {"valor": d[0]["valor"], "desde": d[0]["vigenciadesde"][:10], "hasta": d[0]["vigenciahasta"][:10]}

    return con_cache("trm:CO", 3600, cargar)
