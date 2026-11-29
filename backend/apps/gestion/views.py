"""Módulo 1: gestión del dinero (docs/contratos_api.md §5). PWA o bot con chat vinculado.

Solo cuentan operaciones completadas. Montos como número JSON; fechas ISO 8601 en UTC.
"""
import base64
import hashlib
import json
import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Dispositivo
from apps.cuentas.perfil import perfil_de
from apps.cuentas.permisos import SoloPersona
from apps.envios.dominio.cotizacion import BANCO_FIJO_USD, BANCO_SPREAD
from apps.envios.dominio.destinatario import sin_tildes
from apps.operaciones.models import Operacion
from apps.referencia import consultas
from apps.cuentas.permisos import PersonaOBotVinculado


def n(valor, decimales: int = 6) -> Decimal:
    return round(Decimal(valor or 0), decimales)


class NoEncontrado(ErrorNegocio):
    status_code = 404
    default_code = "no_encontrado"


def mes_param(request, usuario_id) -> date:
    """Mes pedido (AAAA-MM). Sin "mes": el último mes con movimientos de la persona (backend/PLAN.md, A2), para que
    las pantallas no salgan vacías en un mes sin operaciones; si no tiene ninguna, el mes actual."""
    valor = request.query_params.get("mes")
    if not valor:
        ultimo = (consultas.una("ultimo_mes_con_movimientos", usuario_id=usuario_id) or {}).get("mes")
        return ultimo or timezone.now().date().replace(day=1)
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", valor):
        raise ValidationError({"mes": ["El mes va como AAAA-MM."]})
    return date(int(valor[:4]), int(valor[5:]), 1)


class GestionView(APIView):
    permission_classes = [PersonaOBotVinculado]


class SaldoView(GestionView):
    @extend_schema(summary="Saldos por moneda y total en USD")
    def get(self, request):
        filas = consultas.ejecutar("saldos", usuario_id=perfil_de(request.user).id)
        tasas, cuentas, total = {}, [], Decimal("0")
        for f in filas:
            saldo_usd = f["saldo_usd"] if f["saldo_usd"] is not None else Decimal("0")
            total += saldo_usd
            if f["moneda"] != "USD" and f["saldo"]:
                tasas[f["moneda"]] = n(f["saldo"] / saldo_usd if saldo_usd else 0, 2)
            cuentas.append({"moneda": f["moneda"], "tipo": f["tipo"], "saldo": n(f["saldo"]), "saldo_usd": n(saldo_usd, 2)})
        return Response({"total_usd": n(total, 2), "tasa_usada": tasas, "cuentas": cuentas})


class ResumenView(GestionView):
    @extend_schema(summary="Resumen del mes", parameters=[OpenApiParameter("mes", str, description="AAAA-MM")])
    def get(self, request):
        usuario_id = perfil_de(request.user).id
        mes = mes_param(request, usuario_id)
        r = consultas.una("resumen_mes", usuario_id=usuario_id, mes=mes) or {}
        envios = Operacion.objects.filter(usuario_id=usuario_id, tipo="envio", estado="completada",
                                          fecha__year=mes.year, fecha__month=mes.month).only("monto_usd", "comision_usd")
        ahorro = sum((max(Decimal("0"), BANCO_FIJO_USD + o.monto_usd * BANCO_SPREAD - o.comision_usd)
                      for o in envios), Decimal("0"))
        return Response({
            "mes": f"{mes:%Y-%m}", "recibido": n(r.get("recibido")), "n_recibidos": r.get("n_recibidos", 0),
            "enviado": n(r.get("enviado")), "n_envios": r.get("n_envios", 0),
            "gastado": n(r.get("gastado")), "n_gastos": r.get("n_gastos", 0), "comisiones": n(r.get("comisiones")),
            "ahorro_banco_usd": n(ahorro),
        })


def _cursor(fila) -> str:
    datos = {"f": fila["fecha"].isoformat(), "i": str(fila["id"])}
    return base64.urlsafe_b64encode(json.dumps(datos).encode()).decode()


def _leer_cursor(valor):
    try:
        d = json.loads(base64.urlsafe_b64decode(valor.encode()))
        return datetime.fromisoformat(d["f"]), uuid.UUID(d["i"])
    except Exception:
        raise ValidationError({"cursor": ["Cursor inválido."]})


