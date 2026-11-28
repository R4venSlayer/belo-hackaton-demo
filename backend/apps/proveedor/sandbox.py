"""Proveedor sandbox: liquida envíos sin mover dinero real.

- Ruta "interno": acredita de verdad el saldo del usuario de Mándale que recibe (libro contable interno).
- Ruta "local": genera la referencia de la red de destino; en producción aquí se llama al socio de off-ramp.
"""
from __future__ import annotations

import secrets

from apps.cuentas.models import Usuario
from apps.gestion import libro

from .base import Proveedor, ResultadoEjecucion
from .models import RegistroTitular


def _referencia(prefijo: str) -> str:
    return f"{prefijo}-{secrets.token_hex(5).upper()}"


class ProveedorSandbox(Proveedor):
    def ejecutar(self, envio) -> ResultadoEjecucion:
        if envio.ruta == "interno":
            receptor = self._receptor_interno(envio)
            if receptor is None:
                return ResultadoEjecucion(False, "", "No encontramos la cuenta de Mándale de quien recibe.")
            libro.mover(
                receptor.cuenta("USD"), envio.envia_usd, "recepcion", envio=envio,
                descripcion=f"Recibido de {envio.usuario.nombre}",
            )
            return ResultadoEjecucion(True, _referencia("INT"), "Acreditado al instante en Mándale.")
        return ResultadoEjecucion(True, _referencia("SBX"), "Liquidado en el entorno sandbox.")

    @staticmethod
    def _receptor_interno(envio) -> Usuario | None:
        if envio.tipo_clave == "USUARIO":
            return Usuario.objects.filter(alias=envio.clave).first()
        reg = RegistroTitular.objects.filter(pais=envio.pais, clave=envio.clave).select_related("usuario_interno").first()
        return reg.usuario_interno if reg else None


def proveedor() -> Proveedor:
    return ProveedorSandbox()
