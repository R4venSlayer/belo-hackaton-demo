"""Autenticación del bot (docs/contratos_api.md §2.3): X-Service-Key + X-Chat-Id.

- Sin X-Service-Key: devuelve None y DRF prueba la siguiente clase (o responde 401).
- Clave incorrecta: 401 no_autorizado.
- Clave correcta: request.user es un ServicioBot con el chat_id del encabezado.
  Traducir el chat a la persona vinculada (tabla vinculo_telegram) y responder
  403 no_vinculado en /api/me/* queda para cuando existan esas tablas.
"""
import hmac

from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class ServicioBot:
    """Principal del bot. No es un usuario de Django."""

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False

    def __init__(self, chat_id: int | None):
        self.chat_id = chat_id

    def __str__(self):
        return "servicio-bot"


class ClaveServicio(BaseAuthentication):
    def authenticate(self, request):
        clave = request.headers.get("X-Service-Key")
        if clave is None:
            return None
        if not settings.SERVICE_KEY or not hmac.compare_digest(clave, settings.SERVICE_KEY):
            raise AuthenticationFailed("Clave de servicio inválida.", code="no_autorizado")
        chat = request.headers.get("X-Chat-Id", "")
        chat_id = int(chat) if chat.lstrip("-").isdigit() else None
        return ServicioBot(chat_id), None

    def authenticate_header(self, request):
        return "X-Service-Key"
