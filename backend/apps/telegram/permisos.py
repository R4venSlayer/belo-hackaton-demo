"""Autenticación del bot: valida X-Service-Key y resuelve el usuario por X-Chat-Id."""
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
        chat_id = request.headers.get("X-Chat-Id")
        request.usuario_bot = (
            Usuario.objects.filter(telegram_chat_id=chat_id).first()
            if chat_id and chat_id.lstrip("-").isdigit()
            else None
        )
        return True
