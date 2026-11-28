import uuid

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de
from apps.ia import servicio as ia
from apps.operaciones.models import Operacion

from . import servicios
from .serializers import ConfirmarSerializer, PedidoSerializer, envio_dict

TTL_INTERPRETACION = 15 * 60


def senal_de_interpretacion(usuario, interpretacion_id) -> dict | None:
    """La señal de la IA se guarda en el servidor al interpretar: el cliente solo manda el id."""
    if not interpretacion_id:
        return None
    datos = cache.get(f"ia:envio:{interpretacion_id}")
    if not datos or datos.get("usuario") != str(usuario.id):
        return None
    return datos.get("senal")


class InterpretarEntrada(serializers.Serializer):
    texto = serializers.CharField(max_length=1000)
    mensaje = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class InterpretarView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ia"

    @extend_schema(
        summary="Entender un pedido de envío en lenguaje natural (Gemini, con respaldo local)",
        description="Extrae monto, moneda, país, destinatario y cuenta. Si se pega el mensaje recibido, evalúa señales de estafa.",
        request=InterpretarEntrada,
    )
    def post(self, request):
        s = InterpretarEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        usuario = perfil_de(request.user)
        r = ia.interpretar_envio(s.validated_data["texto"], s.validated_data["mensaje"])
        interpretacion = uuid.uuid4()
        cache.set(f"ia:envio:{interpretacion}", {"usuario": str(usuario.id), "senal": r["senal"]}, TTL_INTERPRETACION)
        return Response({"interpretacion": str(interpretacion), **r})


class EvaluarView(APIView):
    @extend_schema(
        summary="Evaluar un envío",
        description="Verifica el destinatario, cotiza rutas y evalúa el riesgo. Si no hay bloqueos, registra la operación "
        "(estado pendiente, o pausada si el riesgo es alto) y su evaluación de riesgo. No mueve plata.",
        request=PedidoSerializer,
    )
    def post(self, request):
        s = PedidoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        usuario = perfil_de(request.user)
        pedido = servicios.Pedido(**{k: v for k, v in d.items() if k != "interpretacion"})
        analisis, op = servicios.evaluar(usuario, pedido, senal_de_interpretacion(usuario, d["interpretacion"]))
        cuerpo = {"envio": envio_dict(op) if op else None, "evaluacion": analisis}
        return Response(cuerpo, status=status.HTTP_201_CREATED if op else status.HTTP_200_OK)


class EnviosView(APIView):
    @extend_schema(summary="Mis envíos", parameters=[OpenApiParameter("estado", str)])
    def get(self, request):
        qs = (Operacion.objects.filter(usuario=perfil_de(request.user), tipo="envio")
              .select_related("destinatario").order_by("-fecha"))
        estado = request.query_params.get("estado")
        if estado:
            qs = qs.filter(estado=estado)
        return Response([envio_dict(op) for op in qs[:100]])


def _envio(request, pk) -> Operacion:
    return get_object_or_404(Operacion.objects.select_related("destinatario", "usuario"),
                             pk=pk, tipo="envio", usuario=perfil_de(request.user))


class EnvioView(APIView):
    @extend_schema(summary="Detalle de un envío")
    def get(self, request, pk):
        return Response(envio_dict(_envio(request, pk)))


class ConfirmarView(APIView):
    @extend_schema(
        summary="Confirmar un envío",
        description="Riesgo medio: exige `proposito`. En pausa de seguridad: exige `verifico_otro_canal` y `acepta_riesgo` "
        "y que haya pasado `disponible_desde`. Debita la cuenta USD (asiento) y liquida con el proveedor.",
        request=ConfirmarSerializer,
    )
    def post(self, request, pk):
        op = _envio(request, pk)
        s = ConfirmarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        op = servicios.confirmar(op, s.validated_data["proposito"], dict(s.validated_data["confirmaciones"]))
        return Response(envio_dict(op))


class EsperarView(APIView):
    @extend_schema(summary="Prefiero esperar (decisión: espero)", request=None)
    def post(self, request, pk):
        return Response(envio_dict(servicios.esperar(_envio(request, pk))))


class CancelarView(APIView):
    @extend_schema(summary="Cancelar un envío", request=None,
                   responses=inline_serializer("EnvioCancelado", {"estado": serializers.CharField()}))
    def post(self, request, pk):
        return Response(envio_dict(servicios.cancelar(_envio(request, pk))))
