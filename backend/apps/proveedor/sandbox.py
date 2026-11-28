"""Proveedor sandbox: liquida envíos sin mover dinero real.

El débito ya quedó en el libro mayor (asiento). Aquí, en producción, se llama al socio de off-ramp
de dólares digitales y a la red local (QR, Pix, Bre-B…) o al banco corresponsal.
"""
from __future__ import annotations

from .base import Proveedor, ResultadoEjecucion
from .titulares import estado_red


class ProveedorSandbox(Proveedor):
    def ejecutar(self, operacion) -> ResultadoEjecucion:
        pais = operacion.destinatario.pais_id
        if operacion.ruta == "dolar_digital_qr" and estado_red(pais) == "caido":
            return ResultadoEjecucion(False, "La red de destino no respondió. No se movió tu plata.")
        return ResultadoEjecucion(True, "Liquidado en el entorno sandbox.")


def proveedor() -> Proveedor:
    return ProveedorSandbox()
