"""Manejador de excepciones de DRF con formato uniforme {"error", "mensaje"}."""
from rest_framework.views import exception_handler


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

    respuesta.data = {"error": codigo, "mensaje": mensaje}
    return respuesta
