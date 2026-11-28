from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.perfil import perfil_de

from . import libro
from .models import Movimiento
from .serializers import DepositoSerializer, MovimientoSerializer, ResumenSerializer

LIMITE_DEPOSITO_24H = Decimal("2000")


class LimiteDeposito(ErrorNegocio):
    default_code = "limite_deposito"
    default_detail = "Superaste el límite de depósitos del sandbox para las últimas 24 horas."


class ResumenView(APIView):
    @extend_schema(summary="Resumen de la cuenta", responses=ResumenSerializer)
    def get(self, request):
        u = perfil_de(request.user)
        inicio_mes = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        del_mes = u.envios.filter(estado="completado", ejecutado_en__gte=inicio_mes)
        ahorro = sum(
            (Decimal(str(e.evaluacion.get("ahorro_usd", "0"))) for e in u.envios.filter(estado="completado").only("evaluacion")),
            Decimal("0"),
        )
        datos = {
            "saldo_usd": str(u.cuenta("USD").saldo),
            "enviado_mes_usd": str((del_mes.aggregate(t=Sum("envia_usd"))["t"] or Decimal("0")).quantize(Decimal("0.01"))),
            "envios_mes": del_mes.count(),
            "ahorro_total_usd": str(ahorro.quantize(Decimal("0.01"))),
            # Envíos con riesgo alto que la persona decidió no hacer
            "estafas_frenadas": u.envios.filter(estado="cancelado", riesgo_nivel="alto").count(),
        }
        return Response(ResumenSerializer(datos).data)


class MovimientosView(generics.ListAPIView):
    serializer_class = MovimientoSerializer

    def get_queryset(self):
        return Movimiento.objects.filter(cuenta__usuario=perfil_de(self.request.user)).select_related("cuenta")[:100]

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_queryset(), many=True).data)


class DepositoView(APIView):
    """Carga de saldo del entorno sandbox (en producción: on-ramp desde banco o tarjeta)."""

    @extend_schema(summary="Cargar saldo (sandbox)", request=DepositoSerializer, responses={201: MovimientoSerializer})
    def post(self, request):
        s = DepositoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        cuenta = perfil_de(request.user).cuenta("USD")
        ultimas = cuenta.movimientos.filter(tipo="deposito", creado__gte=timezone.now() - timedelta(hours=24))
        acumulado = ultimas.aggregate(t=Sum("monto"))["t"] or Decimal("0")
        if acumulado + s.validated_data["monto"] > LIMITE_DEPOSITO_24H:
            raise LimiteDeposito(extra={"disponible_usd": str(max(Decimal("0"), LIMITE_DEPOSITO_24H - acumulado).quantize(Decimal("0.01")))})
        mov = libro.mover(cuenta, s.validated_data["monto"], "deposito", descripcion="Carga de saldo (sandbox)")
        return Response(MovimientoSerializer(mov).data, status=status.HTTP_201_CREATED)
