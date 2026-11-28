from django.core.cache import cache
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de

from . import servicios
from .models import Envio
from .serializers import EjecutarSerializer, EnvioResumenSerializer, EnvioSerializer, PedidoSerializer


def senal_de_interpretacion(perfil, interpretacion_id) -> dict | None:
    """La señal de la IA se guarda en el servidor al interpretar: el cliente solo manda el id."""
    if not interpretacion_id:
        return None
    datos = cache.get(f"ia:{interpretacion_id}")
    if not datos or datos.get("usuario") != perfil.pk:
        return None
    return datos.get("senal")


class EvaluarView(APIView):
    @extend_schema(
        summary="Evaluar un envío",
        description="Verifica el destinatario, cotiza rutas y evalúa el riesgo. No mueve dinero.",
        request=PedidoSerializer, responses={201: EnvioSerializer},
    )
    def post(self, request):
        s = PedidoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        perfil = perfil_de(request.user)
        pedido = servicios.Pedido(
            monto=d["monto"], moneda=d["moneda"], pais=d["pais"], clave=d["clave"], nombre=d["nombre"],
            preferencia=d["preferencia"], texto_pedido=d["texto_pedido"], mensaje_contexto=d["mensaje_contexto"],
        )
        envio = servicios.evaluar(perfil, pedido, senal_de_interpretacion(perfil, d["interpretacion"]))
        return Response(EnvioSerializer(envio).data, status=status.HTTP_201_CREATED)


class EnviosView(generics.ListAPIView):
    serializer_class = EnvioResumenSerializer
    pagination_class = None

    @extend_schema(parameters=[OpenApiParameter("estado", str, description="Filtrar por estado")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = Envio.objects.filter(usuario=perfil_de(self.request.user))
        estado = self.request.query_params.get("estado")
        if estado:
            qs = qs.filter(estado=estado)
        else:
            qs = qs.exclude(estado="evaluado")  # el historial muestra lo que pasó, no las cotizaciones abandonadas
        return qs[:100]


class EnvioView(generics.RetrieveAPIView):
    serializer_class = EnvioSerializer

    def get_queryset(self):
        return Envio.objects.filter(usuario=perfil_de(self.request.user))


class EjecutarView(APIView):
    @extend_schema(
        summary="Confirmar y ejecutar un envío",
        description="Recalcula todo en el servidor. Riesgo medio exige respondio_pregunta; riesgo alto exige "
        "verifico_otro_canal y acepta_riesgo, y respetar la pausa de seguridad.",
        request=EjecutarSerializer, responses=EnvioSerializer,
    )
    def post(self, request, pk):
        envio = get_object_or_404(Envio, pk=pk, usuario=perfil_de(request.user))
        s = EjecutarSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        envio = servicios.ejecutar(envio, s.validated_data["ruta"], dict(s.validated_data["confirmaciones"]))
        return Response(EnvioSerializer(envio).data)


class CancelarView(APIView):
    @extend_schema(summary="Cancelar un envío", request=None, responses=EnvioSerializer)
    def post(self, request, pk):
        envio = get_object_or_404(Envio, pk=pk, usuario=perfil_de(request.user))
        return Response(EnvioSerializer(servicios.cancelar(envio)).data)
