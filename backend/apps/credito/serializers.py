from decimal import Decimal

from rest_framework import serializers

MONTO = dict(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)


class SimularEntrada(serializers.Serializer):
    monto = serializers.DecimalField(**MONTO)
    plazo_meses = serializers.IntegerField(min_value=1, max_value=60)


class OfertaEntrada(SimularEntrada):
    clave_idempotencia = serializers.CharField(max_length=64)


class AceptarEntrada(serializers.Serializer):
    acepta_terminos = serializers.BooleanField()
    clave_idempotencia = serializers.CharField(max_length=64)


class PagarEntrada(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=["cuota", "adelanto", "total"])
    monto = serializers.DecimalField(required=False, allow_null=True, default=None, **MONTO)
    clave_idempotencia = serializers.CharField(max_length=64)

    def validate(self, datos):
        if datos["tipo"] == "adelanto" and datos.get("monto") is None:
            raise serializers.ValidationError({"monto": ["El adelanto necesita un monto."]})
        return datos


class ClaveEntrada(serializers.Serializer):
    clave_idempotencia = serializers.CharField(max_length=64)


class DebitoEntrada(serializers.Serializer):
    debito_automatico = serializers.BooleanField()
