"""Manejador de excepciones de DRF con el formato de docs/contratos_api.md §3:

    {"error": "<codigo>", "mensaje": "<texto en español>", "detalles": {...}}   # detalles opcional
"""
from rest_framework.exceptions import APIException, ValidationError


# Códigos genéricos de DRF -> códigos del contrato
EQUIVALENCIAS = {
    "not_authenticated": "no_autorizado",
    "authentication_failed": "no_autorizado",
    "token_not_valid": "no_autorizado",
    "permission_denied": "prohibido",
    "not_found": "no_encontrado",
    "throttled": "demasiados_intentos",
}


class ErrorNegocio(APIException):
    """Error del contrato con código propio y `detalles` opcionales (números, listas, fechas)."""

    status_code = 409
    default_code = "error"

    def __init__(self, detail=None, code: str | None = None, detalles: dict | None = None, status: int | None = None):
        super().__init__(detail or self.default_detail, code or self.default_code)
        self.codigo = code or self.default_code
        self.detalles = detalles
        if status:
            self.status_code = status


def manejador(exc, context):
    from rest_framework.views import exception_handler

    respuesta = exception_handler(exc, context)
    if respuesta is None:
        return None  # error no controlado: Django responde 500

    if isinstance(exc, ValidationError):
        respuesta.data = {"error": "datos_invalidos",
                          "mensaje": "Revisa los datos enviados.",
                          "detalles": respuesta.data}
        return respuesta

    # Un código propio (raise ...(code="saldo_insuficiente")) tiene prioridad sobre el genérico
    codigo = getattr(exc, "codigo", None)
    if codigo is None:
        codigos = exc.get_codes() if hasattr(exc, "get_codes") else None
        codigo = codigos if isinstance(codigos, str) else getattr(exc, "default_code", "error")
    codigo = EQUIVALENCIAS.get(codigo, codigo)

    detalle = respuesta.data
    mensaje = str(detalle.get("detail", "")) if isinstance(detalle, dict) else str(detalle)
    datos = {"error": codigo, "mensaje": mensaje}
    if getattr(exc, "detalles", None):
        datos["detalles"] = exc.detalles
    respuesta.data = datos
    return respuesta


# --- Errores fuera de DRF (docs/DECISIONES.md S2) ----------------------------------------------
# Una ruta que no existe o una excepción no controlada no pasan por el manejador de DRF: Django
# usa handler404 y handler500 (config/urls.py). Bajo /api responden con el formato del contrato;
# fuera de /api (por ejemplo /admin) se mantiene la respuesta normal de Django.
from django.http import JsonResponse  # noqa: E402
from django.views import defaults  # noqa: E402


def _es_api(request) -> bool:
    return request.path == "/api" or request.path.startswith("/api/")


def no_encontrado(request, exception=None):
    if _es_api(request):
        return JsonResponse({"error": "no_encontrado", "mensaje": "El recurso no existe."}, status=404)
    return defaults.page_not_found(request, exception)


def error_interno(request):
    # Nunca incluye la traza, montos ni datos de la persona
    if _es_api(request):
        return JsonResponse({"error": "error_interno", "mensaje": "Ocurrió un error. Intenta de nuevo."},
                            status=500)
    return defaults.server_error(request)
