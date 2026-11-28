"""Búsqueda de titulares: registro sandbox y usuarios internos de Mándale."""
from __future__ import annotations

from apps.cuentas.models import Usuario
from apps.envios.dominio.destinatario import Titular

from .models import EstadoRed, RegistroTitular


def buscar_titular(pais: str, clave: str) -> Titular | None:
    reg = RegistroTitular.objects.filter(pais=pais, clave__iexact=clave).select_related("usuario_interno").first()
    if not reg:
        return None
    alias = reg.usuario_interno.alias if reg.usuario_interno else None
    return Titular(nombre=reg.titular, institucion=reg.institucion, usuario_interno=alias)


def buscar_usuario(alias: str) -> Titular | None:
    u = Usuario.objects.filter(alias__iexact=alias).first()
    return Titular(nombre=u.nombre, institucion="Mándale", usuario_interno=u.alias) if u else None


def estado_red(pais: str) -> str:
    e = EstadoRed.objects.filter(pais=pais).first()
    return e.estado if e else "ok"
