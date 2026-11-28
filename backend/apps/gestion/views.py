"""Consultas de la cuenta. Contratos de bot/PLAN.md §5.2: montos como número, en USD salvo que se indique.

Aceptan sesión de la app o el bot con el chat vinculado (apps.telegram.autenticacion).
"""
import re
from datetime import date
from decimal import Decimal

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.perfil import perfil_de
from apps.envios.dominio.destinatario import sin_tildes
from apps.operaciones.servicios import recargar
from apps.proveedor.tasas import obtener_tasa
from apps.referencia import consultas

from .serializers import RecargaSerializer, ResumenSerializer

LIMITE_RECARGA_USD = Decimal("2000")


def numero(valor, decimales: int = 2) -> float:
    return float(round(Decimal(valor or 0), decimales))


class ParametroInvalido(ErrorNegocio):
    status_code = 400
    default_code = "parametro_invalido"


class NoEncontrado(ErrorNegocio):
    status_code = 404
    default_code = "no_encontrado"


def mes_param(request) -> date:
    valor = request.query_params.get("mes")
    if not valor:
        hoy = timezone.now().date()
        return hoy.replace(day=1)
    if not re.fullmatch(r"\d{4}-\d{2}", valor):
        raise ParametroInvalido("El mes va como AAAA-MM.")
    anio, mes = map(int, valor.split("-"))
    if not 1 <= mes <= 12:
        raise ParametroInvalido("El mes va como AAAA-MM.")
    return date(anio, mes, 1)


class ResumenView(APIView):
    @extend_schema(summary="Resumen del mes", parameters=[OpenApiParameter("mes", str, description="AAAA-MM")], responses=ResumenSerializer)
    def get(self, request):
        mes = mes_param(request)
        r = consultas.una("resumen_mes", usuario_id=perfil_de(request.user).id, mes=mes) or {}
        return Response({
            "mes": f"{mes:%Y-%m}",
            "recibido": numero(r.get("recibido")), "n_recibidos": r.get("n_recibidos", 0),
            "enviado": numero(r.get("enviado")), "n_envios": r.get("n_envios", 0),
            "gastado": numero(r.get("gastado")), "n_gastos": r.get("n_gastos", 0),
            "comisiones": numero(r.get("comisiones")),
        })


class SaldoView(APIView):
    @extend_schema(summary="Saldos por moneda y total aproximado en USD")
    def get(self, request):
        filas = consultas.ejecutar("saldos", usuario_id=perfil_de(request.user).id)
        cuentas, total = [], Decimal("0")
        for f in filas:
            saldo_usd = f["saldo_usd"] if f["saldo_usd"] is not None else Decimal("0")
            total += saldo_usd
            c = {"moneda": f["moneda"], "saldo": numero(f["saldo"])}
            if f["moneda"] != "USD":
                c["saldo_usd"] = numero(saldo_usd)
            if f["tipo"] != "principal":
                c["tipo"] = f["tipo"]
            cuentas.append(c)
        return Response({"total_usd": numero(total), "cuentas": cuentas})


class MovimientosView(APIView):
    @extend_schema(summary="Últimos movimientos", parameters=[
        OpenApiParameter("limite", int, description="1 a 100 (por defecto 20)"),
        OpenApiParameter("categoria", str, description="Filtrar por categoría"),
    ])
    def get(self, request):
        try:
            limite = max(1, min(100, int(request.query_params.get("limite", 20))))
        except ValueError:
            raise ParametroInvalido("limite debe ser un número.")
        filas = consultas.ejecutar("movimientos", usuario_id=perfil_de(request.user).id,
                                   categoria=request.query_params.get("categoria") or None, limite=limite)
        movimientos = []
        for f in filas:
            m = {
                "fecha": f["fecha"].date().isoformat(),
                "descripcion": f["descripcion"] or f["contraparte"] or "",
                "tipo": "suscripcion" if f["tipo"] == "gasto" and f["es_suscripcion"] else f["tipo"],
                "monto_usd": numero(f["monto_usd"]),
            }
            if f["cobro_duplicado"]:
                m["alerta"] = "cobro_duplicado"
            movimientos.append(m)
        return Response({"movimientos": movimientos})


