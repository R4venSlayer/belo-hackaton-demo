"""Libreta de destinatarios (docs/contratos_api.md §6).

- El identificador completo solo se usa al crear: se valida (dígito verificador por país), se consulta el
  titular en el proveedor y se guardan solo `identificador_enmascarado` y `identificador_hash`.
- `pego_identificador` se recuerda para la señal R9 del primer envío. El modelo de datos no tiene una columna
  para eso: se guarda en la caché del servidor por 30 días (ver backend/PENDIENTES.md).
"""
from __future__ import annotations

import hashlib

from django.core.cache import cache
from django.db.models import Exists, OuterRef
from rest_framework.exceptions import ValidationError

from apps.envios.dominio.destinatario import verificar
from apps.envios.dominio.paises import PAISES
from apps.proveedor.integraciones.bancos import banco_por_clave
from apps.proveedor.titulares import buscar_en_registro, buscar_titular

from .models import Destinatario, Usuario

TTL_PEGO = 30 * 24 * 3600


def hash_identificador(normalizado: str) -> str:
    """Igual que ml/generar_datos.py: SHA-256 del identificador normalizado."""
    return hashlib.sha256(normalizado.encode()).hexdigest()


def enmascarar(normalizado: str) -> str:
    return f"•••• {normalizado[-4:]}"


def clave_pego(destinatario_id) -> str:
    return f"destinatario:pego:{destinatario_id}"


def dict_destinatario(d: Destinatario, conocido: bool) -> dict:
    return {
        "id": str(d.id), "nombre": d.nombre, "pais": d.pais_id, "moneda": d.moneda_id, "relacion": d.relacion,
        "metodo": d.metodo, "identificador": d.identificador_enmascarado, "fecha_alta": d.fecha_alta,
        "conocido": conocido, "estado": d.estado,
    }


def _con_conocido(qs):
    from apps.operaciones.models import Operacion

    return qs.annotate(conocido=Exists(Operacion.objects.filter(
        destinatario=OuterRef("pk"), tipo="envio", estado="completada")))


def listar(usuario: Usuario) -> list[dict]:
    qs = _con_conocido(Destinatario.objects.filter(usuario=usuario).exclude(estado="bloqueado").order_by("nombre"))
    return [dict_destinatario(d, d.conocido) for d in qs]


def crear(usuario: Usuario, *, nombre, pais, relacion, metodo, identificador, pego_identificador) -> tuple[dict, bool]:
    if metodo == "qr":
        # Contenido de un QR (p. ej. QR interoperable de Bolivia): no hay verificador; se guarda su hash.
        normalizado = identificador.strip()
        verificacion = None
    else:
        v = verificar(pais, identificador, nombre, buscar_titular, buscar_en_registro)
        if not v.validacion.valida:
            detalles = {"identificador": [v.validacion.motivo]}
            if v.sugerencia:
                sugerencia = dict(v.sugerencia)
                sugerencia["identificador"] = sugerencia.pop("clave")
                detalles["sugerencia"] = sugerencia
            raise ValidationError(detalles)
        normalizado = v.validacion.normalizada
        verificacion = {
            "titular": v.titular.nombre if v.titular else None,
            "institucion": v.titular.institucion if v.titular else None,
            "banco": banco_por_clave(pais, v.validacion.tipo, normalizado),
            "coincidencia_nombre": v.coincidencia_nombre,
            "avisos": [{"codigo": a.codigo, "severidad": a.severidad, "texto": a.texto} for a in v.avisos],
        }

    h = hash_identificador(normalizado)
    existente = _con_conocido(Destinatario.objects.filter(usuario=usuario, pais_id=pais, identificador_hash=h)).first()
    if existente:
        datos = dict_destinatario(existente, existente.conocido)
        creado = False
    else:
        d = Destinatario.objects.create(
            usuario=usuario, nombre=nombre.strip(), pais_id=pais, moneda_id=PAISES[pais]["moneda"], relacion=relacion,
            metodo=metodo, identificador_enmascarado=enmascarar(normalizado), identificador_hash=h,
        )
        d.refresh_from_db()
        datos = dict_destinatario(d, False)
        creado = True
        if pego_identificador:
            cache.set(clave_pego(d.id), True, TTL_PEGO)
    if verificacion:
        datos["verificacion"] = verificacion  # campo opcional: lo que respondió la consulta de titularidad
    return datos, creado
