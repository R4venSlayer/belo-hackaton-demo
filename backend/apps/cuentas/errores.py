"""Manejador de excepciones de DRF con el formato de docs/contratos_api.md §3:

    {"error": "<codigo>", "mensaje": "<texto en español>", "detalles": {...}}   # detalles opcional
"""
from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler

# Códigos genéricos de DRF -> códigos del contrato
EQUIVALENCIAS = {
    "not_authenticated": "no_autorizado",
    "authentication_failed": "no_autorizado",
    "permission_denied": "prohibido",
    "not_found": "no_encontrado",
    "throttled": "demasiados_intentos",
}


def manejador(exc, context):
    respuesta = exception_handler(exc, context)
    if respuesta is None:
        return None  # error no controlado: Django responde 500

    if isinstance(exc, ValidationError):
        respuesta.data = {"error": "datos_invalidos",
                          "mensaje": "Revisa los datos enviados.",
                          "detalles": respuesta.data}
        return respuesta

    # Un código propio (raise ...(code="saldo_insuficiente")) tiene prioridad sobre el genérico
    codigos = exc.get_codes() if hasattr(exc, "get_codes") else None
    codigo = codigos if isinstance(codigos, str) else getattr(exc, "default_code", "error")
    codigo = EQUIVALENCIAS.get(codigo, codigo)

    detalle = respuesta.data
    mensaje = str(detalle.get("detail", "")) if isinstance(detalle, dict) else str(detalle)
    respuesta.data = {"error": codigo, "mensaje": mensaje}
    return respuesta