class RendimientoView(APIView):
    @extend_schema(summary="¿Sirvió ahorrar en dólares? Conversiones a USD frente a quedarse en pesos")
    def get(self, request):
        u = perfil_de(request.user)
        moneda = u.pais_residencia.moneda_local_id
        r = consultas.una("conversiones_a_usd", usuario_id=u.id, moneda_origen=moneda, desde=date(2000, 1, 1)) or {}
        guardado, pagado, desde = Decimal(r.get("guardado_usd") or 0), Decimal(r.get("pagado_origen") or 0), r.get("desde")
        if not guardado:
            return Response({"guardado_usd": 0.0, "desde": None, "moneda": moneda, "supuesto": "pesos sin intereses"})
        # Tasa actual de mandale.tasa_cambio (v_tasa_vigente), la misma que usa el saldo en USD.
        vigente = consultas.una("tasa_vigente", moneda=moneda)
        unidades = Decimal(vigente["unidades_por_usd"]) if vigente else obtener_tasa(moneda).referencia
        valor_hoy = guardado * unidades
        sufijo = moneda.lower()  # contrato: valor_hoy_ars / valor_si_pesos_ars
        return Response({
            "guardado_usd": numero(guardado),
            "desde": desde.date().replace(day=1).isoformat(),
            f"valor_hoy_{sufijo}": numero(valor_hoy),
            f"valor_si_pesos_{sufijo}": numero(pagado),
            "diferencia_pct": numero((valor_hoy / pagado - 1) * 100, 1) if pagado else 0.0,
            "supuesto": "pesos sin intereses",
            "moneda": moneda,
        })


class PorDestinatarioView(APIView):
    @extend_schema(summary="Total enviado a un destinatario en un año", parameters=[
        OpenApiParameter("anio", int), OpenApiParameter("destinatario", str, description="Nombre (ej. Mamá)"),
    ])
    def get(self, request):
        try:
            anio = int(request.query_params.get("anio") or timezone.now().year)
        except ValueError:
            raise ParametroInvalido("anio debe ser un número.")
        buscado = sin_tildes(request.query_params.get("destinatario", "")).strip()
        filas = consultas.ejecutar("por_destinatario", usuario_id=perfil_de(request.user).id, anio=anio)
        exactos = [f for f in filas if sin_tildes(f["nombre"]) == buscado]
        candidatos = exactos or [f for f in filas if buscado and buscado in sin_tildes(f["nombre"])]
        if len(candidatos) > 1:
            return Response({"ambiguo": True, "opciones": sorted({f["nombre"] for f in candidatos})})
        if not candidatos:
            raise NoEncontrado(f"No encontré envíos a {request.query_params.get('destinatario', '')} en {anio}.")
        f = candidatos[0]
        return Response({
            "destinatario": f["nombre"], "anio": anio, "total_usd": numero(f["total"]),
            "n_envios": f["n_envios"], "comisiones_usd": numero(f["comisiones"]),
        })


class GastoPorCategoriaView(APIView):
    @extend_schema(summary="En qué se fue la plata (gastos y envíos por categoría)", parameters=[OpenApiParameter("mes", str)])
    def get(self, request):
        mes = mes_param(request)
        filas = consultas.ejecutar("gasto_por_categoria", usuario_id=perfil_de(request.user).id, mes=mes)
        return Response({"mes": f"{mes:%Y-%m}", "categorias": [{"categoria": f["categoria"], "total": numero(f["total"])} for f in filas]})


class CobrosDuplicadosView(APIView):
    @extend_schema(summary="Suscripciones cobradas más de una vez en el mes", parameters=[OpenApiParameter("mes", str)])
    def get(self, request):
        mes = mes_param(request)
        filas = consultas.ejecutar("cobros_duplicados", usuario_id=perfil_de(request.user).id, mes=mes)
        return Response({"mes": f"{mes:%Y-%m}", "cobros": [
            {"comercio": f["nombre"], "monto": numero(f["monto"]), "moneda": f["moneda"], "veces": f["veces"]} for f in filas
        ]})


class RecargaView(APIView):
    """Recarga del entorno sandbox (operacion tipo recarga). En producción: on-ramp desde banco o tarjeta."""

    @extend_schema(summary="Recargar saldo (sandbox)", request=RecargaSerializer)
    def post(self, request):
        s = RecargaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        u = perfil_de(request.user)
        moneda = s.validated_data["moneda"].upper()
        permitidas = {"USD", u.pais_residencia.moneda_local_id}
        if moneda not in permitidas:
            raise ParametroInvalido(f"Puedes recargar en {' o '.join(sorted(permitidas))}.")
        monto = s.validated_data["monto"]
        monto_usd = monto if moneda == "USD" else (monto / obtener_tasa(moneda).referencia).quantize(Decimal("0.000001"))
        if monto_usd > LIMITE_RECARGA_USD:
            raise ParametroInvalido(f"El sandbox permite recargas de hasta US$ {LIMITE_RECARGA_USD}.")
        op = recargar(u, monto, moneda, monto_usd, f"Recarga sandbox ({moneda})")
        return Response({"id": str(op.id), "tipo": op.tipo, "estado": op.estado, "monto": numero(monto), "moneda": moneda,
                         "saldo": numero(u.cuenta(moneda).saldo)}, status=status.HTTP_201_CREATED)

