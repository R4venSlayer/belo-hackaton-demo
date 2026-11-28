"""Permisos para vistas que acepta el bot."""
from rest_framework.permissions import BasePermission

from .autenticacion import es_bot


class EsBot(BasePermission):
    """Solo el bot (X-Service-Key válida), esté o no vinculado el chat."""

    message = "Clave de servicio inválida."

    def has_permission(self, request, view):
        return es_bot(request)


class EsBotOUsuario(BasePermission):
    """El bot (vinculado o no, según la vista) o una persona con sesión."""

    def has_permission(self, request, view):
        return es_bot(request) or bool(request.user and request.user.is_authenticated)
