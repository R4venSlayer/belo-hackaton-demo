from rest_framework.exceptions import PermissionDenied

from .models import Usuario


class SinPerfil(PermissionDenied):
    default_code = "sin_perfil"
    default_detail = "Esta cuenta de acceso no tiene un usuario de Mándale."


def perfil_de(user) -> Usuario:
    """Usuario de mandale.usuario del usuario autenticado (auth_user.username = str(usuario.id))."""
    perfil = getattr(user, "_perfil_mandale", None)
    if perfil is None:
        perfil = Usuario.objects.select_related("pais_residencia").filter(id=_uuid(user.username)).first()
        if perfil is None:
            raise SinPerfil()
        user._perfil_mandale = perfil
    return perfil


def _uuid(valor: str):
    import uuid

    try:
        return uuid.UUID(str(valor))
    except ValueError:
        return None
