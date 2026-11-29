"""Cierre diario (docs/PLAN_CREDITO_E_INVERSIONES.md §9). Lo corre `python manage.py cerrar_dia`.

Cada paso es idempotente: correrlo dos veces el mismo día no duplica pagos, avisos ni valores cuota.
1. Publica el valor cuota del día (si ya cerró el mercado) y concierta o liquida las órdenes de fondos.
2. Ejecuta los débitos automáticos que la persona autorizó, de la cuota más antigua a la más nueva.
3. Marca las cuotas vencidas y deja registrado el punitorio devengado a la fecha.
4. Vence las ofertas de crédito que pasaron sus 48 horas.
5. Avisa por Telegram las cuotas que vencen mañana.
Nada de esto es una decisión de la IA: son reglas fijas o autorizaciones previas de la persona.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from apps.inversiones import servicios as fondos, valores
from apps.operaciones.servicios import SaldoInsuficiente
from apps.telegram import avisos
from apps.telegram.models import Notificacion

from . import servicios
from .calculo import punitorio
from .models import Credito, Cuota, OfertaCredito, ParametroPaisCredito

log = logging.getLogger(__name__)
ACTIVOS = ("vigente", "en_mora")


def debitos_automaticos(dia: date) -> dict:
    pagados = sin_saldo = 0
    for credito in Credito.objects.filter(estado__in=ACTIVOS, debito_automatico=True).select_related("usuario"):
        for cuota in credito.cuotas.exclude(estado="pagada").filter(vencimiento__lte=dia).order_by("numero"):
            try:
                servicios.pagar(credito.usuario, credito, "cuota", None, f"debito-{cuota.id}"[:64])
                pagados += 1
            except SaldoInsuficiente:
                sin_saldo += 1
                log.info("Débito automático sin saldo: crédito %s, cuota %s.", credito.id, cuota.numero)
                break  # sin saldo para la más antigua, no se paga una más nueva
            credito.refresh_from_db()
    return {"debitos": pagados, "debitos_sin_saldo": sin_saldo}


def mora(dia: date) -> dict:
    """Marca vencidas y guarda el punitorio devengado (el detalle lo recalcula al consultar, nunca por debajo)."""
    vencidas = 0
    factores = dict(ParametroPaisCredito.objects.values_list("pais_id", "factor_punitorio"))
    for credito in Credito.objects.filter(estado__in=ACTIVOS).select_related("usuario"):
        with transaction.atomic():
            servicios.actualizar_estado(credito, dia)
            factor = factores[credito.usuario.pais_residencia_id]
            for c in Cuota.objects.filter(credito=credito, estado="vencida"):
                p = punitorio(c.capital, credito.tna, factor, (dia - c.vencimiento).days)
                if p > c.punitorio:
                    Cuota.objects.filter(pk=c.pk).update(punitorio=p)
                vencidas += 1
    return {"cuotas_vencidas": vencidas}


def vencer_ofertas() -> dict:
    n = OfertaCredito.objects.filter(estado="ofrecida", vence_en__lt=timezone.now()).update(estado="vencida")
    return {"ofertas_vencidas": n}


def recordatorios(dia: date) -> dict:
    enviados = 0
    manana = dia + timedelta(days=1)
    for cuota in (Cuota.objects.filter(vencimiento=manana, estado="pendiente", credito__estado__in=ACTIVOS)
                  .select_related("credito")):
        ya = Notificacion.objects.filter(tipo="cuota_por_vencer", payload__credito_id=str(cuota.credito_id),
                                         payload__cuota=cuota.numero).exists()
        if not ya:
            avisos.notificar_cuota_por_vencer(cuota)
            enviados += 1
    return {"recordatorios": enviados}


def cerrar(dia: date) -> dict:
    resumen = {"fecha": dia.isoformat(), "valores_cuota": valores.publicar_hasta(dia)}
    resumen["ordenes_fondos"] = fondos.procesar()
    resumen |= debitos_automaticos(dia)
    resumen |= mora(dia)
    resumen |= vencer_ofertas()
    resumen |= recordatorios(dia)
    return resumen
