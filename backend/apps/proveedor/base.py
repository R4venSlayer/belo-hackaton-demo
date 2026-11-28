"""Interfaz de la capa adaptadora del proveedor de envíos.

El resto del sistema solo habla con esta interfaz: cambiar el sandbox por un proveedor regulado
(on/off-ramp de dólares digitales + red local) no toca envíos, riesgo ni frontend.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ResultadoEjecucion:
    exito: bool
    referencia: str
    detalle: str = ""


class Proveedor(ABC):
    @abstractmethod
    def ejecutar(self, envio) -> ResultadoEjecucion:
        """Ejecuta un envío ya debitado del saldo. Si falla, el llamador revierte el débito."""
