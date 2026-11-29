"""Crédito (docs/contratos_api.md §13). Las operaciones son solo de la PWA; el bot solo consulta.

La IA nunca solicita, acepta ni paga: el asistente no llama a estas vistas.
"""
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.perfil import perfil_de
from apps.cuentas.permisos import PersonaOBotVinculado, SoloPersona

from . import motor, servicios
from .models import Credito, OfertaCredito
from .serializers import AceptarEntrada, ClaveEntrada, DebitoEntrada, OfertaEntrada, PagarEntrada, SimularEntrada


class SinPerfilFinanciero(ErrorNegocio):
    status_code = 404
    default_code = "no_encontrado"
    default_detail = "Todavía no tienes un perfil verificado por un asesor."


class CreditoBase(APIView):
    permission_classes = [SoloPersona]

    @staticmethod
    def validar(clase, request):
        s = clase(data=request.data)
        s.is_valid(raise_exception=True)
        return s.validated_data

    def handle_exception(self, exc):
        if isinstance(exc, motor.SinPerfil):
            exc = SinPerfilFinanciero()
        return super().handle_exception(exc)

    def credito(self, request, pk) -> Credito:
        return get_object_or_404(Credito.objects.select_related("usuario", "oferta__evaluacion"),
                                 pk=pk, usuario=perfil_de(request.user))


class PerfilView(CreditoBase):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Categoría, límite y factores explicados")
    def get(self, request):
        return Response(servicios.perfil(perfil_de(request.user)))


class SimularView(CreditoBase):
    @extend_schema(summary="Simular un crédito (no guarda nada)", request=SimularEntrada)
    def post(self, request):
        d = self.validar(SimularEntrada, request)
        return Response(servicios.simular(perfil_de(request.user), d["monto"], d["plazo_meses"]))


class OfertasView(CreditoBase):
    @extend_schema(summary="Oferta firme por 48 horas", request=OfertaEntrada)
    def post(self, request):
        d = self.validar(OfertaEntrada, request)
        cuerpo = servicios.crear_oferta(perfil_de(request.user), d["monto"], d["plazo_meses"], d["clave_idempotencia"])
        return Response(cuerpo, status=status.HTTP_201_CREATED)


class AceptarView(CreditoBase):
    @extend_schema(summary="Aceptar la oferta: desembolso a la cuenta de la moneda del crédito", request=AceptarEntrada)
    def post(self, request, pk):
        d = self.validar(AceptarEntrada, request)
        if not d["acepta_terminos"]:
            raise ErrorNegocio("Para recibir el crédito tienes que aceptar los términos.",
                               code="debe_aceptar_terminos", status=400)
        usuario = perfil_de(request.user)
        oferta = get_object_or_404(OfertaCredito, pk=pk, usuario=usuario)
        return Response(servicios.aceptar(usuario, oferta, d["clave_idempotencia"]), status=status.HTTP_201_CREATED)


class CreditosView(CreditoBase):
    permission_classes = [PersonaOBotVinculado]

    @extend_schema(summary="Mis créditos, con cronograma y mora a hoy")
    def get(self, request):
        creditos = Credito.objects.filter(usuario=perfil_de(request.user)).select_related("usuario")
        return Response({"creditos": [servicios.detalle(c) for c in creditos]})


class CreditoView(CreditoBase):
    def get_permissions(self):
        return [PersonaOBotVinculado()] if self.request.method == "GET" else [SoloPersona()]

    @extend_schema(summary="Detalle de un crédito")
    def get(self, request, pk):
        return Response(servicios.detalle(self.credito(request, pk)))

    @extend_schema(summary="Activar o apagar el débito automático", request=DebitoEntrada)
    def patch(self, request, pk):
        d = self.validar(DebitoEntrada, request)
        return Response(servicios.cambiar_debito(self.credito(request, pk), d["debito_automatico"]))


class PagarView(CreditoBase):
    @extend_schema(summary="Pagar una cuota, adelantar capital o cancelar el total", request=PagarEntrada)
    def post(self, request, pk):
        d = self.validar(PagarEntrada, request)
        credito = self.credito(request, pk)
        return Response(servicios.pagar(credito.usuario, credito, d["tipo"], d["monto"], d["clave_idempotencia"]))


class ArrepentimientoView(CreditoBase):
    @extend_schema(summary="Arrepentimiento dentro del plazo del país", request=ClaveEntrada)
    def post(self, request, pk):
        d = self.validar(ClaveEntrada, request)
        credito = self.credito(request, pk)
        return Response(servicios.arrepentimiento(credito.usuario, credito, d["clave_idempotencia"]))
