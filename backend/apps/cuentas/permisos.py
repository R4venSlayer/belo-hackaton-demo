"""Permisos según la tabla "Quién puede llamar qué" (docs/contratos_api.md §2.4)."""
from rest_framework.permissions import BasePermission

from apps.telegram.autenticacion import es_bot


def _autenticado(request) -> bool:
    return bool(request.user and request.user.is_authenticated)


class SoloPersona(BasePermission):
    """Solo la PWA con token de acceso. El bot recibe 403 prohibido (nunca crea, confirma ni cancela envíos)."""

    message = "Esta operación solo se puede hacer desde la app."
    code = "prohibido"

    def has_permission(self, request, view):
        return _autenticado(request) and not es_bot(request.user)


class PersonaOBotVinculado(BasePermission):
    """PWA o bot. Si es el bot, el chat tiene que estar vinculado (lo exige perfil_de con 403 no_vinculado)."""

    def has_permission(self, request, view):
        return _autenticado(request)


class SoloBot(BasePermission):
    """Solo el bot con clave de servicio, esté o no vinculado el chat."""

    message = "Esta operación es solo para el bot."
    code = "prohibido"

    def has_permission(self, request, view):
        return _autenticado(request) and es_bot(request.user)


class Cualquiera(BasePermission):
    """PWA o bot (con o sin chat vinculado)."""

    def has_permission(self, request, view):
        return _autenticado(request)
