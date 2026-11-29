"""Reloj de la demo (docs/PLAN_CREDITO_E_INVERSIONES.md §9, decisión 5: comando del equipo, no un endpoint).

Con RELOJ_DEMO="2026-12-18T19:00:00-03:00", la app arranca con el reloj corrido hasta esa hora y sigue avanzando
desde ahí. Así la PWA, el bot y `cerrar_dia` ven la misma fecha: vencimientos, mora, horario de corte y valor cuota.

Solo es para la demo con datos simulados: sin la variable, el reloj es el real. Lo usa todo el código que llama
a django.utils.timezone.now(); los valores por defecto de los modelos y now() de PostgreSQL siguen con la hora
real (solo marcan cuándo se escribió la fila).
"""
from __future__ import annotations

import logging
from datetime import datetime

from django.utils import timezone

log = logging.getLogger(__name__)
_original = timezone.now


def activar(destino: datetime) -> None:
    """Corre el reloj de toda la app hasta `destino`; después sigue avanzando en tiempo real."""
    if destino.tzinfo is None:
        raise ValueError("RELOJ_DEMO necesita zona horaria, por ejemplo 2026-12-18T19:00:00-03:00")
    desfase = destino - _original()
    timezone.now = lambda: _original() + desfase
    log.warning("Reloj de demo activo: la app cree que es %s (desfase %s).", destino.isoformat(), desfase)


def desactivar() -> None:
    timezone.now = _original


def desde_texto(valor: str | None) -> None:
    if valor:
        activar(datetime.fromisoformat(valor))
