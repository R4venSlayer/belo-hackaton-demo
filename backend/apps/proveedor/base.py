"""Interfaz de la capa adaptadora del proveedor de envíos."""
from abc import ABC, abstractmethod


class Proveedor(ABC):
    @abstractmethod
    def cotizar(self, monto, moneda_origen: str, moneda_destino: str) -> dict: ...

    @abstractmethod
    def ejecutar(self, envio_id: int) -> dict: ...
