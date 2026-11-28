"""Módulo 2: envío seguro (docs/contratos_api.md §7). Solo la PWA: el bot nunca crea, confirma ni cancela envíos."""
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.models import Destinatario
from apps.cuentas.perfil import perfil_de
from apps.operaciones.models import Operacion
from apps.telegram.permisos import SoloPersona

from . import servicios
from .serializers import ClaveEntrada, CotizarEntrada, EvaluarEntrada, ParcialEntrada, PropositoEntrada


class EnvioBase(APIView):
    permission_classes = [SoloPersona]

    def envio(self, request, pk) -> Operacion:
        operaciones = Operacion.objects.select_related("usuario__pais_residencia", "destinatario", "moneda_destino")
        if request.method == "POST":
            operaciones = operaciones.select_for_update(of=("self",))
        return get_object_or_404(operaciones,
                                 pk=pk, tipo="envio", usuario=perfil_de(request.user))

    @staticmethod
    def validar(clase, request):
        s = clase(data=request.data)
        s.is_valid(raise_exception=True)
        return s.validated_data


class CotizarView(EnvioBase):
    @extend_schema(summary="Cotizar un envío (no crea nada)", request=CotizarEntrada)
    def post(self, request):
        d = self.validar(CotizarEntrada, request)
        usuario = perfil_de(request.user)
        dest = Destinatario.objects.filter(usuario=usuario, id=d["destinatario_id"]).first()
        if dest is None:
            raise ValidationError({"destinatario_id": ["No existe ese destinatario."]})
        return Response(servicios.cotizar(usuario, dest, d["monto"], d["modo"]))


class EvaluarView(EnvioBase):
    @extend_schema(summary="Evaluar un envío: crea la operación pendiente y su evaluación de riesgo", request=EvaluarEntrada)
    def post(self, request):
        d = self.validar(EvaluarEntrada, request)
        cuerpo, _ = servicios.evaluar(perfil_de(request.user), huella=request.headers.get("X-Dispositivo"), **d)
        return Response(cuerpo, status=status.HTTP_201_CREATED)


class EnvioView(EnvioBase):
    @extend_schema(summary="Estado de un envío y su última evaluación")
    def get(self, request, pk):
        return Response(servicios.detalle(self.envio(request, pk)))


class PropositoView(EnvioBase):
    @extend_schema(summary="Responder el propósito (riesgo medio) y recalcular", request=PropositoEntrada)
    @transaction.atomic
    def post(self, request, pk):
        d = self.validar(PropositoEntrada, request)
        return Response(servicios.responder_proposito(self.envio(request, pk), d["proposito"]))


class ConfirmarView(EnvioBase):
    @extend_schema(summary="Confirmar y ejecutar el envío (y la recarga, si se pidió)", request=ClaveEntrada)
    @transaction.atomic
    def post(self, request, pk):
        d = self.validar(ClaveEntrada, request)
        return Response(servicios.confirmar(self.envio(request, pk), d["clave_idempotencia"]))


class EsperarView(EnvioBase):
    @extend_schema(summary="Esperar la pausa de seguridad (riesgo alto)", request=None)
    @transaction.atomic
    def post(self, request, pk):
        return Response(servicios.esperar(self.envio(request, pk)))


class ParcialView(EnvioBase):
    @extend_schema(summary="Enviar ya una parte y dejar el resto en pausa (riesgo alto)", request=ParcialEntrada)
    @transaction.atomic
    def post(self, request, pk):
        d = self.validar(ParcialEntrada, request)
        return Response(servicios.parcial(self.envio(request, pk), d["monto_usd"], d["clave_idempotencia"]))


class CancelarView(EnvioBase):
    @extend_schema(summary="Cancelar el envío", request=None)
    @transaction.atomic
    def post(self, request, pk):
        return Response(servicios.cancelar(self.envio(request, pk)))
