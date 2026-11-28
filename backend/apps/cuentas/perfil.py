from .models import Usuario


def perfil_de(user) -> Usuario:
    """Perfil de Mándale del usuario autenticado. Lo crea si falta (por ejemplo, un superusuario del admin)."""
    perfil = Usuario.objects.filter(user=user).first()
    if perfil is None:
        perfil = Usuario.objects.create(user=user, nombre=user.get_full_name() or user.username)
    return perfil
