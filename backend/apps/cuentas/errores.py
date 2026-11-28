"""Manejador de excepciones de DRF con formato uniforme {"error", "mensaje", ...datos extra}."""
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class ErrorNegocio(APIException):
    """Error de negocio con datos extra que se devuelven tal cual (números, listas) junto al mensaje."""

    status_code = 409
    default_code = "error_negocio"

    def __init__(self, detail=None, extra: dict | None = None):
        super().__init__(detail)
        self.extra = extra or {}


def manejador(exc, context):
    respuesta = exception_handler(exc, context)
    if respuesta is None:
        return None  # error no controlado: Django responde 500

    codigo = getattr(exc, "default_code", "error")
    detalle = respuesta.data
    if isinstance(detalle, dict) and "detail" in detalle:
        mensaje = str(detalle["detail"])
    elif isinstance(detalle, (dict, list)):
        mensaje = detalle  # errores de validación por campo
    else:
        mensaje = str(detalle)

    respuesta.data = {"error": codigo, "mensaje": mensaje, **getattr(exc, "extra", {})}
    return respuesta
