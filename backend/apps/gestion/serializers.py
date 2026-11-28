from decimal import Decimal

from rest_framework import serializers

from .models import Movimiento


class MovimientoSerializer(serializers.ModelSerializer):
    moneda = serializers.CharField(source="cuenta.moneda", read_only=True)

    class Meta:
        model = Movimiento
        fields = ["id", "tipo", "monto", "saldo_resultante", "moneda", "descripcion", "envio", "creado"]


class DepositoSerializer(serializers.Serializer):
    monto = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("1"), max_value=Decimal("1000"))


class ResumenSerializer(serializers.Serializer):
    saldo_usd = serializers.CharField()
    enviado_mes_usd = serializers.CharField()
    envios_mes = serializers.IntegerField()
    ahorro_total_usd = serializers.CharField()
    estafas_frenadas = serializers.IntegerField()
