import uuid

from django.core.cache import cache
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de

from . import servicio

TTL_INTERPRETACION = 15 * 60


class InterpretarEntrada(serializers.Serializer):
    texto = serializers.CharField(max_length=1000)
    mensaje = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class InterpretarView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ia"

    @extend_schema(
        summary="Interpretar un pedido en lenguaje natural",
        description="Extrae monto, moneda, país, destinatario y cuenta. Si se pega el mensaje recibido, evalúa señales de estafa.",
        request=InterpretarEntrada,
        responses=inline_serializer("Interpretacion", {
            "interpretacion": serializers.UUIDField(), "datos": serializers.DictField(),
            "senal": serializers.DictField(allow_null=True), "respuesta": serializers.CharField(allow_null=True),
            "fuente": serializers.CharField(),
        }),
    )
    def post(self, request):
        s = InterpretarEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        perfil = perfil_de(request.user)
        r = servicio.interpretar(s.validated_data["texto"], s.validated_data["mensaje"])
        interpretacion = uuid.uuid4()
        # La señal queda en el servidor: al evaluar, el cliente solo envía este id.
        cache.set(f"ia:{interpretacion}", {"usuario": perfil.pk, "senal": r["senal"]}, TTL_INTERPRETACION)
        return Response({"interpretacion": str(interpretacion), **r})
