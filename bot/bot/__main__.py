"""Punto de entrada: python -m bot (long polling).

Canal de solo consulta (bot/PLAN.md): nunca mueve plata. Usa solo los contratos de la sección 5.
Implementado: vinculación (/start <token>, /desvincular), /saldo, /credito, /inversiones, /ayuda y /estado.
El resto de los hitos del plan (consultas con botones, estafa, preguntas libres, privacidad) queda en bot/PENDIENTES.md.
"""
import asyncio
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from .api import Api
from .config import cargar

cfg = cargar()
logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # evita registrar URLs con el token
log = logging.getLogger("bot")
api = Api(cfg)

# Plantillas de bot/PLAN.md §7
AYUDA = (
    "Hola, soy el bot de Mándale. Puedo darte información de tu cuenta y revisar mensajes sospechosos.\n"
    "/resumen – tu mes\n"
    "/saldo – tus saldos\n"
    "/movimientos – últimos movimientos\n"
    "/rendimiento – ¿te sirvió ahorrar en dólares?\n"
    "/credito – tu próxima cuota\n"
    "/inversiones – cómo van tus inversiones\n"
    "/estafa – reenvíame un mensaje y te digo si parece estafa\n"
    "Solo consultas: para mover plata, usa la app."
)
NO_VINCULADO = "Primero vincula tu cuenta desde la app: Ajustes → Vincular Telegram."
ERROR_SERVICIO = "No pude consultar tus datos ahora. Intenta en un momento."
VINCULADO_OK = "Listo, {nombre}. Ya puedes consultar tu resumen con /resumen."
TOKEN = {
    "token_invalido": "Ese enlace no es válido. Genera uno nuevo desde la app.",
    "token_vencido": "Ese enlace venció. Genera uno nuevo desde la app.",
    "token_usado": "Ese enlace ya se usó. Si no fuiste tú, desvincula Telegram desde la app.",
}


def formato_monto(valor: float, moneda: str) -> str:
    """3.105,36 USD (bot/PLAN.md §7)."""
    decimales = 0 if moneda in ("ARS", "CLP", "COP") and float(valor).is_integer() else 2
    texto = f"{valor:,.{decimales}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{texto} {moneda}"


