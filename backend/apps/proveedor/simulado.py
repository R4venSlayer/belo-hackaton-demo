"""Proveedor simulado para la demo."""
from .base import Proveedor


class ProveedorSimulado(Proveedor):
    def cotizar(self, monto, moneda_origen, moneda_destino):
        return {"monto": monto, "origen": moneda_origen, "destino": moneda_destino, "tasa": 1.0}

    def ejecutar(self, envio_id):
        return {"envio_id": envio_id, "estado": "ejecutado"}
