"""Avisos al usuario por Telegram (Bot API sendMessage). Nunca bloquean ni rompen un envío si fallan."""
from __future__ import annotations

import logging
import secrets

import httpx
from django.conf import settings
from django.db import transaction

log = logging.getLogger(__name__)


def enviar(chat_id: int, texto: str, botones: list[list[dict]] | None = None) -> bool:
    if not settings.TELEGRAM_TOKEN or not chat_id:
        return False
    cuerpo: dict = {"chat_id": chat_id, "text": texto}
    if botones:
        cuerpo["reply_markup"] = {"inline_keyboard": botones}
    try:
        r = httpx.post(f"https://api.telegram.org/bot{settings.TELEGRAM_TOKEN}/sendMessage", json=cuerpo, timeout=5)
        if r.status_code != 200:
            log.warning("Telegram respondió %s al enviar un aviso.", r.status_code)  # sin URL: contiene el token
            return False
        return True
    except httpx.HTTPError as e:
        log.warning("No se pudo enviar el aviso por Telegram (%s).", type(e).__name__)
        return False


def _monto(valor, moneda) -> str:
    return f"{moneda} {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pedir_confirmacion(envio) -> None:
    """Riesgo alto: manda botones para confirmar o cancelar desde Telegram. Se envía al confirmar la transacción."""
    chat = envio.usuario.telegram_chat_id
    if not chat:
        return
    envio.token_segundo_canal = secrets.token_hex(8)
    envio.save(update_fields=["token_segundo_canal", "actualizado"])
    destino = envio.titular or envio.clave_ingresada
    texto = (
        "⚠️ Pausa de seguridad en Mándale\n\n"
        f"Alguien quiere enviar {_monto(envio.monto, envio.moneda)} a {destino} desde tu cuenta, "
        "y el envío tiene señales de estafa.\n\n"
        f"{envio.evaluacion.get('riesgo', {}).get('pregunta', '')}\n\n"
        "Si no fuiste tú, o no verificaste con la persona por otro medio, cancela."
    )
    botones = [[
        {"text": "✅ Fui yo y lo verifiqué", "callback_data": f"conf:{envio.pk}:{envio.token_segundo_canal}"},
        {"text": "❌ Cancelar envío", "callback_data": f"canc:{envio.pk}:{envio.token_segundo_canal}"},
    ]]
    transaction.on_commit(lambda: enviar(chat, texto, botones))


def avisar_completado(envio) -> None:
    chat = envio.usuario.telegram_chat_id
    if not chat:
        return
    texto = (
        f"✅ Enviaste US$ {envio.envia_usd} a {envio.titular or envio.clave}.\n"
        f"Recibe: {_monto(envio.recibe_monto, envio.recibe_moneda)}\n"
        f"Comprobante: {envio.referencia}"
    )
    transaction.on_commit(lambda: enviar(chat, texto))
