"""Módulos de IA del contrato con el bot (bot/PLAN.md §5.3), con Gemini y respaldo local."""
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de
from apps.telegram.permisos import Cualquiera, SoloBot

from . import servicio


class TextoEntrada(serializers.Serializer):
    texto = serializers.CharField(max_length=4000)


class InterpretarView(APIView):
    permission_classes = [SoloBot]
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
