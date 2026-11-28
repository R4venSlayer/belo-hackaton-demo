"""Libro contable: única puerta para cambiar saldos. Cada cambio deja un Movimiento."""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Cuenta

from .models import Movimiento


class SaldoInsuficiente(ErrorNegocio):
    status_code = 409
    default_code = "saldo_insuficiente"
    default_detail = "No tienes saldo suficiente para este envío."


@transaction.atomic
def mover(cuenta: Cuenta, monto: Decimal, tipo: str, envio=None, descripcion: str = "") -> Movimiento:
    """Suma (monto > 0) o resta (monto < 0) al saldo, bloqueando la fila mientras dura la transacción."""
    monto = Decimal(monto).quantize(Decimal("0.01"))
    c = Cuenta.objects.select_for_update().get(pk=cuenta.pk)
    nuevo = c.saldo + monto
    if nuevo < 0:
        raise SaldoInsuficiente()
    c.saldo = nuevo
    c.save(update_fields=["saldo", "actualizada"])
    cuenta.saldo = nuevo
    return Movimiento.objects.create(
        cuenta=c, tipo=tipo, monto=monto, saldo_resultante=nuevo, envio=envio, descripcion=descripcion[:200]
    )
