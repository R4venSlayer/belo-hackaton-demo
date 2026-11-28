from decimal import Decimal

from rest_framework import serializers

from apps.operaciones.models import Operacion
from apps.riesgo.reglas import PROPOSITOS

from .dominio.paises import PAISES


class PedidoSerializer(serializers.Serializer):
    monto = serializers.DecimalField(max_digits=20, decimal_places=6, min_value=Decimal("0.01"))
    moneda = serializers.CharField(max_length=4)
    pais = serializers.ChoiceField(choices=list(PAISES))
    clave = serializers.CharField(max_length=80)
    nombre = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    preferencia = serializers.ChoiceField(choices=["equilibrado", "barato", "rapido"], default="equilibrado")
    ruta = serializers.ChoiceField(choices=Operacion.Ruta.choices, required=False, allow_null=True, default=None)
    texto_pedido = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    mensaje_contexto = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    mensaje = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    huella = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    comportamiento = serializers.DictField(required=False, default=dict)
    clave_idempotencia = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    interpretacion = serializers.UUIDField(required=False, allow_null=True, default=None)

    def validate(self, attrs):
        attrs["moneda"] = attrs["moneda"].upper()
        local = PAISES[attrs["pais"]]["moneda"]
        if attrs["moneda"] not in ("USD", local):
            raise serializers.ValidationError(
                {"moneda": f"El destino es {PAISES[attrs['pais']]['nombre']}: el monto tiene que estar en USD o en {local}."}
            )
        c = attrs["comportamiento"]
        attrs["comportamiento"] = {
            k: v for k, v in {"pego_cuenta": bool(c.get("pego_cuenta")), "cambios_pestana": int(c.get("cambios_pestana") or 0)}.items()
        }
        return attrs


class ConfirmacionesSerializer(serializers.Serializer):
    verifico_otro_canal = serializers.BooleanField(required=False, default=False)
    acepta_riesgo = serializers.BooleanField(required=False, default=False)


class ConfirmarSerializer(serializers.Serializer):
    proposito = serializers.ChoiceField(choices=PROPOSITOS, required=False, allow_null=True, default=None)
    confirmaciones = ConfirmacionesSerializer(required=False, default=dict)


def envio_dict(op: Operacion) -> dict:
    from .servicios import riesgo_dict

    d = op.destinatario
    return {
        "id": str(op.id), "estado": op.estado, "fecha": op.fecha, "completada_en": op.completada_en,
        "disponible_desde": op.disponible_desde, "ruta": op.ruta,
        "monto_usd": str(op.monto_usd), "comision_usd": str(op.comision_usd), "total_usd": str(op.monto_usd + op.comision_usd),
        "monto_destino": str(op.monto_destino) if op.monto_destino is not None else None, "moneda_destino": op.moneda_destino_id,
        "tasa_aplicada": str(op.tasa_aplicada) if op.tasa_aplicada is not None else None,
        "descripcion": op.descripcion, "mensaje": op.mensaje,
        "destinatario": {"id": str(d.id), "nombre": d.nombre, "pais": d.pais_id, "identificador_enmascarado": d.identificador_enmascarado} if d else None,
        "riesgo": riesgo_dict(op.evaluaciones.order_by("-creado_en").first()),
    }
