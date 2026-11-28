from decimal import Decimal

from rest_framework import serializers

from apps.operaciones.models import Operacion
from apps.riesgo.reglas import PROPOSITOS


class CotizarEntrada(serializers.Serializer):
    destinatario_id = serializers.UUIDField()
    monto = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)
    modo = serializers.ChoiceField(choices=["envia", "recibe"], default="envia")


class SenalesEntrada(serializers.Serializer):
    pego_cuenta = serializers.BooleanField(required=False, default=False)
    cambios_pestana = serializers.IntegerField(required=False, default=0, min_value=0, max_value=1000)


class EvaluarEntrada(serializers.Serializer):
    destinatario_id = serializers.UUIDField()
    monto_usd = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)
    ruta = serializers.ChoiceField(choices=Operacion.Ruta.choices, required=False, allow_null=True, default=None)
    recargar = serializers.BooleanField(required=False, default=False)
    mensaje = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    senales = SenalesEntrada(required=False, default=dict)
    clave_idempotencia = serializers.CharField(max_length=64)


class PropositoEntrada(serializers.Serializer):
    proposito = serializers.ChoiceField(choices=PROPOSITOS)


class ClaveEntrada(serializers.Serializer):
    clave_idempotencia = serializers.CharField(max_length=64)


class ParcialEntrada(serializers.Serializer):
    monto_usd = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)
    clave_idempotencia = serializers.CharField(max_length=64)
