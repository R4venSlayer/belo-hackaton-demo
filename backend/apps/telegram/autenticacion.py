"""Autenticación del bot (bot/PLAN.md §5): X-Service-Key + X-Chat-Id.

- Sin X-Service-Key: no es el bot → sigue la autenticación por sesión de la app.
- Clave inválida: 403.
- Chat vinculado (vinculo_telegram activo): la petición actúa como ese usuario.
- Chat no vinculado: 403 {"error": "no_vinculado"}, salvo en vistas con permite_bot_sin_vincular = True
  (vincular el chat y analizar un mensaje sospechoso, que protege también a quien no tiene cuenta).
"""
import hmac

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException, AuthenticationFailed

from .models import VinculoTelegram


class NoVinculado(APIException):
    status_code = 403
    default_code = "no_vinculado"
    default_detail = "Primero vincula tu cuenta desde la app: Ajustes → Vincular Telegram."


class ClaveServicioInvalida(AuthenticationFailed):
    status_code = 403
    default_code = "clave_servicio_invalida"
    default_detail = "Clave de servicio inválida."


def chat_id_de(request) -> int | None:
    valor = request.headers.get("X-Chat-Id", "")
    return int(valor) if valor.lstrip("-").isdigit() else None


def es_bot(request) -> bool:
    return getattr(request, "_es_bot", False)


class AutenticacionBot(BaseAuthentication):
    def authenticate(self, request):
        clave = request.headers.get("X-Service-Key")
        if clave is None:
            return None
        if not settings.SERVICE_KEY or not hmac.compare_digest(clave, settings.SERVICE_KEY):
            raise ClaveServicioInvalida()
        request._request._es_bot = True
        request._es_bot = True
        chat = chat_id_de(request)
        vinculo = VinculoTelegram.objects.filter(chat_id=chat, activo=True).first() if chat is not None else None
        if vinculo is None:
            vista = request.parser_context.get("view") if request.parser_context else None
            if getattr(vista, "permite_bot_sin_vincular", False):
                return None
            raise NoVinculado()
        User = get_user_model()
        user = User.objects.filter(username=str(vinculo.usuario_id)).first()
        if user is None:
            user = User(username=str(vinculo.usuario_id))
            user.set_unusable_password()
            user.save()
        return user, "bot"

    def authenticate_header(self, request):
        return None
