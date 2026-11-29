"""Convertir entre mis cuentas (docs/contratos_api.md §7.11; M7 de docs/PLAN_MULTIMONEDA.md, DM5 y DM6).

Reutiliza el cálculo de M2 (dominio/cotizacion.py) y la única puerta de asientos (apps/operaciones/servicios.py).
Sin evaluación de riesgo: el dinero no sale de la persona. Solo la PWA (el bot recibe 403).
"""
from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Usuario
from apps.operaciones.models import Operacion
from apps.operaciones.servicios import SaldoInsuficiente, asentar

from .dominio.cotizacion import Conversion, convertir, q
from .dominio.paises import MONEDAS
from .servicios import ClaveRepetida, n, tasa_origen


class MenorAlMinimo(ErrorNegocio):
    status_code = 400
    default_code = "datos_invalidos"
    default_detail = "El monto mínimo para convertir es el equivalente a 1 USD."


def _calcular(usuario: Usuario, desde: str, hacia: str, monto: Decimal):
    desde, hacia = desde.upper(), hacia.upper()
    if desde not in MONEDAS or hacia not in MONEDAS:
        raise ValidationError({"moneda": ["Esa moneda no está disponible para convertir."]})
    if desde == hacia:
        raise ValidationError({"hacia": ["Elige una moneda distinta de la de origen."]})
    cuenta = usuario.cuenta_existente(desde)  # 400 si no tiene esa cuenta; nunca la crea
    c = convertir(monto=monto, desde=desde, hacia=hacia, tasa_desde=tasa_origen(desde), tasa_hacia=tasa_origen(hacia))
    if not c.alcanza_minimo:
        raise MenorAlMinimo(f"El mínimo para convertir es {c.minimo_origen} {desde}.",
                            detalles={"minimo_origen": n(c.minimo_origen), "moneda": desde})
    return c, cuenta


def _cuerpo(c: Conversion) -> dict:
    return {"desde": c.desde, "hacia": c.hacia, "monto_origen": n(c.monto_origen), "monto_destino": n(c.monto_destino),
            "tasa_mercado": n(q(c.tasa_mercado, 6)), "tasa_aplicada": n(c.tasa_aplicada_ref),
            "monto_usd": n(c.monto_usd), "cambio_usd": n(c.cambio_usd)}


def cotizar(usuario: Usuario, *, desde: str, hacia: str, monto: Decimal) -> dict:
    c, cuenta = _calcular(usuario, desde, hacia, monto)
    return {**_cuerpo(c), "saldo_origen": n(cuenta.saldo), "minimo_origen": n(c.minimo_origen)}


def _saldos(usuario: Usuario) -> dict:
    return {x.moneda_id: n(x.saldo) for x in usuario.cuentas.order_by("moneda")}


def _resultado(op: Operacion) -> dict:
    c = convertir(monto=op.monto_origen, desde=op.moneda_origen_id, hacia=op.moneda_destino_id,
                  tasa_desde=tasa_origen(op.moneda_origen_id), tasa_hacia=tasa_origen(op.moneda_destino_id))
    cuerpo = _cuerpo(c)
    # Lo guardado manda sobre el recálculo: la operación ya ocurrió
    cuerpo.update(monto_origen=n(op.monto_origen), monto_destino=n(op.monto_destino), monto_usd=n(op.monto_usd),
                  tasa_aplicada=n(op.tasa_aplicada))
    return {"operacion_id": str(op.id), **cuerpo, "saldos": _saldos(op.usuario)}


@transaction.atomic
def convertir_cuentas(usuario: Usuario, *, desde: str, hacia: str, monto: Decimal, clave_idempotencia: str) -> dict:
    Usuario.objects.select_for_update().only("pk").get(pk=usuario.pk)  # una conversión a la vez por persona
    c, cuenta = _calcular(usuario, desde, hacia, monto)
    previa = Operacion.objects.filter(usuario=usuario, clave_idempotencia=clave_idempotencia).first()
    if previa:
        misma = (previa.tipo == "conversion" and previa.moneda_origen_id == c.desde
                 and previa.moneda_destino_id == c.hacia and previa.monto_origen == c.monto_origen)
        if not misma:
            raise ClaveRepetida()
        return _resultado(previa)
    if cuenta.saldo < c.monto_origen:
        faltan = c.monto_origen - cuenta.saldo
        raise SaldoInsuficiente(detalles={"faltan": n(faltan), "moneda": c.desde,
                                          "faltan_usd": n(q(faltan / tasa_origen(c.desde), 2, ROUND_CEILING))})
    ahora = timezone.now()
    op = Operacion.objects.create(
        usuario=usuario, tipo="conversion", estado="completada", monto_origen=c.monto_origen, moneda_origen_id=c.desde,
        monto_destino=c.monto_destino, moneda_destino_id=c.hacia, monto_usd=c.monto_usd,
        tasa_aplicada=c.tasa_aplicada_ref, comision_usd=Decimal("0"), categoria_id="conversiones",
        descripcion=f"Conversión {c.desde} → {c.hacia}", clave_idempotencia=clave_idempotencia, fecha=ahora,
        completada_en=ahora,
    )
    asentar(op, cuenta, -c.monto_origen)
    asentar(op, usuario.cuenta(c.hacia), c.monto_destino)  # la cuenta de destino se crea si no existe
    op.refresh_from_db()
    return _resultado(op)
