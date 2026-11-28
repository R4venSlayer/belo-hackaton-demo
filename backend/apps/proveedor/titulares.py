"""Consulta de titularidad y estado de las redes del proveedor sandbox.

No son tablas del modelo de datos: representan servicios externos. En producción, la titularidad la
responde cada red (DICT de Pix, consulta de CBU/CVU, directorio Bre-B…) y el estado, un monitor.
- Titulares: apps/proveedor/sandbox/titulares.csv (pais, clave normalizada, titular, institucion)
- Claves Pix CNPJ: registro público de empresas (BrasilAPI)
- Estado de redes: variable REDES_ESTADO, p. ej. "CO:degradado,BR:caido"
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from apps.envios.dominio.destinatario import Titular

from .integraciones.bancos import empresa_por_cnpj
from .integraciones.http import ServicioNoDisponible

ARCHIVO_TITULARES = Path(__file__).resolve().parent / "sandbox" / "titulares.csv"


@lru_cache(maxsize=1)
def _registro() -> dict[tuple[str, str], Titular]:
    with ARCHIVO_TITULARES.open(encoding="utf-8", newline="") as f:
        return {(r["pais"], r["clave"].lower()): Titular(r["titular"], r["institucion"]) for r in csv.DictReader(f)}


def buscar_en_registro(pais: str, clave: str) -> Titular | None:
    return _registro().get((pais, str(clave or "").lower()))


def buscar_titular(pais: str, clave: str) -> Titular | None:
    """Registro sandbox y, para claves Pix CNPJ, el registro público de empresas."""
    t = buscar_en_registro(pais, clave)
    if t is None and pais == "BR" and re.fullmatch(r"\d{14}", clave or ""):
        return _empresa_brasil(clave)
    return t


def estado_red(pais: str) -> str:
    for par in (settings.REDES_ESTADO or "").split(","):
        codigo, _, estado = par.strip().partition(":")
        if codigo.upper() == pais and estado in ("ok", "degradado", "caido"):
            return estado
    return "ok"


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
