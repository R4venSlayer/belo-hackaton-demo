"""Cliente HTTP común y caché con respaldo para servicios externos.

- Timeout corto: un tercero lento no puede colgar un envío.
- Caché en dos niveles: valor fresco (TTL corto) y "último bueno" (TTL largo) para cuando el servicio cae.
"""
from __future__ import annotations

import logging
from typing import Any, Callable

import httpx
from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)

USER_AGENT = "Mandale-prototipo/0.2 (+https://github.com/R4venSlayer/belo-hackaton-demo)"


class ServicioNoDisponible(Exception):
    pass


def obtener_json(url: str, params: dict | None = None) -> Any:
    if settings.INTEGRACIONES_OFFLINE:
        raise ServicioNoDisponible("Integraciones desactivadas (INTEGRACIONES_OFFLINE=true)")
    try:
        r = httpx.get(url, params=params, timeout=settings.INTEGRACIONES_TIMEOUT, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    except httpx.HTTPError as e:
        raise ServicioNoDisponible(f"{url}: {type(e).__name__}") from e
    if r.status_code == 404:
        return None
    if r.status_code >= 400:
        raise ServicioNoDisponible(f"{url}: HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise ServicioNoDisponible(f"{url}: respuesta no es JSON") from e


def con_cache(clave: str, ttl: int, cargar: Callable[[], Any], ttl_respaldo: int = 7 * 24 * 3600) -> tuple[Any, bool]:
    """Devuelve (valor, fresco). Si el servicio falla, devuelve el último valor bueno y fresco=False.

    Lanza ServicioNoDisponible solo si nunca hubo un valor bueno.
    """
    valor = cache.get(f"ext:{clave}")
    if valor is not None:
        return valor, True
    try:
        valor = cargar()
    except ServicioNoDisponible as e:
        previo = cache.get(f"ext:ultimo:{clave}")
        log.warning("Servicio externo no disponible (%s); %s", e, "uso el último valor" if previo is not None else "sin respaldo")
        if previo is None:
            raise
        return previo, False
    if valor is None:
        return None, True
    cache.set(f"ext:{clave}", valor, ttl)
    cache.set(f"ext:ultimo:{clave}", valor, ttl_respaldo)
    return valor, True
