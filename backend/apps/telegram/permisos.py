"""Autenticación del bot: valida X-Service-Key, toma el chat de X-Chat-Id y resuelve el usuario vinculado.

Hoy el vínculo vive en cuentas.Usuario.telegram_chat_id (tablas de Django). Cuando exista la tabla
vinculo_telegram del esquema mandale, solo cambia la resolución de request.usuario_bot.
"""
import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission

from apps.cuentas.models import Usuario


class EsBot(BasePermission):
    message = "Clave de servicio inválida."

    def has_permission(self, request, view):
        clave = request.headers.get("X-Service-Key", "")
        if not settings.SERVICE_KEY or not hmac.compare_digest(clave, settings.SERVICE_KEY):
            return False
        chat_id = request.headers.get("X-Chat-Id", "")
        request.chat_id = int(chat_id) if chat_id.lstrip("-").isdigit() else None
        request.usuario_bot = (
            Usuario.objects.filter(telegram_chat_id=request.chat_id).first() if request.chat_id is not None else None
        )
        return True
