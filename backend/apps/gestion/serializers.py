from decimal import Decimal

from rest_framework import serializers


class RecargaSerializer(serializers.Serializer):
    monto = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("1"))
    moneda = serializers.CharField(max_length=4, default="USD")


class ResumenSerializer(serializers.Serializer):
    mes = serializers.CharField()
    recibido = serializers.FloatField()
    n_recibidos = serializers.IntegerField()
    enviado = serializers.FloatField()
    n_envios = serializers.IntegerField()
    gastado = serializers.FloatField()
    n_gastos = serializers.IntegerField()
    comisiones = serializers.FloatField()
