"""Punto de entrada: python -m bot (long polling).

Canal de solo consulta (bot/PLAN.md): nunca mueve plata. Usa solo los contratos de la sección 5.
Implementado: vinculación (/start <token>, /desvincular), /saldo, /ayuda y /estado.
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
    app.add_handler(CommandHandler("desvincular", desvincular))
    app.add_handler(CommandHandler("estado", estado))
    app.add_handler(CallbackQueryHandler(desvincular_respuesta, pattern=r"^desvincular:(si|no)$"))
    log.info("Bot iniciado (long polling)")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
