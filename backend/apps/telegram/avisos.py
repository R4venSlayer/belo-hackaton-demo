"""Avisos por Telegram (Bot API sendMessage) registrados en mandale.notificacion.

Nunca bloquean ni rompen un envío: se mandan después del commit y el resultado queda en notificacion.estado.
"""
from __future__ import annotations

import logging

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Notificacion, VinculoTelegram

log = logging.getLogger(__name__)


def enviar(chat_id: int, texto: str) -> bool:
    if not settings.TELEGRAM_TOKEN or not chat_id:
        return False
    try:
        r = httpx.post(f"https://api.telegram.org/bot{settings.TELEGRAM_TOKEN}/sendMessage",
                       json={"chat_id": chat_id, "text": texto}, timeout=5)
        if r.status_code != 200:
            log.warning("Telegram respondió %s al enviar un aviso.", r.status_code)  # sin URL: contiene el token
            return False
        return True
    except httpx.HTTPError as e:
        log.warning("No se pudo enviar el aviso por Telegram (%s).", type(e).__name__)
        return False


def formato_monto(valor, moneda: str, decimales: int = 2) -> str:
    """3.105,36 USD (formato de bot/PLAN.md §7)."""
    texto = f"{valor:,.{decimales}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{texto} {moneda}"


def notificar_envio_entregado(operacion) -> None:
    """Plantilla de bot/PLAN.md (Hito 8): 'Tu envío a {destinatario} fue entregado: recibió {monto_destino}.'"""
    vinculo = VinculoTelegram.objects.filter(usuario_id=operacion.usuario_id, activo=True).first()
    if not vinculo:
        return
    from apps.cuentas.models import Preferencia

    ocultar = Preferencia.objects.filter(usuario_id=operacion.usuario_id, ocultar_montos_telegram=True).exists()
    dec = operacion.moneda_destino.decimales if operacion.moneda_destino_id else 2
    monto = "•••" if ocultar else formato_monto(operacion.monto_destino, operacion.moneda_destino_id, dec)
    nombre = operacion.destinatario.nombre
    noti = Notificacion.objects.create(
        usuario_id=operacion.usuario_id, canal="telegram", tipo="envio_entregado", estado="pendiente",
        payload={"operacion_id": str(operacion.id), "destinatario": nombre,
                 "monto_destino": str(operacion.monto_destino), "moneda_destino": operacion.moneda_destino_id},
    )
    texto = f"Tu envío a {nombre} fue entregado: recibió {monto}."

    def mandar():
        ok = enviar(vinculo.chat_id, texto)
        Notificacion.objects.filter(pk=noti.pk).update(estado="enviada" if ok else "fallida", enviada_en=timezone.now() if ok else None)

    transaction.on_commit(mandar)


def _avisar(usuario_id, tipo: str, payload: dict, texto: str) -> None:
    """Registra el aviso y lo manda después del commit, si hay vínculo activo. Nunca rompe la operación."""
    vinculo = VinculoTelegram.objects.filter(usuario_id=usuario_id, activo=True).first()
    if not vinculo:
        return
    noti = Notificacion.objects.create(usuario_id=usuario_id, canal="telegram", tipo=tipo, estado="pendiente",
                                       payload=payload)

    def mandar():
        ok = enviar(vinculo.chat_id, texto)
        Notificacion.objects.filter(pk=noti.pk).update(estado="enviada" if ok else "fallida",
                                                       enviada_en=timezone.now() if ok else None)

    transaction.on_commit(mandar)


def _ocultar(usuario_id) -> bool:
    from apps.cuentas.models import Preferencia

    return Preferencia.objects.filter(usuario_id=usuario_id, ocultar_montos_telegram=True).exists()


def notificar_cuota_por_vencer(cuota) -> None:
    """Recordatorio del día anterior al vencimiento (lo dispara el cierre diario, fase C5)."""
    credito = cuota.credito
    monto = "•••" if _ocultar(credito.usuario_id) else formato_monto(cuota.total, credito.moneda_id)
    debito = " Se debita sola de tu cuenta." if credito.debito_automatico else " Págala desde la app."
    _avisar(credito.usuario_id, "cuota_por_vencer",
            {"credito_id": str(credito.id), "cuota": cuota.numero, "vencimiento": cuota.vencimiento.isoformat(),
             "monto": str(cuota.total), "moneda": credito.moneda_id},
            f"Tu cuota {cuota.numero} de {credito.plazo_meses} ({monto}) vence mañana.{debito}")


def notificar_rescate_disponible(orden) -> None:
    """Cuando un rescate se liquida y la plata ya está en la cuenta USD."""
    neto = orden.monto - orden.comision
    monto = "•••" if _ocultar(orden.usuario_id) else formato_monto(neto, "USD")
    _avisar(orden.usuario_id, "rescate_disponible",
            {"orden_id": str(orden.id), "fondo": orden.fondo_id, "monto": str(neto)},
            f"Tu rescate de {orden.fondo.nombre} ya está disponible: {monto} en tu cuenta.")
