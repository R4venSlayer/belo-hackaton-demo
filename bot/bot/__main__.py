"""Punto de entrada: python -m bot (long polling)."""
import asyncio
import logging

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from .api import Api
from .config import cargar

cfg = cargar()
logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # evita registrar URLs con el token
log = logging.getLogger("bot")
api = Api(cfg)

AYUDA = (
    "Hola, soy Mándale.\n\n"
    "/ayuda - muestra este mensaje\n"
    "/estado - revisa si el servicio está en línea"
)


async def ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(AYUDA)


async def estado(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        datos = await api.get("/salud", update.effective_chat.id)
        texto = "Servicio en línea ✅" if datos.get("ok") else "Servicio con problemas ⚠️"
    except Exception:
        log.exception("Error consultando /salud")
        texto = "No pude contactar el servicio ahora. Intenta de nuevo en un momento."
    await update.effective_message.reply_text(texto)


def main():
    if not cfg.telegram_token:
        # Sin token el contenedor queda en espera en vez de reiniciarse en bucle
        log.warning("TELEGRAM_TOKEN vacío: el bot no se conecta a Telegram.")
        asyncio.run(asyncio.Event().wait())
        return

    app = Application.builder().token(cfg.telegram_token).build()
    app.add_handler(CommandHandler(["start", "ayuda"], ayuda))
    app.add_handler(CommandHandler("estado", estado))
    log.info("Bot iniciado (long polling)")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
