"""Verificación del destinatario ANTES de enviar: formato, verificador, typos y nombre del titular.

Las búsquedas en el registro de titulares se inyectan como funciones para mantener este módulo puro.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

from .paises import PAISES
from .validadores import Validacion, candidatos_typo, solo_digitos, validar_clave, verificador_para


@dataclass
class Titular:
    nombre: str
    institucion: str
    usuario_interno: str | None = None  # alias de Mándale si la cuenta es de un usuario de la app


@dataclass
class Aviso:
    codigo: str
    severidad: str  # bloqueo | alto | aviso | info
    texto: str


@dataclass
class Verificacion:
    pais: str
    clave_ingresada: str
    validacion: Validacion
    titular: Titular | None = None
    coincidencia_nombre: str = "sin_dato"  # coincide | parcial | no_coincide | sin_dato
    sugerencia: dict | None = None
    avisos: list[Aviso] = field(default_factory=list)

    @property
    def bloqueada(self) -> bool:
        return any(a.severidad == "bloqueo" for a in self.avisos)


def sin_tildes(s) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn").lower()


def palabras(s) -> list[str]:
    return [w for w in re.split(r"\s+", re.sub(r"[^a-z\s]", " ", sin_tildes(s))) if len(w) > 1]


def comparar_nombres(escrito, titular) -> str:
    t, h = palabras(escrito), palabras(titular)
    if not t or not titular:
        return "sin_dato"
    comunes = [w for w in t if w in h]
    if len(comunes) == len(t) and (len(comunes) >= 2 or len(h) == 1):
        return "coincide"
    return "parcial" if comunes else "no_coincide"


VINCULOS = {
    "mi", "mama", "mami", "madre", "papa", "padre", "hijo", "hija", "hermano", "hermana", "abuela", "abuelo",
    "tia", "tio", "primo", "prima", "amigo", "amiga", "novio", "novia", "esposo", "esposa", "vieja", "viejo",
}


def es_solo_vinculo(nombre) -> bool:
    p = palabras(nombre)
    return bool(p) and all(w in VINCULOS for w in p)


BuscarTitular = Callable[[str, str], Titular | None]  # (pais, clave_normalizada) -> Titular
BuscarUsuario = Callable[[str], Titular | None]  # (alias) -> Titular


def verificar(
    pais: str, clave: str, nombre: str, buscar_titular: BuscarTitular, buscar_usuario: BuscarUsuario,
    buscar_sugerencia: BuscarTitular | None = None,
) -> Verificacion:
    """buscar_sugerencia: búsqueda barata (solo registro local) para probar candidatos de typo sin llamar a terceros."""
    if pais not in PAISES:
        v = Validacion(False, "PAIS", motivo="Elige el país de destino.")
        return Verificacion(pais, clave, v, avisos=[Aviso("PAIS", "bloqueo", "Falta el país de destino.")])

    v = validar_clave(pais, clave)
    r = Verificacion(pais, clave, v)

    if not v.valida:
        r.avisos.append(Aviso("CLAVE_INVALIDA", "bloqueo", v.motivo))
        ver = verificador_para(v.tipo)
        d = solo_digitos(clave)
        if v.error_verificador and ver and len(d) == ver[0]:
            buscar = buscar_sugerencia or buscar_titular
            existentes = [(c, t) for c in candidatos_typo(d, ver[1]) if (t := buscar(pais, c))]
            if len(existentes) == 1:  # solo sugerimos si hay una única cuenta real candidata
                c, t = existentes[0]
                r.sugerencia = {"clave": c, "titular": t.nombre, "institucion": t.institucion}
        return r

    titular = buscar_usuario(v.normalizada) if v.tipo == "USUARIO" else buscar_titular(pais, v.normalizada)
    if not titular:
        if v.tipo == "USUARIO":
            r.avisos.append(Aviso("USUARIO_INEXISTENTE", "bloqueo", "No existe un usuario de Mándale con ese nombre."))
        else:
            r.avisos.append(Aviso("TITULAR_DESCONOCIDO", "aviso", "El formato es correcto, pero no pudimos confirmar el titular. Revisa el dato con la persona antes de enviar."))
        return r

    r.titular = titular
    confirmar = Aviso("CONFIRMAR_TITULAR", "info", f"La cuenta es de {titular.nombre}. Confirma que es la persona a la que le quieres enviar.")
    if es_solo_vinculo(nombre):
        r.avisos.append(confirmar)
        return r

    r.coincidencia_nombre = comparar_nombres(nombre, titular.nombre)
    if r.coincidencia_nombre == "no_coincide":
        r.avisos.append(Aviso("NOMBRE_NO_COINCIDE", "alto", f'Escribiste "{nombre}", pero la cuenta es de {titular.nombre}. Es una de las causas más comunes de estafas y devoluciones.'))
    elif r.coincidencia_nombre == "parcial":
        r.avisos.append(Aviso("NOMBRE_PARCIAL", "aviso", f"La cuenta es de {titular.nombre}. Coincide en parte con lo que escribiste: confirma que es la misma persona."))
    elif r.coincidencia_nombre == "sin_dato":
        r.avisos.append(confirmar)
    return r
