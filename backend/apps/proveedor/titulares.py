"""Búsqueda de titulares: registro sandbox y usuarios internos de Mándale."""
from __future__ import annotations

import re

from apps.cuentas.models import Usuario
from apps.envios.dominio.destinatario import Titular

from .integraciones.bancos import empresa_por_cnpj
from .integraciones.http import ServicioNoDisponible
from .models import EstadoRed, RegistroTitular


def buscar_en_registro(pais: str, clave: str) -> Titular | None:
    reg = RegistroTitular.objects.filter(pais=pais, clave__iexact=clave).select_related("usuario_interno").first()
    if not reg:
        return None
    alias = reg.usuario_interno.alias if reg.usuario_interno else None
    return Titular(nombre=reg.titular, institucion=reg.institucion, usuario_interno=alias)


def buscar_titular(pais: str, clave: str) -> Titular | None:
    """Registro de titulares y, para claves Pix CNPJ, el registro público de empresas."""
    t = buscar_en_registro(pais, clave)
    if t is None and pais == "BR" and re.fullmatch(r"\d{14}", clave or ""):
        return _empresa_brasil(clave)
    return t


def buscar_usuario(alias: str) -> Titular | None:
    u = Usuario.objects.filter(alias__iexact=alias).first()
    return Titular(nombre=u.nombre, institucion="Mándale", usuario_interno=u.alias) if u else None


def estado_red(pais: str) -> str:
    e = EstadoRed.objects.filter(pais=pais).first()
    return e.estado if e else "ok"


def _empresa_brasil(cnpj: str) -> Titular | None:
    """Clave Pix CNPJ: la razón social sale del registro público de empresas (Receita Federal, vía BrasilAPI)."""
    try:
        empresa, _ = empresa_por_cnpj(cnpj)
    except ServicioNoDisponible:
        return None
    if not empresa:
        return None
    situacion = empresa["situacion"].capitalize() or "Sin dato"
    return Titular(nombre=empresa["razao_social"].title(), institucion=f"Empresa · situación {situacion} (Receita Federal vía BrasilAPI)")
