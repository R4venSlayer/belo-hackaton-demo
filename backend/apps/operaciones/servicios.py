"""Única puerta para crear operaciones y asientos (docs/modelo_datos.md §5).

El saldo de la cuenta lo actualiza el trigger fn_aplicar_asiento: aquí nunca se escribe cuenta.saldo.
Operación, asientos y saldo van en una sola transacción.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Cuenta, Usuario

from .models import Asiento, Operacion

SEIS = Decimal("0.000001")


class SaldoInsuficiente(ErrorNegocio):
    status_code = 409
    default_code = "saldo_insuficiente"
    default_detail = "No tienes saldo suficiente para esta operación."


def asentar(operacion: Operacion, cuenta: Cuenta, monto: Decimal) -> Asiento:
    """Inserta un asiento con signo. El trigger bloquea la cuenta, calcula el saldo y rechaza negativos."""
    try:
        with transaction.atomic():
            asiento = Asiento.objects.create(operacion=operacion, cuenta=cuenta, monto=Decimal(monto).quantize(SEIS))
    except DatabaseError as e:
        if "saldo_insuficiente" in str(e):
            raise SaldoInsuficiente() from e
        raise
    asiento.refresh_from_db(fields=["saldo_resultante"])
    return asiento


def recargar(usuario: Usuario, monto: Decimal, moneda: str, monto_usd: Decimal, descripcion: str) -> Operacion:
    """Recarga de fondos desde fuera (§3.7): +monto en la cuenta de esa moneda."""
    ahora = timezone.now()
    with transaction.atomic():
        op = Operacion.objects.create(
            id=uuid.uuid4(), usuario=usuario, tipo="recarga", estado="completada", monto_origen=monto,
            moneda_origen_id=moneda, monto_usd=monto_usd, comision_usd=Decimal("0"), descripcion=descripcion[:200],
            clave_idempotencia=f"recarga-{uuid.uuid4()}", fecha=ahora, completada_en=ahora,
        )
        asentar(op, usuario.cuenta_o_crear(moneda), monto)  # acredita: puede abrir la cuenta
    return op