def _fecha(valor, nombre, fin=False):
    if not valor:
        return None
    try:
        if len(valor) == 10:
            d = datetime.fromisoformat(valor).replace(tzinfo=UTC)
            return d + timedelta(days=1) if fin else d  # "hasta" incluye el día completo
        return datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        raise ValidationError({nombre: ["Fecha ISO inválida."]})


class MovimientosView(GestionView):
    @extend_schema(summary="Movimientos (más reciente primero)", parameters=[
        OpenApiParameter("desde", str), OpenApiParameter("hasta", str), OpenApiParameter("tipo", str),
        OpenApiParameter("categoria", str), OpenApiParameter("limite", int), OpenApiParameter("cursor", str)])
    def get(self, request):
        p = request.query_params
        try:
            limite = max(1, min(100, int(p.get("limite", 20))))
        except ValueError:
            raise ValidationError({"limite": ["Debe ser un número."]})
        cf, ci = _leer_cursor(p["cursor"]) if p.get("cursor") else (None, None)
        filas = consultas.ejecutar(
            "movimientos_pagina", usuario_id=perfil_de(request.user).id, categoria=p.get("categoria") or None,
            tipo=p.get("tipo") or None, desde=_fecha(p.get("desde"), "desde"), hasta=_fecha(p.get("hasta"), "hasta", fin=True),
            cursor_fecha=cf, cursor_id=ci, limite=limite + 1)
        hay_mas = len(filas) > limite
        filas = filas[:limite]
        return Response({
            "movimientos": [{
                "id": str(f["id"]), "fecha": f["fecha"], "tipo": f["tipo"], "estado": f["estado"], "categoria": f["categoria"],
                "descripcion": f["descripcion"], "contraparte": f["contraparte"],
                "contraparte_id": str(f["contraparte_id"]) if f["contraparte_id"] else None,
                "monto_usd": n(f["monto_usd"]), "moneda": f["moneda"], "monto": n(f["monto"]),
                "monto_destino": n(f["monto_destino"]) if f["monto_destino"] is not None else None,
                "moneda_destino": f["moneda_destino"], "ruta": f["ruta"],
                "operacion_padre_id": str(f["operacion_padre_id"]) if f["operacion_padre_id"] else None,
                "alerta": f["alerta"],
            } for f in filas],
            "siguiente_cursor": _cursor(filas[-1]) if hay_mas and filas else None,
        })


class GastoPorCategoriaView(GestionView):
    @extend_schema(summary="En qué se fue la plata", parameters=[OpenApiParameter("mes", str)])
    def get(self, request):
        usuario_id = perfil_de(request.user).id
        mes = mes_param(request, usuario_id)
        filas = consultas.ejecutar("gasto_por_categoria", usuario_id=usuario_id, mes=mes)
        return Response({"mes": f"{mes:%Y-%m}", "total": n(sum(f["total"] for f in filas)),
                         "categorias": [{"categoria": f["categoria"], "total": n(f["total"])} for f in filas]})


class PorDestinatarioView(GestionView):
    @extend_schema(summary="Total enviado por destinatario en un año", parameters=[
        OpenApiParameter("anio", int), OpenApiParameter("destinatario", str, description="Nombre o UUID")])
    def get(self, request):
        try:
            anio = int(request.query_params.get("anio") or timezone.now().year)
        except ValueError:
            raise ValidationError({"anio": ["Debe ser un número."]})
        filas = consultas.ejecutar("por_destinatario", usuario_id=perfil_de(request.user).id, anio=anio, destinatario=None)
        buscado = (request.query_params.get("destinatario") or "").strip()
        if not buscado:
            return Response({"anio": anio, "destinatarios": [
                {"destinatario_id": str(f["destinatario_id"]), "nombre": f["nombre"], "total_usd": n(f["total"]),
                 "n_envios": f["n_envios"], "comisiones_usd": n(f["comisiones"])} for f in filas]})
        b = sin_tildes(buscado)
        candidatos = [f for f in filas if str(f["destinatario_id"]) == buscado] or \
            [f for f in filas if sin_tildes(f["nombre"]) == b] or [f for f in filas if b in sin_tildes(f["nombre"])]
        if len(candidatos) > 1:
            return Response({"ambiguo": True, "opciones": sorted({f["nombre"] for f in candidatos})})
        if not candidatos:
            raise NoEncontrado(f"No encontré envíos a {buscado} en {anio}.")
        f = candidatos[0]
        return Response({"destinatario": f["nombre"], "anio": anio, "total_usd": n(f["total"]),
                         "n_envios": f["n_envios"], "comisiones_usd": n(f["comisiones"])})