async def inicio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/start <token> desde el enlace de la app; sin token, instrucciones."""
    if not context.args:
        await update.effective_message.reply_text(f"{AYUDA}\n\n{NO_VINCULADO}")
        return
    chat = update.effective_chat.id
    try:
        status, d = await api.llamar("POST", "/telegram/confirmar", chat, {"token": context.args[0], "chat_id": chat})
    except Exception:
        log.exception("Error vinculando chat_id=%s", chat)
        await update.effective_message.reply_text(ERROR_SERVICIO)
        return
    if status == 200 and d.get("vinculado"):
        await update.effective_message.reply_text(VINCULADO_OK.format(nombre=d.get("nombre", "")))
    else:
        await update.effective_message.reply_text(TOKEN.get(d.get("error"), TOKEN["token_invalido"]))


async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(AYUDA)


async def saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        status, d = await api.llamar("GET", "/me/saldo", update.effective_chat.id)
    except Exception:
        log.exception("Error consultando saldo chat_id=%s", update.effective_chat.id)
        await update.effective_message.reply_text(ERROR_SERVICIO)
        return
    if status == 403:
        await update.effective_message.reply_text(NO_VINCULADO)
        return
    if status != 200:
        await update.effective_message.reply_text(ERROR_SERVICIO)
        return
    lineas = [formato_monto(c["saldo"], c["moneda"]) for c in d["cuentas"]]
    await update.effective_message.reply_text(f"Saldo total aproximado: {formato_monto(d['total_usd'], 'USD')}\n" + "\n".join(lineas))


async def _consultar(update: Update, ruta: str) -> dict | None:
    """GET de solo lectura con el chat vinculado; responde el error y devuelve None si algo falla."""
    try:
        status, d = await api.llamar("GET", ruta, update.effective_chat.id)
    except Exception:
        log.exception("Error consultando %s chat_id=%s", ruta, update.effective_chat.id)
        await update.effective_message.reply_text(ERROR_SERVICIO)
        return None
    if status == 403:
        await update.effective_message.reply_text(NO_VINCULADO)
        return None
    if status != 200:
        await update.effective_message.reply_text(ERROR_SERVICIO)
        return None
    return d


def texto_credito(d: dict) -> str:
    """Próxima cuota y mora de GET /api/creditos (§13)."""
    activos = [c for c in d["creditos"] if c["estado"] in ("vigente", "en_mora")]
    if not activos:
        return "No tienes créditos activos. Mira cuánto te prestamos en la app."
    lineas = []
    for c in activos:
        q = c.get("proxima_cuota")
        if c["estado"] == "en_mora":
            lineas.append(f"⚠️ Tienes {formato_monto(c['deuda_vencida'], c['moneda'])} vencidos hace {c['dias_atraso']} "
                          f"días (incluye {formato_monto(c['punitorio_a_hoy'], c['moneda'])} de interés punitorio).")
        if q:
            lineas.append(f"Cuota {q['numero']} de {c['plazo_meses']}: {formato_monto(q['total'], c['moneda'])}, "
                          f"vence el {q['vencimiento'][8:10]}/{q['vencimiento'][5:7]}.")
        lineas.append(f"Saldo de capital: {formato_monto(c['saldo_capital'], c['moneda'])}.")
    lineas.append("Para pagar o adelantar, usa la app.")
    return "\n".join(lineas)


def texto_inversiones(d: dict) -> str:
    """Posiciones y órdenes en curso de GET /api/me/inversiones (§14)."""
    if not d["posiciones"] and not d["ordenes_pendientes"]:
        return "Todavía no tienes inversiones. Puedes ver los fondos en la app."
    lineas = [f"Tus inversiones: {formato_monto(d['total_usd'], 'USD')}"]
    for p in d["posiciones"]:
        signo = "+" if p["ganancia"] >= 0 else ""
        lineas.append(f"• {p['nombre']}: {formato_monto(p['valorizacion'], 'USD')} "
                      f"({signo}{formato_monto(p['ganancia'], 'USD')})")
    if d["ordenes_pendientes"]:
        lineas.append(f"Órdenes en curso: {len(d['ordenes_pendientes'])}.")
    if d.get("por_liquidar_usd"):
        lineas.append(f"Por liquidar: {formato_monto(d['por_liquidar_usd'], 'USD')}.")
    lineas.append("Los fondos no garantizan rendimiento. Para invertir o rescatar, usa la app.")
    return "\n".join(lineas)


async def credito(update: Update, context: ContextTypes.DEFAULT_TYPE):
    d = await _consultar(update, "/creditos")
    if d is not None:
        await update.effective_message.reply_text(texto_credito(d))


async def inversiones(update: Update, context: ContextTypes.DEFAULT_TYPE):
    d = await _consultar(update, "/me/inversiones")
    if d is not None:
        await update.effective_message.reply_text(texto_inversiones(d))


async def desvincular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    botones = InlineKeyboardMarkup([[
        InlineKeyboardButton("Sí, desvincular", callback_data="desvincular:si"),
        InlineKeyboardButton("Cancelar", callback_data="desvincular:no"),
    ]])
    await update.effective_message.reply_text("¿Quieres desvincular este chat de tu cuenta de Mándale?", reply_markup=botones)


async def desvincular_respuesta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    consulta = update.callback_query
    await consulta.answer()
    if consulta.data != "desvincular:si":
        await consulta.edit_message_text("Listo, no cambié nada.")
        return
    try:
        status, _ = await api.llamar("POST", "/telegram/desvincular", update.effective_chat.id)
    except Exception:
        log.exception("Error desvinculando chat_id=%s", update.effective_chat.id)
        await consulta.edit_message_text(ERROR_SERVICIO)
        return
    await consulta.edit_message_text("Listo, desvinculé este chat." if status == 200 else NO_VINCULADO)


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        datos = await api.get("/salud", update.effective_chat.id)
        texto = "Servicio en línea ✅" if datos.get("ok") else "Servicio con problemas ⚠️"
    except Exception:
        log.exception("Error consultando /salud")
        texto = ERROR_SERVICIO
    await update.effective_message.reply_text(texto)


def main():
    if not cfg.telegram_token:
        # Sin token el contenedor queda en espera en vez de reiniciarse en bucle
        log.warning("TELEGRAM_TOKEN vacío: el bot no se conecta a Telegram.")
        asyncio.run(asyncio.Event().wait())
        return

    app = Application.builder().token(cfg.telegram_token).build()
    app.add_handler(CommandHandler("start", inicio))
    app.add_handler(CommandHandler("ayuda", ayuda))
    app.add_handler(CommandHandler("saldo", saldo))
    app.add_handler(CommandHandler("credito", credito))
    app.add_handler(CommandHandler("inversiones", inversiones))
    app.add_handler(CommandHandler("desvincular", desvincular))
    app.add_handler(CommandHandler("estado", estado))
    app.add_handler(CallbackQueryHandler(desvincular_respuesta, pattern=r"^desvincular:(si|no)$"))
    log.info("Bot iniciado (long polling)")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
