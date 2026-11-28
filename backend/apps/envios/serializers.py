from decimal import Decimal

from rest_framework import serializers

from .dominio.paises import MONEDAS, PAISES
from .models import Envio


class PedidoSerializer(serializers.Serializer):
    monto = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    moneda = serializers.ChoiceField(choices=sorted(MONEDAS))
    pais = serializers.ChoiceField(choices=list(PAISES))
    clave = serializers.CharField(max_length=80)
    nombre = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    preferencia = serializers.ChoiceField(choices=["equilibrado", "barato", "rapido"], default="equilibrado")
    texto_pedido = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    mensaje_contexto = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    interpretacion = serializers.UUIDField(required=False, allow_null=True, default=None)

    def validate(self, attrs):
        moneda_local = PAISES[attrs["pais"]]["moneda"]
        if attrs["moneda"] not in ("USD", moneda_local):
            raise serializers.ValidationError(
                {"moneda": f"El destino es {PAISES[attrs['pais']]['nombre']}: el monto tiene que estar en USD o en {moneda_local}."}
            )
        return attrs


class ConfirmacionesSerializer(serializers.Serializer):
    respondio_pregunta = serializers.BooleanField(required=False, default=False)
    verifico_otro_canal = serializers.BooleanField(required=False, default=False)
    acepta_riesgo = serializers.BooleanField(required=False, default=False)


class EjecutarSerializer(serializers.Serializer):
    ruta = serializers.ChoiceField(choices=["interno", "local"], required=False, allow_null=True, default=None)
    confirmaciones = ConfirmacionesSerializer(required=False, default=dict)


class EnvioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Envio
        fields = [
            "id", "estado", "creado", "vigente_hasta", "pausa_hasta", "confirmado_segundo_canal", "ejecutado_en",
            "monto", "moneda", "pais", "clave", "tipo_clave", "nombre_indicado", "titular", "institucion",
            "ruta", "envia_usd", "recibe_monto", "recibe_moneda", "referencia", "motivo",
            "riesgo_nivel", "riesgo_puntaje", "evaluacion",
        ]
        read_only_fields = fields


class EnvioResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Envio
        fields = [
            "id", "estado", "creado", "ejecutado_en", "monto", "moneda", "pais", "clave", "titular",
            "ruta", "envia_usd", "recibe_monto", "recibe_moneda", "referencia", "riesgo_nivel",
        ]
        read_only_fields = fields