class RendimientoView(GestionView):
    @extend_schema(summary="¿Sirvió ahorrar en dólares?")
    def get(self, request):
        u = perfil_de(request.user)
        moneda = u.pais_residencia.moneda_local_id
        r = consultas.una("conversiones_a_usd_por_moneda", usuario_id=u.id, moneda_origen=moneda, desde=date(2000, 1, 1)) or {}
        guardado, pagado = Decimal(r.get("guardado_usd") or 0), Decimal(r.get("pagado_origen") or 0)
        if not guardado:
            return Response({"guardado_usd": 0.0, "desde": None, "moneda_local": moneda, "supuesto": "pesos sin intereses"})
        desde = r["desde"].date().replace(day=1)
        vigente = consultas.una("tasa_vigente", moneda=moneda)
        tasa_hoy = Decimal(vigente["unidades_por_usd"]) if vigente else Decimal("0")
        valor_hoy = guardado * tasa_hoy
        serie = consultas.ejecutar("serie_tasa", moneda=moneda, desde=desde)
        return Response({
            "guardado_usd": n(guardado), "desde": desde.isoformat(), "pesos_usados": n(pagado), "moneda_local": moneda,
            "valor_hoy_local": n(valor_hoy, 2), "tasa_hoy": n(tasa_hoy), "diferencia_local": n(valor_hoy - pagado, 2),
            "diferencia_pct": n((valor_hoy / pagado - 1) * 100, 2) if pagado else 0.0,
            "supuesto": "pesos sin intereses",
            "serie_tasa": [{"mes": f["mes"], "tasa": n(f["tasa"])} for f in serie],
        })


class AlertasView(GestionView):
    @extend_schema(summary="Alertas de gestión (cobros duplicados)")
    def get(self, request):
        filas = consultas.ejecutar("alertas_cobro_duplicado", usuario_id=perfil_de(request.user).id)
        return Response({"alertas": [{
            "tipo": "cobro_duplicado", "mes": f"{f['mes']:%Y-%m}", "comercio": f["comercio"], "monto": n(f["monto"]),
            "veces": f["veces"], "operaciones": [str(i) for i in f["operaciones"]]} for f in filas]})


class DispositivosView(APIView):
    """Dispositivos que alguna vez iniciaron un envío con esta cuenta (contrato §5.9)."""

    permission_classes = [SoloPersona]

    @extend_schema(summary="Dispositivos conocidos y cuál es el actual")
    def get(self, request):
        huella = request.headers.get("X-Dispositivo")
        actual = hashlib.sha256(huella.encode()).hexdigest() if huella else None
        filas = (Dispositivo.objects.filter(usuario=perfil_de(request.user))
                 .order_by("-confiable", "-ultimo_uso"))
        return Response({"dispositivos": [{
            "id": str(d.id),
            "etiqueta": d.etiqueta or "Dispositivo sin nombre",
            "confiable": d.confiable,
            "actual": bool(actual and d.huella_hash == actual),
            "primer_uso": d.primer_uso,
            "ultimo_uso": d.ultimo_uso,
        } for d in filas]})


class RevocarDispositivoView(APIView):
    """Quita la confianza: el próximo envío desde ese equipo vuelve a pedir confirmación (R4)."""

    permission_classes = [SoloPersona]

    @extend_schema(summary="Revocar la confianza de un dispositivo")
    def post(self, request, pk):
        disp = Dispositivo.objects.filter(usuario=perfil_de(request.user), id=pk).first()
        if disp is None:
            raise NoEncontrado()
        if disp.confiable:
            disp.confiable = False
            disp.save(update_fields=["confiable"])
        return Response({"id": str(disp.id), "confiable": disp.confiable})
