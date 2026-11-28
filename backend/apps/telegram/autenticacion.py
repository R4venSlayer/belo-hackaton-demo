"""Autenticación (docs/contratos_api.md §2).

- PWA: JWT de acceso en `Authorization: Bearer` (AutenticacionJWT). Un token vencido responde
  401 `token_expirado` (para que la PWA renueve); uno inválido, 401 `no_autorizado`.
- Bot: `X-Service-Key` + `X-Chat-Id` (ClaveServicio). Clave incorrecta: 401 `no_autorizado`.
  request.user es un ServicioBot con el chat y, si el chat está vinculado (vinculo_telegram activo),
  la persona. Los endpoints de datos personales responden 403 `no_vinculado` si no lo está.
"""
import hmac

from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import ExpiredTokenError, TokenError
from rest_framework_simplejwt.settings import api_settings

from apps.cuentas.errores import ErrorNegocio


class ServicioBot:
    """Principal del bot. No es un usuario de Django."""

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False
    es_bot = True

    def __init__(self, chat_id: int | None):
        self.chat_id = chat_id
        self._usuario = False  # sin resolver

    @property
    def usuario(self):
        """Persona vinculada a este chat (mandale.usuario) o None."""
        if self._usuario is False:
            from .models import VinculoTelegram

            v = (VinculoTelegram.objects.select_related("usuario__pais_residencia")
                 .filter(chat_id=self.chat_id, activo=True).first()) if self.chat_id is not None else None
            self._usuario = v.usuario if v else None
        return self._usuario

    @property
    def pk(self):
        return f"telegram:{self.chat_id}"

    def __str__(self):
        return "servicio-bot"


def es_bot(user) -> bool:
    return getattr(user, "es_bot", False)


class TokenExpirado(ErrorNegocio):
    status_code = 401
    default_code = "token_expirado"
    default_detail = "La sesión venció. Renueva el acceso y reintenta."


class TokenInvalido(ErrorNegocio):
    status_code = 401
    default_code = "no_autorizado"
    default_detail = "Token de acceso inválido."


class AutenticacionJWT(JWTAuthentication):
    def get_validated_token(self, raw_token):
        for clase in api_settings.AUTH_TOKEN_CLASSES:
            try:
                return clase(raw_token)
            except ExpiredTokenError:
                raise TokenExpirado()
            except TokenError:
                continue
        raise TokenInvalido()


class ClaveServicio(BaseAuthentication):
    def authenticate(self, request):
        clave = request.headers.get("X-Service-Key")
        if clave is None:
            return None
        if not settings.SERVICE_KEY or not hmac.compare_digest(clave, settings.SERVICE_KEY):
            raise AuthenticationFailed("Clave de servicio inválida.", code="no_autorizado")
        chat = request.headers.get("X-Chat-Id", "")
        try:
            valor = int(chat)
            chat_id = valor if -(2**63) <= valor < 2**63 else None
        except ValueError:
            chat_id = None
        return ServicioBot(chat_id), None

    def authenticate_header(self, request):
        return "X-Service-Key"
