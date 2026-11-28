"""Módulos de IA del contrato con el bot (bot/PLAN.md §5.3), con Gemini y respaldo local."""
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de
from apps.telegram.permisos import Cualquiera, PersonaOBotVinculado, SoloPersona

from . import servicio


class TextoEntrada(serializers.Serializer):
    texto = serializers.CharField(max_length=4000)


class BorradorEnvio(serializers.Serializer):
    datos = inline_serializer("DatosMensajeEnvio", {
        "monto": serializers.DecimalField(max_digits=20, decimal_places=6, allow_null=True, coerce_to_string=False),
        **{campo: serializers.CharField(allow_null=True) for campo in ("moneda", "pais", "nombre", "clave", "proposito")},
    })
    senal = inline_serializer("SenalMensajeEnvio", {
        campo: serializers.CharField(allow_null=True) for campo in ("nivel", "tipo", "explicacion", "pregunta")
    }, allow_null=True)
    fuente = serializers.ChoiceField(choices=["gemini", "local"])
    respuesta = serializers.CharField(allow_null=True)


class InterpretarEnvioView(APIView):
    permission_classes = [SoloPersona]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ia"

    @extend_schema(summary="Preparar un borrador desde un mensaje recibido", request=TextoEntrada, responses=BorradorEnvio)
    def post(self, request):
        entrada = TextoEntrada(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(servicio.interpretar_mensaje_recibido(entrada.validated_data["texto"]))


class InterpretarView(APIView):
    """Bot vinculado o PWA (chat del asistente). Solo elige la consulta; las cifras salen de /api/me/*."""

    permission_classes = [PersonaOBotVinculado]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ia"

    @extend_schema(
        summary="Pregunta libre → herramienta de consulta",
        request=TextoEntrada,
        responses=inline_serializer("Herramienta", {
            "herramienta": serializers.ChoiceField(choices=servicio.HERRAMIENTAS, allow_null=True),
            "parametros": serializers.DictField(required=False),
        }),
    )
    def post(self, request):
        perfil_de(request.user)
        s = TextoEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(servicio.interpretar_consulta(s.validated_data["texto"]))


class AnalizarEstafaView(APIView):
    """No requiere cuenta vinculada: protege también a quien no tiene cuenta (bot/PLAN.md, Hito 5)."""

    permission_classes = [Cualquiera]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ia"

    @extend_schema(
        summary="¿Esto es estafa?",
        request=TextoEntrada,
        responses=inline_serializer("AnalisisEstafa", {
            "veredicto": serializers.ChoiceField(choices=servicio.VEREDICTOS),
            "tipo": serializers.CharField(allow_null=True),
            "senales": serializers.ListField(child=serializers.CharField()),
            "que_hacer": serializers.CharField(),
        }),
    )
    def post(self, request):
        s = TextoEntrada(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(servicio.analizar_estafa(s.validated_data["texto"]))
