from decimal import Decimal

from rest_framework import serializers

from apps.operaciones.models import Operacion
from apps.riesgo.reglas import PROPOSITOS


class CotizarEntrada(serializers.Serializer):
    destinatario_id = serializers.UUIDField()
    monto = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)
    modo = serializers.ChoiceField(choices=["envia", "recibe"], default="envia")
    # M3 (docs/PLAN_MULTIMONEDA.md): cuenta desde la que se paga. Con "envia", monto está en esa moneda.
    moneda_origen = serializers.CharField(max_length=4, required=False, default="USD")

    def validate_moneda_origen(self, valor):
        return valor.upper()


class SenalesEntrada(serializers.Serializer):
    pego_cuenta = serializers.BooleanField(required=False, default=False)
    cambios_pestana = serializers.IntegerField(required=False, default=0, min_value=0, max_value=1000)


class EvaluarEntrada(serializers.Serializer):
    destinatario_id = serializers.UUIDField()
    # Sin moneda_origen (o con USD): monto_usd, como siempre. Con otra moneda: monto_origen en esa moneda (M3).
    monto_usd = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False,
                                         required=False, default=None)
    moneda_origen = serializers.CharField(max_length=4, required=False, default="USD")
    monto_origen = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"),
                                            coerce_to_string=False, required=False, default=None)
    ruta = serializers.ChoiceField(choices=Operacion.Ruta.choices, required=False, allow_null=True, default=None)
    recargar = serializers.BooleanField(required=False, default=False)
    mensaje = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    senales = SenalesEntrada(required=False, default=dict)
    clave_idempotencia = serializers.CharField(max_length=64)

    def validate(self, datos):
        datos["moneda_origen"] = datos["moneda_origen"].upper()
        if datos["moneda_origen"] == "USD":
            if datos["monto_usd"] is None and datos["monto_origen"] is None:
                raise serializers.ValidationError({"monto_usd": ["Indica el monto."]})
        elif datos["monto_origen"] is None:
            raise serializers.ValidationError({"monto_origen": ["Indica el monto en la moneda de origen."]})
        return datos


class PropositoEntrada(serializers.Serializer):
    proposito = serializers.ChoiceField(choices=PROPOSITOS)


class ClaveEntrada(serializers.Serializer):
    clave_idempotencia = serializers.CharField(max_length=64)


class ParcialEntrada(serializers.Serializer):
    monto_usd = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)
    clave_idempotencia = serializers.CharField(max_length=64)


class ConversionEntrada(serializers.Serializer):
    """§7.11: monto en la moneda "desde"."""
    desde = serializers.CharField(max_length=4)
    hacia = serializers.CharField(max_length=4)
    monto = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)


class ConversionConfirmarEntrada(ConversionEntrada):
    clave_idempotencia = serializers.CharField(max_length=64)
