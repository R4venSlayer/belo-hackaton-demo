"""Punto de entrada: python -m bot (long polling)."""
import asyncio
import logging
import re

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from .api import Api
from .config import cargar

cfg = cargar()
logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # evita registrar URLs con el token
log = logging.getLogger("bot")
api = Api(cfg)

AYUDA = (
    "Hola, soy Mándale.\n\n"
    "Vincula este chat desde la app (Perfil → Vincular Telegram) para recibir avisos de tus envíos "
    "y confirmar los que tengan señales de estafa.\n\n"
    "/vincular <código> - vincula este chat con tu cuenta\n"
    "/saldo - tu saldo y últimos envíos\n"
    "/estado - revisa si el servicio está en línea\n"
    "/ayuda - muestra este mensaje"
)
SIN_SERVICIO = "No pude contactar el servicio ahora. Intenta de nuevo en un momento."
BOTON_RE = re.compile(r"^(conf|canc):(\d+):([a-f0-9]{16})$")


def _mensaje(datos: dict, por_defecto: str) -> str:
    m = datos.get("mensaje")
    return m if isinstance(m, str) and m else por_defecto


async def _vincular(update: Update, codigo: str):
    try:
        status, datos = await api.llamar("POST", "/telegram/bot/vincular", update.effective_chat.id, {"codigo": codigo})
    except Exception:
        log.exception("Error vinculando")
        await update.effective_message.reply_text(SIN_SERVICIO)
        return
    if status == 200:
        await update.effective_message.reply_text(
            f"¡Listo, {datos['nombre']}! Este chat quedó vinculado. Te avisaré de tus envíos y te pediré confirmar los riesgosos."
        )
    else:
        await update.effective_message.reply_text(_mensaje(datos, "No pude vincular este chat."))


async def inicio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Enlace profundo t.me/<bot>?start=<código> que genera la app
    if context.args and context.args[0].isdigit():
        await _vincular(update, context.args[0])
    else:
        await update.effective_message.reply_text(AYUDA)


async def vincular(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.effective_message.reply_text("Escribe /vincular seguido del código de 6 dígitos que te muestra la app.")
        return
    await _vincular(update, context.args[0])


async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(AYUDA)


async def saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        status, d = await api.llamar("GET", "/telegram/bot/resumen", update.effective_chat.id)
    except Exception:
        log.exception("Error consultando el resumen")
        await update.effective_message.reply_text(SIN_SERVICIO)
        return
    if status != 200:
        await update.effective_message.reply_text(_mensaje(d, "No pude leer tu saldo."))
        return
    lineas = [f"Hola, {d['nombre']}. Tu saldo: US$ {d['saldo_usd']}"]
    if d["ultimos"]:
        lineas.append("\nÚltimos envíos:")
        lineas += [f"• US$ {e['envia_usd']} a {e['titular']} ({e['referencia']})" for e in d["ultimos"]]
    await update.effective_message.reply_text("\n".join(lineas))


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        datos = await api.get("/salud", update.effective_chat.id)
        texto = "Servicio en línea ✅" if datos.get("ok") else "Servicio con problemas ⚠️"
    except Exception:
        log.exception("Error consultando /salud")
        texto = SIN_SERVICIO
    await update.effective_message.reply_text(texto)


async def decision(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Botones del aviso de pausa de seguridad: confirmar o cancelar el envío."""
    consulta = update.callback_query
    m = BOTON_RE.match(consulta.data or "")
    if not m:
        await consulta.answer("Botón no válido.")
        return
    accion, envio_id, token = m.groups()
    try:
        status, d = await api.llamar(
            "POST", f"/telegram/bot/envios/{envio_id}/decision", update.effective_chat.id,
            {"token": token, "decision": "confirmar" if accion == "conf" else "cancelar"},
        )
    except Exception:
        log.exception("Error registrando la decisión")
        await consulta.answer(SIN_SERVICIO, show_alert=True)
        return
    await consulta.answer()
    texto = _mensaje(d, "Listo.")
    await consulta.edit_message_text(f"{consulta.message.text}\n\n→ {texto}" if status == 200 else texto)


def main():
    if not cfg.telegram_token:
        # Sin token el contenedor queda en espera en vez de reiniciarse en bucle
        log.warning("TELEGRAM_TOKEN vacío: el bot no se conecta a Telegram.")
        asyncio.run(asyncio.Event().wait())
        return

    app = Application.builder().token(cfg.telegram_token).build()
    app.add_handler(CommandHandler("start", inicio))
    app.add_handler(CommandHandler("ayuda", ayuda))
    app.add_handler(CommandHandler("vincular", vincular))
    app.add_handler(CommandHandler("saldo", saldo))
    app.add_handler(CommandHandler("estado", estado))
    app.add_handler(CallbackQueryHandler(decision, pattern=BOTON_RE))
    log.info("Bot iniciado (long polling)")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
