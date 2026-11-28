"""Quién hace la petición (docs/contratos_api.md §2.4)."""
from apps.telegram.autenticacion import es_bot

from .errores import ErrorNegocio
from .models import Usuario


class NoVinculado(ErrorNegocio):
    status_code = 403
    default_code = "no_vinculado"
    default_detail = "Primero vincula tu cuenta desde la app: Ajustes → Vincular Telegram."


class SinPerfil(ErrorNegocio):
    status_code = 404
    default_code = "usuario_no_existe"
    default_detail = "Esta cuenta de acceso no tiene un usuario de Mándale."


def perfil_de(user) -> Usuario:
    """Persona de mandale.usuario: la del token (PWA) o la vinculada al chat (bot)."""
    if es_bot(user):
        if user.usuario is None:
            raise NoVinculado()
        return user.usuario
    perfil = getattr(user, "_perfil_mandale", None)
    if perfil is None:
        perfil = Usuario.objects.select_related("pais_residencia").filter(auth_user_id=user.id).first()
        if perfil is None:
            raise SinPerfil()
        user._perfil_mandale = perfil
    return perfil
