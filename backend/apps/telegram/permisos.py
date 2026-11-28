"""Autenticación del bot: valida X-Service-Key y toma el chat de X-Chat-Id.

Resolver el usuario a partir del chat (tabla vinculo_telegram del esquema mandale)
queda para cuando existan esas tablas y sus modelos (managed = False).
"""
import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class EsBot(BasePermission):
    message = "Clave de servicio inválida."

    def has_permission(self, request, view):
        clave = request.headers.get("X-Service-Key", "")
        if not settings.SERVICE_KEY or not hmac.compare_digest(clave, settings.SERVICE_KEY):
            return False
        chat_id = request.headers.get("X-Chat-Id", "")
        request.chat_id = int(chat_id) if chat_id.lstrip("-").isdigit() else None
        return True
