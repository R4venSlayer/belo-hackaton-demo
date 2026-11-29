"""Inversiones (docs/contratos_api.md §14). Las órdenes son solo de la PWA; el bot solo consulta.

La IA nunca suscribe ni rescata: el asistente no llama a estas vistas.
"""
from datetime import date
from decimal import Decimal

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.perfil import perfil_de
from apps.cuentas.permisos import PersonaOBotVinculado, SoloPersona

from . import servicios
from .models import Fondo

MONTO = dict(max_digits=20, decimal_places=6, min_value=Decimal("0.01"), coerce_to_string=False)


class SimularEntrada(serializers.Serializer):
    fondo = serializers.CharField(max_length=30)
    tipo = serializers.ChoiceField(choices=["suscripcion", "rescate"])
    monto = serializers.DecimalField(required=False, allow_null=True, default=None, **MONTO)
    cuotapartes = serializers.DecimalField(required=False, allow_null=True, default=None, **MONTO)
    total = serializers.BooleanField(required=False, default=False)

    def validate(self, d):
        if d["tipo"] == "suscripcion":
            if d["monto"] is None or d["cuotapartes"] is not None or d["total"]:
                raise serializers.ValidationError({"monto": ["La suscripción va con un monto en USD."]})
        elif sum([d["monto"] is not None, d["cuotapartes"] is not None, bool(d["total"])]) != 1:
            raise serializers.ValidationError({"cuotapartes": ["El rescate va con monto, cuotapartes o total."]})
        return d


class OrdenEntrada(SimularEntrada):
    acepta_riesgo = serializers.BooleanField(required=False, default=False)
    clave_idempotencia = serializers.CharField(max_length=64)


def _validar(clase, request):
    s = clase(data=request.data)
    s.is_valid(raise_exception=True)
    return s.validated_data


def _fondo(codigo: str) -> Fondo:
    return get_object_or_404(Fondo, codigo=codigo)


class FondosView(APIView):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Catálogo de fondos con valor cuota, rendimientos, costos y compatibilidad con el perfil")
    def get(self, request):
        return Response(servicios.catalogo(perfil_de(request.user)))


class SerieView(APIView):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Serie del valor cuota", parameters=[OpenApiParameter("desde", str, description="AAAA-MM-DD")])
    def get(self, request, codigo):
        fondo = _fondo(codigo)
        desde = request.query_params.get("desde")
        try:
            desde = date.fromisoformat(desde) if desde else None
        except ValueError:
            raise ValidationError({"desde": ["La fecha va como AAAA-MM-DD."]})
        return Response(servicios.serie(fondo, desde))


class SimularView(APIView):
    permission_classes = [SoloPersona]

    @extend_schema(summary="Simular una orden: comisión, fechas y cuotapartes estimadas (no guarda nada)",
                   request=SimularEntrada)
    def post(self, request):
        d = _validar(SimularEntrada, request)
        return Response(servicios.simular(perfil_de(request.user), _fondo(d["fondo"]), d["tipo"], d["monto"],
                                          d["cuotapartes"], d["total"]))


class OrdenesView(APIView):
    permission_classes = [SoloPersona]

    @extend_schema(summary="Suscribir o rescatar", request=OrdenEntrada)
    def post(self, request):
        d = _validar(OrdenEntrada, request)
        cuerpo = servicios.crear_orden(perfil_de(request.user), _fondo(d["fondo"]), d["tipo"], d["clave_idempotencia"],
                                       d["monto"], d["cuotapartes"], d["total"], d["acepta_riesgo"])
        return Response(cuerpo, status=status.HTTP_201_CREATED)


class MisInversionesView(APIView):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Posiciones, valorización, ganancia y órdenes pendientes")
    def get(self, request):
        return Response(servicios.mis_inversiones(perfil_de(request.user)))
